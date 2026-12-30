"""Standalone unit & regression tests for DotNetIpcCadAdapter (R01-01..R01-06)."""

from __future__ import annotations

import json
import sys
import threading
import time
import unittest
from typing import Any, Callable

from app.cad_bridge.base import CadAdapter
from app.cad_bridge.dotnet_ipc import (
    PROTOCOL_VERSION,
    DeadlineLineExecutor,
    DotNetIpcCadAdapter,
    IpcBridgeError,
    UnitUnknownError,
    resolve_unit_metadata,
)


class FakePipeTransport:
    """In-memory single-line JSON-RPC 2.0 transport simulator."""

    def __init__(self, handler: Callable[[dict[str, Any]], bytes | dict[str, Any]]) -> None:
        self._handler = handler
        self.opened = False
        self.sent: list[dict[str, Any]] = []
        self.open_error: IpcBridgeError | None = None

    def open(self, pipe_name: str, timeout: float) -> None:
        if self.open_error is not None:
            raise self.open_error
        self.opened = True

    def close(self) -> None:
        self.opened = False

    def send_and_receive(self, payload_line: bytes, timeout: float) -> bytes:
        req = json.loads(payload_line.decode("utf-8"))
        self.sent.append(req)
        resp = self._handler(req)
        if isinstance(resp, bytes):
            return resp
        return json.dumps(resp, ensure_ascii=False).encode("utf-8")


class BlockingStreamTransport:
    """Simulates real blocking I/O (silent server or partial-line stall) with real deadline."""

    def __init__(self, mode: str, delay_s: float = 0.5) -> None:
        self.mode = mode  # "silent" | "partial" | "late_reply"
        self.delay_s = delay_s
        self.closed = False
        self._executor = DeadlineLineExecutor()
        self._release = threading.Event()
        self.late_completed = threading.Event()

    def open(self, pipe_name: str, timeout: float) -> None:
        self.closed = False

    def close(self) -> None:
        self.closed = True
        self._release.set()

    def send_and_receive(self, payload_line: bytes, timeout: float) -> bytes:
        def _blocked_io() -> bytes:
            if self.mode == "partial":
                # Emit partial JSON line without newline, then stall
                _ = b'{"jsonrpc":"2.0",'
                self._release.wait(timeout=self.delay_s)
                if self.closed:
                    raise IpcBridgeError("PIPE_DISCONNECTED", "closed during partial read")
                raise IpcBridgeError("PIPE_DISCONNECTED", "partial EOF")
            if self.mode == "late_reply":
                time.sleep(self.delay_s)
                self.late_completed.set()
                req = json.loads(payload_line.decode("utf-8"))
                return json.dumps(_ok_resp(req, {"session_id": "s", "read_only": True})).encode("utf-8")
            # Silent stall until cancelled
            self._release.wait(timeout=self.delay_s)
            raise IpcBridgeError("PIPE_DISCONNECTED", "silent stall cancelled")

        return self._executor.run(timeout=timeout, fn=_blocked_io, on_cancel=self.close)


def _ok_resp(req: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
    return {
        "jsonrpc": "2.0",
        "id": req["id"],
        "protocol_version": PROTOCOL_VERSION,
        "result": result,
    }


def _err_resp(req: dict[str, Any], rpc_code: int, code: str, message: str) -> dict[str, Any]:
    return {
        "jsonrpc": "2.0",
        "id": req["id"],
        "protocol_version": PROTOCOL_VERSION,
        "error": {"code": rpc_code, "message": message, "data": {"code": code}},
    }


def _make_standard_handler(
    session_id: str = "sess-001",
    doc_id: str | None = "doc-open-001",
    insunits: int | None = 4,
) -> Callable[[dict[str, Any]], dict[str, Any]]:
    def handle(req: dict[str, Any]) -> dict[str, Any]:
        method = req["method"]
        if method == "cad.ping":
            return _ok_resp(
                req,
                {
                    "session_id": session_id,
                    "document_id": doc_id,
                    "process_id": 12345,
                    "acad_version": "2027.1 (X.118.0.0)",
                    "read_only": True,
                },
            )
        if method == "cad.get_drawing_state":
            return _ok_resp(
                req,
                {
                    "session_id": session_id,
                    "document_id": doc_id,
                    "drawing_name": "TEST_PLAN.dwg",
                    "active_layer": "A-WALL",
                    "insunits": insunits,
                    "layers": [{"name": "0", "color_index": 7, "is_on": True, "is_frozen": False}],
                    "block_names": ["AC_UNIT"],
                    "modelspace_count": 42,
                    "selection_count": 0,
                },
            )
        if method == "cad.count_blocks":
            return _ok_resp(
                req,
                {
                    "session_id": session_id,
                    "document_id": doc_id,
                    "insunits": insunits,
                    "blocks": [{"name": "AC_UNIT", "count": 4}],
                },
            )
        if method == "cad.sum_lengths_by_layer":
            res: dict[str, Any] = {
                "session_id": session_id,
                "document_id": doc_id,
                "lengths": [{"layer": "ME-AC-PIPE-GAS", "entity_count": 2, "total_length": 100.0}],
            }
            if insunits is not None:
                res["insunits"] = insunits
            return _ok_resp(req, res)
        return _err_resp(req, -32010, "READ_ONLY_V0", "Denied")

    return handle


class TestDotNetIpcCadAdapter(unittest.TestCase):
    def test_implements_all_21_cad_adapter_methods(self) -> None:
        self.assertEqual(len(CadAdapter.__abstractmethods__), 21)
        transport = FakePipeTransport(_make_standard_handler())
        adapter = DotNetIpcCadAdapter(r"\\.\pipe\gaumine-cad-v1-test", transport=transport)
        self.assertIsInstance(adapter, CadAdapter)
        self.assertEqual(len(adapter.__abstractmethods__), 0)

    def test_four_valid_l0_commands_and_no_com_import(self) -> None:
        transport = FakePipeTransport(_make_standard_handler(insunits=4))
        adapter = DotNetIpcCadAdapter(r"\\.\pipe\gaumine-cad-v1-test", transport=transport)
        res = adapter.connect()
        self.assertTrue(res.ok)
        self.assertTrue(adapter.is_connected())
        self.assertEqual(adapter.session_id, "sess-001")
        self.assertEqual(adapter.document_id, "doc-open-001")
        self.assertEqual(adapter.process_id, 12345)

        state = adapter.get_drawing_state()
        self.assertTrue(state.connected)
        self.assertEqual(state.drawing_name, "TEST_PLAN.dwg")
        self.assertEqual(state.modelspace_count, 42)
        self.assertEqual(adapter.last_unit_info.unit_name, "Millimeters")

        blocks = adapter.count_blocks("ac")
        self.assertEqual(len(blocks), 1)
        self.assertEqual(blocks[0].count, 4)

        # 100 mm -> 100.0 mm
        lengths = adapter.sum_lengths_by_layer()
        self.assertEqual(lengths[0].total_length, 100.0)

        self.assertNotIn("win32com", sys.modules)

    def test_rejects_write_raw_and_interactive_methods(self) -> None:
        transport = FakePipeTransport(_make_standard_handler())
        adapter = DotNetIpcCadAdapter(r"\\.\pipe\gaumine-cad-v1-test", transport=transport)
        adapter.connect()
        sent_after_connect = len(transport.sent)

        for call in (
            lambda: adapter.ensure_layer("X"),
            lambda: adapter.set_selection_layer("X"),
            lambda: adapter.add_line((0, 0), (1, 1)),
            lambda: adapter.add_polyline([(0, 0), (1, 1)]),
            lambda: adapter.add_rectangle((0, 0), 10, 10),
            lambda: adapter.add_circle((0, 0), 5),
            lambda: adapter.add_text("hi", (0, 0)),
            lambda: adapter.add_dim_aligned((0, 0), (1, 0), (0.5, 1)),
            lambda: adapter.insert_named_box_block("B", (0, 0), 10, 10),
            lambda: adapter.insert_hvac_block("H", (0, 0), 10, 10),
        ):
            r = call()
            self.assertFalse(r.ok)
            self.assertEqual(r.data["code"], "READ_ONLY_V0")

        cmd = adapter.send_command("ERASE ALL")
        self.assertFalse(cmd.ok)
        self.assertEqual(cmd.data["code"], "COMMAND_DISABLED_V0")

        act = adapter.activate_document("OTHER.dwg")
        self.assertFalse(act.ok)
        self.assertEqual(act.data["code"], "NOT_IMPLEMENTED_V0")

        self.assertEqual(len(transport.sent), sent_after_connect)

    def test_list_open_documents_and_pick_methods(self) -> None:
        base_handler = _make_standard_handler()

        def handler(req: dict[str, Any]) -> dict[str, Any]:
            method = req.get("method")
            if method == "cad.list_open_documents":
                return {
                    "jsonrpc": "2.0",
                    "id": req["id"],
                    "protocol_version": "1.0",
                    "result": {
                        "session_id": "sess-001",
                        "active_document_id": "doc-1",
                        "documents": ["A.dwg", "B.dwg"],
                    },
                }
            if method == "cad.pick_point":
                cancelled = req.get("params", {}).get("prompt") == "cancel"
                return {
                    "jsonrpc": "2.0",
                    "id": req["id"],
                    "protocol_version": "1.0",
                    "result": {
                        "session_id": "sess-001",
                        "document_id": "doc-open-001",
                        "cancelled": cancelled,
                        "point": None if cancelled else [100.5, 200.25],
                    },
                }
            if method == "cad.pick_polyline_points":
                return {
                    "jsonrpc": "2.0",
                    "id": req["id"],
                    "protocol_version": "1.0",
                    "result": {
                        "session_id": "sess-001",
                        "document_id": "doc-open-001",
                        "cancelled": False,
                        "points": [[10.0, 20.0], [30.0, 40.0]],
                    },
                }
            return base_handler(req)

        transport = FakePipeTransport(handler)
        adapter = DotNetIpcCadAdapter(r"\\.\pipe\gaumine-cad-v1-pick", transport=transport)
        self.assertTrue(adapter.connect().ok)

        self.assertEqual(adapter.list_open_documents(), ["A.dwg", "B.dwg"])
        self.assertEqual(adapter.pick_point("pick", base_point=(0.0, 0.0)), (100.5, 200.25))
        self.assertIsNone(adapter.pick_point("cancel"))
        self.assertEqual(
            adapter.pick_polyline_points("next", (0.0, 0.0)),
            [(10.0, 20.0), (30.0, 40.0)],
        )

    def test_r01_01_units_single_mm_normalization_and_unknown_blocked(self) -> None:
        self.assertEqual(resolve_unit_metadata(4).factor_to_mm, 1.0)
        self.assertEqual(resolve_unit_metadata(1).factor_to_mm, 25.4)
        self.assertEqual(resolve_unit_metadata(0).unit_status, "UNKNOWN")
        self.assertEqual(resolve_unit_metadata(99).unit_status, "UNKNOWN")
        self.assertEqual(resolve_unit_metadata(None).unit_status, "UNKNOWN")

        # Millimeters (4): 100 -> 100 mm
        a_mm = DotNetIpcCadAdapter(
            r"\\.\pipe\gaumine-cad-v1-mm",
            transport=FakePipeTransport(_make_standard_handler(insunits=4)),
        )
        a_mm.connect()
        self.assertEqual(a_mm.sum_lengths_by_layer()[0].total_length, 100.0)
        self.assertEqual(a_mm.sum_lengths_by_layer_mm()[0].total_length, 100.0)

        # Inches (1): raw=100.0, default sum_lengths_by_layer() & _mm() BOTH return 2540.0 (converted once!)
        a_in = DotNetIpcCadAdapter(
            r"\\.\pipe\gaumine-cad-v1-in",
            transport=FakePipeTransport(_make_standard_handler(insunits=1)),
        )
        a_in.connect()
        meta_in, raw_in = a_in.sum_lengths_by_layer_raw()
        self.assertEqual(meta_in.unit_name, "Inches")
        self.assertEqual(raw_in[0].total_length, 100.0)
        self.assertEqual(a_in.sum_lengths_by_layer()[0].total_length, 2540.0)
        self.assertEqual(a_in.sum_lengths_by_layer_mm()[0].total_length, 2540.0)

        # Unknown codes (0, 99, missing/None): blocked on default adapter before producing mm output
        for bad_unit in (0, 99, None):
            a_bad = DotNetIpcCadAdapter(
                r"\\.\pipe\gaumine-cad-v1-unk",
                transport=FakePipeTransport(_make_standard_handler(insunits=bad_unit)),
            )
            a_bad.connect()
            with self.assertRaises(UnitUnknownError):
                a_bad.sum_lengths_by_layer()
            with self.assertRaises(UnitUnknownError):
                a_bad.sum_lengths_by_layer_mm()

    def test_r01_02_strict_session_and_document_identity(self) -> None:
        # Ping with no DWG open is allowed as long as session_id is valid
        a_nodoc = DotNetIpcCadAdapter(
            r"\\.\pipe\gaumine-cad-v1-nodoc",
            transport=FakePipeTransport(_make_standard_handler(session_id="sess-ok", doc_id=None)),
        )
        self.assertTrue(a_nodoc.connect().ok)
        self.assertIsNone(a_nodoc.document_id)
        with self.assertRaises(IpcBridgeError) as ctx_nodoc:
            a_nodoc.count_blocks()
        self.assertEqual(ctx_nodoc.exception.code, "DOC_ID_MISSING")

        # Ping with empty/missing session_id must fail handshake
        for bad_sess in ("", "   ", None):
            def handle_bad_sess(req: dict[str, Any], s: Any = bad_sess) -> dict[str, Any]:
                return _ok_resp(req, {"session_id": s, "document_id": "d1", "read_only": True})

            a_bs = DotNetIpcCadAdapter(
                r"\\.\pipe\gaumine-cad-v1-bs",
                transport=FakePipeTransport(handle_bad_sess),
            )
            r_bs = a_bs.connect()
            self.assertFalse(r_bs.ok)
            self.assertEqual(r_bs.data["code"], "SESSION_MISSING")

        # Response missing document_id on drawing read must be rejected
        def handle_missing_doc(req: dict[str, Any]) -> dict[str, Any]:
            if req["method"] == "cad.ping":
                return _ok_resp(req, {"session_id": "sess-1", "document_id": "doc-1", "read_only": True})
            return _ok_resp(req, {"session_id": "sess-1", "blocks": [], "insunits": 4})

        a_md = DotNetIpcCadAdapter(
            r"\\.\pipe\gaumine-cad-v1-md",
            transport=FakePipeTransport(handle_missing_doc),
        )
        a_md.connect()
        with self.assertRaises(IpcBridgeError) as ctx_md:
            a_md.count_blocks()
        self.assertEqual(ctx_md.exception.code, "DOC_ID_MISSING")

    def test_session_mismatch_and_doc_mismatch(self) -> None:
        state = {"session": "sess-1", "doc": "doc-1"}

        def handle(req: dict[str, Any]) -> dict[str, Any]:
            return _ok_resp(
                req,
                {
                    "session_id": state["session"],
                    "document_id": state["doc"],
                    "read_only": True,
                    "insunits": 4,
                    "blocks": [],
                },
            )

        adapter = DotNetIpcCadAdapter(r"\\.\pipe\gaumine-cad-v1-m", transport=FakePipeTransport(handle))
        self.assertTrue(adapter.connect().ok)

        state["doc"] = "doc-2"
        with self.assertRaises(IpcBridgeError) as ctx_doc:
            adapter.count_blocks()
        self.assertEqual(ctx_doc.exception.code, "DOC_MISMATCH")

        state["doc"] = "doc-1"
        state["session"] = "sess-2"
        with self.assertRaises(IpcBridgeError) as ctx_sess:
            adapter.count_blocks()
        self.assertEqual(ctx_sess.exception.code, "SESSION_MISMATCH")
        self.assertFalse(adapter.is_connected())

    def test_r01_03_real_blocking_timeout_and_late_response_discard(self) -> None:
        # 1. Silent blocking server hits real wall-clock timeout & closes transport
        t_silent = BlockingStreamTransport(mode="silent", delay_s=0.6)
        a_silent = DotNetIpcCadAdapter(
            r"\\.\pipe\gaumine-cad-v1-silent",
            transport=t_silent,
            timeouts={"cad.ping": 0.12},
        )
        t0 = time.monotonic()
        r_silent = a_silent.connect()
        elapsed = time.monotonic() - t0
        self.assertFalse(r_silent.ok)
        self.assertEqual(r_silent.data["code"], "TIMEOUT")
        self.assertTrue(t_silent.closed)
        self.assertLess(elapsed, 0.45)

        # 2. Partial JSON line without newline hits real wall-clock timeout
        t_partial = BlockingStreamTransport(mode="partial", delay_s=0.6)
        a_partial = DotNetIpcCadAdapter(
            r"\\.\pipe\gaumine-cad-v1-partial",
            transport=t_partial,
            timeouts={"cad.ping": 0.12},
        )
        t1 = time.monotonic()
        r_partial = a_partial.connect()
        elapsed_p = time.monotonic() - t1
        self.assertFalse(r_partial.ok)
        self.assertEqual(r_partial.data["code"], "TIMEOUT")
        self.assertTrue(t_partial.closed)
        self.assertLess(elapsed_p, 0.45)

        # 3. Late response completes after timeout but is discarded by generation guard
        t_late = BlockingStreamTransport(mode="late_reply", delay_s=0.25)
        a_late = DotNetIpcCadAdapter(
            r"\\.\pipe\gaumine-cad-v1-late",
            transport=t_late,
            timeouts={"cad.ping": 0.08},
        )
        r_late = a_late.connect()
        self.assertFalse(r_late.ok)
        self.assertEqual(r_late.data["code"], "TIMEOUT")
        self.assertFalse(a_late.is_connected())
        self.assertTrue(t_late.late_completed.wait(timeout=0.5))
        self.assertFalse(a_late.is_connected())

    def test_timeout_disconnect_malformed_protocol_and_acad_busy(self) -> None:
        t_disc = FakePipeTransport(_make_standard_handler())
        t_disc.open_error = IpcBridgeError("PIPE_CONNECT_FAILED", "no pipe")
        a_disc = DotNetIpcCadAdapter(r"\\.\pipe\gaumine-cad-v1-d", transport=t_disc)
        self.assertFalse(a_disc.connect().ok)

        def handle_timeout(req: dict[str, Any]) -> dict[str, Any]:
            if req["method"] == "cad.ping":
                return _make_standard_handler()(req)
            raise IpcBridgeError("TIMEOUT", "timed out")

        a_to = DotNetIpcCadAdapter(r"\\.\pipe\gaumine-cad-v1-t", transport=FakePipeTransport(handle_timeout))
        a_to.connect()
        with self.assertRaises(IpcBridgeError) as ctx_to:
            a_to.count_blocks()
        self.assertEqual(ctx_to.exception.code, "TIMEOUT")
        self.assertFalse(a_to.is_connected())

        def handle_bad(req: dict[str, Any]) -> bytes:
            return b"{not-json"

        a_bad = DotNetIpcCadAdapter(r"\\.\pipe\gaumine-cad-v1-b", transport=FakePipeTransport(handle_bad))
        r_bad = a_bad.connect()
        self.assertFalse(r_bad.ok)
        self.assertEqual(r_bad.data["code"], "MALFORMED_JSON")

        def handle_ver(req: dict[str, Any]) -> dict[str, Any]:
            r = _make_standard_handler()(req)
            r["protocol_version"] = "9.9"
            return r

        a_ver = DotNetIpcCadAdapter(r"\\.\pipe\gaumine-cad-v1-v", transport=FakePipeTransport(handle_ver))
        r_ver = a_ver.connect()
        self.assertFalse(r_ver.ok)
        self.assertEqual(r_ver.data["code"], "PROTOCOL_MISMATCH")

        def handle_busy(req: dict[str, Any]) -> dict[str, Any]:
            if req["method"] == "cad.ping":
                return _make_standard_handler()(req)
            return _err_resp(req, -32020, "ACAD_BUSY", "Command active")

        a_busy = DotNetIpcCadAdapter(r"\\.\pipe\gaumine-cad-v1-busy", transport=FakePipeTransport(handle_busy))
        a_busy.connect()
        with self.assertRaises(IpcBridgeError) as ctx_busy:
            a_busy.sum_lengths_by_layer()
        self.assertEqual(ctx_busy.exception.code, "ACAD_BUSY")


if __name__ == "__main__":
    unittest.main()
