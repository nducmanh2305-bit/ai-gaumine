"""Read-only L0 DotNet IPC CadAdapter using Windows Named Pipe + JSON-RPC 2.0.

Standalone V0 adapter designed for the Gaumine.CadBridge (.NET 10 / AutoCAD 2027.1)
plugin. Enforces strict read-only L0 access, session/document identity checks,
deadline-enforced I/O timeouts, INSUNITS safety (single mm conversion; unknown
units strictly rejected), and NEVER falls back to COM or fakes write success.
"""

from __future__ import annotations

import json
import os
import queue
import sys
import threading
import time
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

from app.cad_bridge.base import (
    ActionResult,
    BlockCount,
    CadAdapter,
    DrawingState,
    LayerInfo,
    LengthSummary,
    Point2D,
    QaIssuesSummary,
)


PROTOCOL_VERSION = "1.0"
MAX_MESSAGE_BYTES = 10 * 1024 * 1024  # 10 MB

ALLOWED_IPC_METHODS: frozenset[str] = frozenset(
    {
        "cad.ping",
        "cad.get_drawing_state",
        "cad.count_blocks",
        "cad.sum_lengths_by_layer",
        "cad.list_open_documents",
        "cad.pick_point",
        "cad.pick_polyline_points",
        "cad.inspect_qa_issues",
    }
)

ALLOWED_L1_WRITE_METHODS: frozenset[str] = frozenset(
    {
        "cad.ensure_layer",
        "cad.add_line",
        "cad.add_polyline",
        "cad.add_text",
        "cad.begin_undo_group",
        "cad.end_undo_group",
    }
)

# Autodesk AutoCAD INSUNITS standard mapping (raw code -> (label, factor_to_mm | None))
INSUNITS_MAP: dict[int, tuple[str, float | None]] = {
    0: ("Unitless", None),
    1: ("Inches", 25.4),
    2: ("Feet", 304.8),
    3: ("Miles", 1_609_344.0),
    4: ("Millimeters", 1.0),
    5: ("Centimeters", 10.0),
    6: ("Meters", 1000.0),
    7: ("Kilometers", 1_000_000.0),
    8: ("Microinches", 0.0000254),
    9: ("Mils", 0.0254),
    10: ("Yards", 914.4),
    14: ("Decimeters", 100.0),
}

DEFAULT_TIMEOUTS: dict[str, float] = {
    "connect": 2.0,
    "cad.ping": 3.0,
    "cad.get_drawing_state": 5.0,
    "cad.count_blocks": 15.0,
    "cad.sum_lengths_by_layer": 15.0,
    "cad.inspect_qa_issues": 15.0,
}


class IpcBridgeError(RuntimeError):
    """Structured error raised by DotNetIpcCadAdapter."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(f"[{code}] {message}")
        self.code = code
        self.message = message


class UnitUnknownError(IpcBridgeError):
    """Raised when INSUNITS is missing, 0, or unrecognized when mm is required."""

    def __init__(self, insunits: int | None) -> None:
        super().__init__(
            "UNIT_UNKNOWN",
            f"INSUNITS={insunits!r} chưa xác định (UNKNOWN); chặn quy đổi sang mm.",
        )


@dataclass(frozen=True)
class UnitMetadata:
    """Drawing unit metadata returned alongside read results."""

    insunits: int | None
    unit_name: str
    unit_status: str  # "KNOWN" | "UNKNOWN"
    factor_to_mm: float | None


def resolve_unit_metadata(insunits: Any) -> UnitMetadata:
    """Resolve AutoCAD INSUNITS code without ever assuming unknown units are mm."""
    if insunits is None or isinstance(insunits, bool):
        return UnitMetadata(insunits=None, unit_name="Unknown", unit_status="UNKNOWN", factor_to_mm=None)
    try:
        code = int(insunits)
    except (TypeError, ValueError):
        return UnitMetadata(insunits=None, unit_name="Unknown", unit_status="UNKNOWN", factor_to_mm=None)

    info = INSUNITS_MAP.get(code)
    if info is None or info[1] is None:
        name = info[0] if info is not None else "Unknown"
        return UnitMetadata(
            insunits=code,
            unit_name=name,
            unit_status="UNKNOWN",
            factor_to_mm=None,
        )
    return UnitMetadata(
        insunits=code,
        unit_name=info[0],
        unit_status="KNOWN",
        factor_to_mm=info[1],
    )


def normalize_lengths_to_mm(
    raw_items: list[LengthSummary], unit_info: UnitMetadata
) -> list[LengthSummary]:
    """Convert raw drawing-unit lengths to millimeters exactly once.

    Raises UnitUnknownError before constructing any LengthSummary if units are UNKNOWN.
    """
    if unit_info.unit_status != "KNOWN" or unit_info.factor_to_mm is None:
        raise UnitUnknownError(unit_info.insunits)
    factor = unit_info.factor_to_mm
    return [
        LengthSummary(
            layer=item.layer,
            entity_count=item.entity_count,
            total_length=round(item.total_length * factor, 2),
        )
        for item in raw_items
    ]


class PipeTransport(Protocol):
    """Minimal single-line UTF-8 transport abstraction for Named Pipe IPC."""

    def open(self, pipe_name: str, timeout: float) -> None: ...
    def close(self) -> None: ...
    def send_and_receive(self, payload_line: bytes, timeout: float) -> bytes: ...


class DeadlineLineExecutor:
    """Enforces real wall-clock deadlines for blocking open/write/read I/O.

    On timeout, calls `on_cancel()` (closing the underlying pipe handle so blocked
    I/O unwinds), marks the call token expired, and discards any late response.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._generation = 0

    def run(
        self,
        timeout: float,
        fn: Any,
        on_cancel: Any,
    ) -> Any:
        if timeout <= 0:
            raise IpcBridgeError("TIMEOUT", f"Thời hạn timeout không hợp lệ: {timeout}s.")
        with self._lock:
            self._generation += 1
            my_gen = self._generation

        result_q: queue.Queue[tuple[bool, Any, int]] = queue.Queue(maxsize=1)

        def worker() -> None:
            try:
                value = fn()
                result_q.put((True, value, my_gen))
            except Exception as exc:  # noqa: BLE001
                result_q.put((False, exc, my_gen))

        t = threading.Thread(target=worker, daemon=True, name="gaumine-ipc-io")
        t.start()
        deadline = time.monotonic() + timeout
        try:
            while True:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise queue.Empty
                ok, value, gen = result_q.get(timeout=remaining)
                # Discard any stale response belonging to a previous timed-out generation
                if gen != my_gen:
                    continue
                if ok:
                    return value
                if isinstance(value, IpcBridgeError):
                    raise value
                raise IpcBridgeError("PIPE_DISCONNECTED", f"Lỗi I/O Named Pipe: {value}") from value
        except queue.Empty as exc:
            with self._lock:
                # Bump generation so late completion from worker is permanently discarded
                self._generation += 1
            try:
                on_cancel()
            except Exception:  # noqa: BLE001
                pass
            raise IpcBridgeError(
                "TIMEOUT", f"Quá thời gian chờ phản hồi Named Pipe ({timeout:.2f}s)."
            ) from exc


class WindowsNamedPipeTransport:
    r"""Local Windows Named Pipe client transport (\\.\pipe\...)."""

    def __init__(self) -> None:
        self._handle: Any = None
        self._executor = DeadlineLineExecutor()
        self._handle_lock = threading.Lock()

    def _set_handle(self, handle: Any) -> None:
        with self._handle_lock:
            self._handle = handle

    def _get_handle(self) -> Any:
        with self._handle_lock:
            return self._handle

    def open(self, pipe_name: str, timeout: float) -> None:
        if sys.platform != "win32":
            raise IpcBridgeError(
                "PLATFORM_UNSUPPORTED",
                "Windows Named Pipe chỉ khả dụng trên Windows.",
            )
        if not pipe_name.startswith(r"\\.\pipe\gaumine-cad-"):
            raise IpcBridgeError(
                "INVALID_PIPE_NAME",
                f"Tên Named Pipe không hợp lệ: {pipe_name}",
            )

        def _do_open() -> Any:
            return open(pipe_name, "r+b", buffering=0)

        try:
            handle = self._executor.run(timeout, _do_open, on_cancel=self.close)
        except IpcBridgeError:
            self.close()
            raise
        except OSError as exc:
            raise IpcBridgeError(
                "PIPE_CONNECT_FAILED",
                f"Không thể kết nối Named Pipe '{pipe_name}': {exc}",
            ) from exc
        self._set_handle(handle)

    def close(self) -> None:
        with self._handle_lock:
            h = self._handle
            self._handle = None
        if h is not None:
            try:
                h.close()
            except OSError:
                pass

    def send_and_receive(self, payload_line: bytes, timeout: float) -> bytes:
        handle = self._get_handle()
        if handle is None:
            raise IpcBridgeError("PIPE_DISCONNECTED", "Named Pipe chưa mở hoặc đã đóng.")

        def _do_io() -> bytes:
            try:
                handle.write(payload_line + b"\n")
                handle.flush()
                chunks = bytearray()
                while True:
                    byte = handle.read(1)
                    if not byte:
                        raise IpcBridgeError(
                            "PIPE_DISCONNECTED",
                            "Server Named Pipe đã đóng kết nối trước khi gửi hết dòng.",
                        )
                    if byte == b"\n":
                        break
                    chunks.extend(byte)
                    if len(chunks) > MAX_MESSAGE_BYTES:
                        raise IpcBridgeError(
                            "PAYLOAD_TOO_LARGE",
                            "Phản hồi vượt quá giới hạn 10 MB.",
                        )
                return bytes(chunks).rstrip(b"\r")
            except IpcBridgeError:
                raise
            except OSError as exc:
                raise IpcBridgeError(
                    "PIPE_DISCONNECTED", f"Mất kết nối Named Pipe: {exc}"
                ) from exc

        try:
            return self._executor.run(timeout, _do_io, on_cancel=self.close)
        except IpcBridgeError as exc:
            if exc.code in ("PIPE_DISCONNECTED", "TIMEOUT"):
                self.close()
            raise


class DotNetIpcCadAdapter(CadAdapter):
    """Read-only L0 CadAdapter communicating with Gaumine.CadBridge via JSON-RPC 2.0.

    - Strictly enforces L0 read-only allowlist (4 commands).
    - Requires valid non-empty session_id on handshake and both session_id &
      document_id on every drawing-read request and response.
    - Normalizes `sum_lengths_by_layer()` to mm exactly once by default,
      blocking missing/0/unknown INSUNITS with UnitUnknownError.
    - Never falls back to Win32 COM or fakes write success.
    """

    def __init__(
        self,
        pipe_name: str,
        transport: PipeTransport | None = None,
        timeouts: dict[str, float] | None = None,
        strict_units: bool = True,
        allow_l1_write: bool = False,
    ) -> None:
        self._pipe_name = pipe_name
        self._transport: PipeTransport = transport or WindowsNamedPipeTransport()
        self._timeouts = dict(DEFAULT_TIMEOUTS)
        if timeouts:
            self._timeouts.update(timeouts)
        self._strict_units = strict_units
        self._allow_l1_write = allow_l1_write

        self._connected = False
        self._session_id: str | None = None
        self._document_id: str | None = None
        self._process_id: int | None = None
        self._acad_version: str = ""
        self._bridge_level: str = "L0"
        self._last_unit_info: UnitMetadata = resolve_unit_metadata(None)
        self._last_error: str = ""

    @property
    def bridge_level(self) -> str:
        return self._bridge_level

    @property
    def session_id(self) -> str | None:
        return self._session_id

    @property
    def document_id(self) -> str | None:
        return self._document_id

    @property
    def process_id(self) -> int | None:
        return self._process_id

    @property
    def last_unit_info(self) -> UnitMetadata:
        return self._last_unit_info

    @property
    def last_error(self) -> str:
        return self._last_error

    @staticmethod
    def _reject(code: str, method_name: str, reason: str) -> ActionResult:
        return ActionResult(
            ok=False,
            message=f"[{code}] Phương thức '{method_name}' bị từ chối: {reason}",
            data={"code": code, "method": method_name, "backend": "dotnet_ipc_v0_ro"},
        )

    @staticmethod
    def _require_non_empty_str(value: Any, code: str, label: str) -> str:
        if not isinstance(value, str) or not value.strip():
            raise IpcBridgeError(code, f"Thiếu hoặc rỗng '{label}'.")
        return value.strip()

    def _call_rpc(
        self,
        method: str,
        params: dict[str, Any] | None = None,
        require_doc_id: bool = True,
    ) -> dict[str, Any]:
        allowed = (
            method in ALLOWED_IPC_METHODS
            or (
                self._allow_l1_write
                and self._bridge_level == "L1"
                and method in ALLOWED_L1_WRITE_METHODS
            )
        )
        if not allowed:
            raise IpcBridgeError(
                "READ_ONLY_V0",
                f"Lệnh '{method}' không nằm trong danh sách L0 được phép.",
            )
        if not self._connected and method != "cad.ping":
            raise IpcBridgeError("NOT_CONNECTED", "Chưa kết nối tới cầu nối .NET IPC.")

        request_id = str(uuid.uuid4())
        req: dict[str, Any] = {
            "jsonrpc": "2.0",
            "id": request_id,
            "protocol_version": PROTOCOL_VERSION,
            "method": method,
            "params": params or {},
        }

        if method != "cad.ping":
            req_session = self._require_non_empty_str(
                self._session_id, "SESSION_MISSING", "session_id"
            )
            req["session_id"] = req_session
        if require_doc_id:
            req_doc = self._require_non_empty_str(
                self._document_id, "DOC_ID_MISSING", "document_id"
            )
            req["document_id"] = req_doc

        encoded = json.dumps(req, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        if len(encoded) > MAX_MESSAGE_BYTES:
            raise IpcBridgeError("PAYLOAD_TOO_LARGE", "Yêu cầu vượt quá giới hạn 10 MB.")

        timeout = self._timeouts.get(method, 15.0)
        try:
            raw_resp = self._transport.send_and_receive(encoded, timeout=timeout)
        except IpcBridgeError as exc:
            self._last_error = str(exc)
            if exc.code in ("PIPE_DISCONNECTED", "TIMEOUT"):
                self._connected = False
            raise

        if len(raw_resp) > MAX_MESSAGE_BYTES:
            self._last_error = "PAYLOAD_TOO_LARGE"
            raise IpcBridgeError("PAYLOAD_TOO_LARGE", "Phản hồi vượt quá giới hạn 10 MB.")

        try:
            resp = json.loads(raw_resp.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            self._last_error = f"MALFORMED_JSON: {exc}"
            raise IpcBridgeError("MALFORMED_JSON", f"Phản hồi JSON không hợp lệ: {exc}") from exc

        if not isinstance(resp, dict):
            raise IpcBridgeError("MALFORMED_JSON", "Phản hồi JSON-RPC phải là object.")
        if resp.get("jsonrpc") != "2.0":
            raise IpcBridgeError("PROTOCOL_ERROR", "Trường 'jsonrpc' không phải '2.0'.")
        if resp.get("protocol_version") != PROTOCOL_VERSION:
            raise IpcBridgeError(
                "PROTOCOL_MISMATCH",
                f"Phiên bản giao thức không khớp: nhận {resp.get('protocol_version')!r}, cần {PROTOCOL_VERSION!r}.",
            )
        if resp.get("id") != request_id:
            raise IpcBridgeError(
                "ID_MISMATCH",
                f"request_id không khớp: gửi {request_id!r}, nhận {resp.get('id')!r}.",
            )

        if "error" in resp and resp["error"] is not None:
            err = resp["error"]
            err_code = str(err.get("data", {}).get("code", err.get("code", "RPC_ERROR")))
            err_msg = str(err.get("message", "Lỗi JSON-RPC từ plugin C#."))
            self._last_error = f"[{err_code}] {err_msg}"
            raise IpcBridgeError(err_code, err_msg)

        result = resp.get("result")
        if not isinstance(result, dict):
            raise IpcBridgeError("MALFORMED_JSON", "Trường 'result' phải là object.")

        # Validate session_id strictly on EVERY response (including handshake)
        resp_session = self._require_non_empty_str(
            result.get("session_id"), "SESSION_MISSING", "result.session_id"
        )
        if method != "cad.ping" and resp_session != self._session_id:
            self._connected = False
            raise IpcBridgeError(
                "SESSION_MISMATCH",
                f"Phiên AutoCAD đã thay đổi ({self._session_id} != {resp_session}).",
            )

        # Validate document_id strictly on EVERY drawing read response
        if require_doc_id:
            resp_doc = self._require_non_empty_str(
                result.get("document_id"), "DOC_ID_MISSING", "result.document_id"
            )
            if resp_doc != self._document_id:
                raise IpcBridgeError(
                    "DOC_MISMATCH",
                    f"Bản vẽ đang active đã đổi ({self._document_id} != {resp_doc}). Hãy kết nối lại.",
                )

        self._last_error = ""
        return result

    # --- L0 Read-Only Supported Methods ---

    def connect(self) -> ActionResult:
        try:
            self._transport.open(self._pipe_name, timeout=self._timeouts.get("connect", 2.0))
            self._connected = False
            self._session_id = None
            self._document_id = None
            result = self._call_rpc("cad.ping", {}, require_doc_id=False)
            is_read_only = bool(result.get("read_only", False))
            server_level = str(result.get("bridge_level", "L0")).upper()
            if not is_read_only and not (self._allow_l1_write and server_level == "L1"):
                self._transport.close()
                return ActionResult(
                    ok=False,
                    message="[UNSAFE_SERVER] Plugin C# không ở chế độ read_only L0.",
                    data={"code": "UNSAFE_SERVER"},
                )
            self._bridge_level = "L1" if (self._allow_l1_write and server_level == "L1") else "L0"
            session_id = self._require_non_empty_str(
                result.get("session_id"), "INVALID_HANDSHAKE", "session_id"
            )
            raw_doc_id = result.get("document_id")
            if raw_doc_id is None:
                doc_id = None
            else:
                doc_id = self._require_non_empty_str(
                    raw_doc_id, "INVALID_HANDSHAKE", "document_id"
                )
            self._session_id = session_id
            self._document_id = doc_id
            self._process_id = int(result["process_id"]) if "process_id" in result else None
            self._acad_version = str(result.get("acad_version", ""))
            self._connected = True
            return ActionResult(
                ok=True,
                message=(
                    f"Đã kết nối IPC L0 tới AutoCAD {self._acad_version} "
                    f"(pid={self._process_id}, session={self._session_id})."
                ),
                data={
                    "session_id": self._session_id,
                    "document_id": self._document_id,
                    "process_id": self._process_id,
                    "acad_version": self._acad_version,
                    "read_only": True,
                },
            )
        except IpcBridgeError as exc:
            self._transport.close()
            self._connected = False
            self._last_error = str(exc)
            return ActionResult(ok=False, message=str(exc), data={"code": exc.code})

    def disconnect(self) -> ActionResult:
        self._transport.close()
        self._connected = False
        self._session_id = None
        self._document_id = None
        return ActionResult(ok=True, message="Đã ngắt kết nối .NET IPC L0.")

    def is_connected(self) -> bool:
        return self._connected

    def _update_units(self, result: dict[str, Any]) -> UnitMetadata:
        meta = resolve_unit_metadata(result.get("insunits"))
        self._last_unit_info = meta
        return meta

    def get_drawing_state(self) -> DrawingState:
        if not self._connected:
            return DrawingState(connected=False)
        try:
            result = self._call_rpc("cad.get_drawing_state", {}, require_doc_id=True)
            meta = self._update_units(result)
            layers = [
                LayerInfo(
                    name=str(item["name"]),
                    color_index=int(item.get("color_index", 7)),
                    is_on=bool(item.get("is_on", True)),
                    is_frozen=bool(item.get("is_frozen", False)),
                )
                for item in result.get("layers", [])
            ]
            return DrawingState(
                connected=True,
                drawing_name=str(result.get("drawing_name", "")),
                active_layer=str(result.get("active_layer", "0")),
                layers=layers,
                block_names=[str(b) for b in result.get("block_names", [])],
                modelspace_count=int(result.get("modelspace_count", 0)),
                selection_count=int(result.get("selection_count", 0)),
                unit_status=meta.unit_status,
            )
        except IpcBridgeError as exc:
            self._last_error = str(exc)
            return DrawingState(connected=False)

    def count_blocks(self, block_name_filter: str | None = None) -> list[BlockCount]:
        if not self._connected:
            raise IpcBridgeError("NOT_CONNECTED", "Chưa kết nối tới cầu nối .NET IPC.")
        params: dict[str, Any] = {}
        if block_name_filter is not None:
            params["block_name_filter"] = block_name_filter
        result = self._call_rpc("cad.count_blocks", params, require_doc_id=True)
        self._update_units(result)
        return [
            BlockCount(name=str(item["name"]), count=int(item["count"]))
            for item in result.get("blocks", [])
        ]

    def sum_lengths_by_layer_raw(
        self, layer_filter: str | None = None
    ) -> tuple[UnitMetadata, list[LengthSummary]]:
        """Return explicit (UnitMetadata, raw drawing-unit LengthSummary list)."""
        if not self._connected:
            raise IpcBridgeError("NOT_CONNECTED", "Chưa kết nối tới cầu nối .NET IPC.")
        params: dict[str, Any] = {}
        if layer_filter is not None:
            params["layer_filter"] = layer_filter
        result = self._call_rpc("cad.sum_lengths_by_layer", params, require_doc_id=True)
        meta = self._update_units(result)
        raw_items = [
            LengthSummary(
                layer=str(item["layer"]),
                entity_count=int(item["entity_count"]),
                total_length=float(item["total_length"]),
            )
            for item in result.get("lengths", [])
        ]
        return meta, raw_items

    def sum_lengths_by_layer(self, layer_filter: str | None = None) -> list[LengthSummary]:
        """Return layer lengths normalized to mm exactly once (strict by default).

        Existing callers of CadAdapter assume LengthSummary values are in mm.
        When `strict_units=True` (default), missing/0/unknown INSUNITS raises
        UnitUnknownError before returning any LengthSummary.
        """
        meta, raw_items = self.sum_lengths_by_layer_raw(layer_filter=layer_filter)
        if self._strict_units:
            return normalize_lengths_to_mm(raw_items, meta)
        if meta.unit_status != "KNOWN":
            raise UnitUnknownError(meta.insunits)
        return normalize_lengths_to_mm(raw_items, meta)

    def sum_lengths_by_layer_mm(self, layer_filter: str | None = None) -> list[LengthSummary]:
        """Explicit alias returning millimeter-normalized lengths (single conversion)."""
        meta, raw_items = self.sum_lengths_by_layer_raw(layer_filter=layer_filter)
        return normalize_lengths_to_mm(raw_items, meta)

    def inspect_qa_issues(self) -> QaIssuesSummary:
        """Read-only ModelSpace QA scan via cad.inspect_qa_issues L0 IPC."""
        if not self._connected:
            raise IpcBridgeError("NOT_CONNECTED", "Chưa kết nối tới cầu nối .NET IPC.")
        result = self._call_rpc("cad.inspect_qa_issues", {}, require_doc_id=True)
        return QaIssuesSummary(
            dim_override_count=int(result.get("dim_override_count", 0)),
            dim_override_samples=[str(s) for s in result.get("dim_override_samples", [])],
            non_bylayer_count=int(result.get("non_bylayer_count", 0)),
            non_bylayer_samples=[str(s) for s in result.get("non_bylayer_samples", [])],
            duplicate_block_count=int(result.get("duplicate_block_count", 0)),
            duplicate_block_samples=[str(s) for s in result.get("duplicate_block_samples", [])],
        )

    # --- L1 Typed Atomic Write Methods (only when allow_l1_write=True and server is L1) ---

    def _call_l1_write(self, method: str, params: dict[str, Any], method_label: str) -> ActionResult:
        if not (self._allow_l1_write and self._bridge_level == "L1"):
            return self._reject("READ_ONLY_V0", method_label, "IPC V0 chỉ cho phép đọc L0.")
        try:
            res = self._call_rpc(method, params, require_doc_id=True)
            return ActionResult(
                ok=bool(res.get("ok", True)),
                message=str(res.get("message", f"Đã thực thi {method} (IPC L1).")),
                data={
                    "handle": res.get("handle"),
                    "bridge_level": "L1",
                    "document_id": res.get("document_id"),
                },
            )
        except IpcBridgeError as exc:
            return ActionResult(
                ok=False,
                message=f"[{exc.code}] {exc}",
                data={"code": exc.code, "bridge_level": "L1"},
            )

    def ensure_layer(
        self, name: str, color_index: int = 7, set_active: bool = True
    ) -> ActionResult:
        return self._call_l1_write(
            "cad.ensure_layer",
            {"name": name, "color_index": int(color_index), "set_active": bool(set_active)},
            "ensure_layer",
        )

    def set_selection_layer(self, layer_name: str) -> ActionResult:
        return self._reject("READ_ONLY_V0", "set_selection_layer", "IPC V0 cấm thao tác ghi L3.")

    def add_line(
        self, start: Point2D, end: Point2D, layer: str | None = None
    ) -> ActionResult:
        return self._call_l1_write(
            "cad.add_line",
            {
                "start": [float(start[0]), float(start[1])],
                "end": [float(end[0]), float(end[1])],
                "layer": layer,
            },
            "add_line",
        )

    def add_polyline(
        self,
        points: list[Point2D],
        closed: bool = False,
        layer: str | None = None,
        constant_width: float | None = None,
        linetype: str | None = None,
    ) -> ActionResult:
        return self._call_l1_write(
            "cad.add_polyline",
            {
                "points": [[float(p[0]), float(p[1])] for p in points],
                "closed": bool(closed),
                "constant_width": float(constant_width or 0.0),
                "layer": layer,
            },
            "add_polyline",
        )

    def add_rectangle(
        self, corner1: Point2D, width: float, height: float, layer: str | None = None
    ) -> ActionResult:
        return self._reject("READ_ONLY_V0", "add_rectangle", "IPC V0 chỉ cho phép đọc L0.")

    def add_circle(
        self, center: Point2D, radius: float, layer: str | None = None
    ) -> ActionResult:
        return self._reject("READ_ONLY_V0", "add_circle", "IPC V0 chỉ cho phép đọc L0.")

    def add_text(
        self,
        text: str,
        position: Point2D,
        height: float = 150.0,
        layer: str | None = None,
    ) -> ActionResult:
        return self._call_l1_write(
            "cad.add_text",
            {
                "text": text,
                "position": [float(position[0]), float(position[1])],
                "height": float(height),
                "layer": layer,
            },
            "add_text",
        )

    def add_dim_aligned(
        self,
        p1: Point2D,
        p2: Point2D,
        text_position: Point2D,
        layer: str | None = None,
    ) -> ActionResult:
        return self._reject("READ_ONLY_V0", "add_dim_aligned", "IPC V0 chỉ cho phép đọc L0.")

    def begin_undo_group(self, label: str = "AI_GAUMINE") -> ActionResult:
        return self._call_l1_write(
            "cad.begin_undo_group",
            {"label": label},
            "begin_undo_group",
        )

    def end_undo_group(self) -> ActionResult:
        return self._call_l1_write(
            "cad.end_undo_group",
            {},
            "end_undo_group",
        )

    def send_command(self, command: str) -> ActionResult:
        return self._reject(
            "COMMAND_DISABLED_V0",
            "send_command",
            "IPC V0 cấm tuyệt đối gửi lệnh AutoCAD thô (L3).",
        )

    def pick_point(self, prompt: str, base_point: Point2D | None = None) -> Point2D | None:
        params: dict[str, Any] = {"prompt": str(prompt)}
        if base_point is not None:
            params["base_point"] = [float(base_point[0]), float(base_point[1])]
        prev_timeout = self._timeouts.get("cad.pick_point")
        self._timeouts.setdefault("cad.pick_point", 65.0)
        try:
            result = self._call_rpc("cad.pick_point", params, require_doc_id=True)
        finally:
            if prev_timeout is None:
                self._timeouts.pop("cad.pick_point", None)
        if result.get("cancelled"):
            return None
        pt = result.get("point")
        if isinstance(pt, (list, tuple)) and len(pt) >= 2:
            return (float(pt[0]), float(pt[1]))
        return None

    def pick_polyline_points(self, prompt: str, start_point: Point2D) -> list[Point2D]:
        params: dict[str, Any] = {
            "prompt": str(prompt),
            "start_point": [float(start_point[0]), float(start_point[1])],
        }
        prev_timeout = self._timeouts.get("cad.pick_polyline_points")
        self._timeouts.setdefault("cad.pick_polyline_points", 125.0)
        try:
            result = self._call_rpc("cad.pick_polyline_points", params, require_doc_id=True)
        finally:
            if prev_timeout is None:
                self._timeouts.pop("cad.pick_polyline_points", None)
        raw_pts = result.get("points")
        if not isinstance(raw_pts, list):
            return []
        return [
            (float(p[0]), float(p[1]))
            for p in raw_pts
            if isinstance(p, (list, tuple)) and len(p) >= 2
        ]

    def insert_named_box_block(
        self,
        block_name: str,
        position: Point2D,
        width: float,
        height: float,
        layer: str | None = None,
    ) -> ActionResult:
        return self._reject(
            "READ_ONLY_V0", "insert_named_box_block", "IPC V0 chỉ cho phép đọc L0."
        )

    def insert_hvac_block(
        self,
        block_name: str,
        position: Point2D,
        width: float,
        height: float,
        kind: str = "indoor",
        rotation_deg: float = 0.0,
        layer: str | None = None,
    ) -> ActionResult:
        return self._reject(
            "READ_ONLY_V0", "insert_hvac_block", "IPC V0 chỉ cho phép đọc L0."
        )

    def list_open_documents(self) -> list[str]:
        result = self._call_rpc("cad.list_open_documents", {}, require_doc_id=False)
        docs = result.get("documents")
        if not isinstance(docs, list):
            return []
        return [str(name) for name in docs if str(name).strip()]

    def activate_document(self, drawing_name: str) -> ActionResult:
        return self._reject(
            "NOT_IMPLEMENTED_V0",
            "activate_document",
            "IPC V0 không tự chuyển tab; hãy chuyển tab thủ công trong AutoCAD.",
        )


def try_connect_latest_ipc(
    discovery_dir: Path | None = None,
    transport_factory: Any | None = None,
    timeouts: dict[str, float] | None = None,
    allow_l1_write: bool = True,
) -> DotNetIpcCadAdapter | None:
    """Best-effort auto-discovery of the newest live Gaumine IPC session.

    Returns a connected adapter (L0 or L1 depending on server), or ``None`` if
    no live plugin session is reachable. Never falls back to COM internally.
    """
    base_dir = discovery_dir
    if base_dir is None:
        local_app_data = os.environ.get("LOCALAPPDATA", "").strip()
        if not local_app_data:
            return None
        base_dir = Path(local_app_data) / "Gaumine"
    if not base_dir.is_dir():
        return None

    candidates = sorted(
        base_dir.glob("bridge-session-*.json"),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    eff_timeouts = dict(timeouts) if timeouts else {"connect": 1.0, "ping": 1.5, "state": 3.0, "query": 10.0}
    for path in candidates:
        try:
            data = json.loads(path.read_text(encoding="utf-8-sig"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError):
            continue
        pipe_name = str(data.get("pipe_name", "")).strip()
        if not pipe_name:
            continue
        transport = transport_factory() if transport_factory is not None else None
        adapter = DotNetIpcCadAdapter(
            pipe_name=pipe_name,
            transport=transport,
            timeouts=eff_timeouts,
            allow_l1_write=allow_l1_write,
        )
        try:
            res = adapter.connect()
            if res.ok and adapter.is_connected():
                return adapter
        except Exception:  # noqa: BLE001
            pass
        try:
            adapter.disconnect()
        except Exception:  # noqa: BLE001
            pass
    return None

