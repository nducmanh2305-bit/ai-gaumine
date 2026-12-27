"""Standalone unit tests for DotNetIpcCadAdapter (read-only L0 IPC V0)."""

from __future__ import annotations

import json
import sys
import unittest
from typing import Any, Callable

from app.cad_bridge.base import CadAdapter
from app.cad_bridge.dotnet_ipc import (
    MAX_MESSAGE_BYTES,
    PROTOCOL_VERSION,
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
    doc_id: str = "doc-open-001",
    insunits: int = 4,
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
            return _ok_resp(
                req,
                {
                    "session_id": session_id,
                    "document_id": doc_id,
                    "insunits": insunits,
                    "lengths": [{"layer": "ME-AC-PIPE-GAS", "entity_count": 2, "total_length": 100.0}],
                },
            )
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

        lengths = adapter.sum_lengths_by_layer()
        self.assertEqual(lengths[0].total_length, 100.0)

        # Ensure win32com was never loaded as a fallback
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

        with self.assertRaises(NotImplementedError):
            adapter.pick_point("p")
        with self.assertRaises(NotImplementedError):
            adapter.pick_polyline_points("p", (0, 0))
        with self.assertRaises(NotImplementedError):
            adapter.list_open_documents()

        # None of the blocked calls touched the pipe transport
        self.assertEqual(len(transport.sent), sent_after_connect)

    def test_units_mm_inch_and_unknown_blocked(self) -> None:
        self.assertEqual(resolve_unit_metadata(4).factor_to_mm, 1.0)
        self.assertEqual(resolve_unit_metadata(1).factor_to_mm, 25.4)
        self.assertEqual(resolve_unit_metadata(0).unit_status, "UNKNOWN")
        self.assertEqual(resolve_unit_metadata(99).unit_status, "UNKNOWN")

        # Inches (1): raw stays 100.0, mm becomes 2540.0
        a_in = DotNetIpcCadAdapter(
            r"\\.\pipe\gaumine-cad-v1-in",
            transport=FakePipeTransport(_make_standard_handler(insunits=1)),
        )
        a_in.connect()
        self.assertEqual(a_in.sum_lengths_by_layer()[0].total_length, 100.0)
        self.assertEqual(a_in.sum_lengths_by_layer_mm()[0].total_length, 2540.0)

        # Unknown (0): raw allowed with strict_units=False, mm strictly blocked
        a_unk = DotNetIpcCadAdapter(
            r"\\.\pipe\gaumine-cad-v1-unk",
            transport=FakePipeTransport(_make_standard_handler(insunits=0)),
            strict_units=True,
        )
        a_unk.connect()
        with self.assertRaises(UnitUnknownError):
            a_unk.sum_lengths_by_layer()
        with self.assertRaises(UnitUnknownError):
            a_unk.sum_lengths_by_layer_mm()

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

        # Document tab changed / closed & reopened same path
        state["doc"] = "doc-2"
        with self.assertRaises(IpcBridgeError) as ctx_doc:
            adapter.count_blocks()
        self.assertEqual(ctx_doc.exception.code, "DOC_MISMATCH")

        # Session changed (AutoCAD restarted)
        state["doc"] = "doc-1"
        state["session"] = "sess-2"
        with self.assertRaises(IpcBridgeError) as ctx_sess:
            adapter.count_blocks()
        self.assertEqual(ctx_sess.exception.code, "SESSION_MISMATCH")
        self.assertFalse(adapter.is_connected())

    def test_timeout_disconnect_malformed_protocol_and_acad_busy(self) -> None:
        # Disconnect during connect
        t_disc = FakePipeTransport(_make_standard_handler())
        t_disc.open_error = IpcBridgeError("PIPE_CONNECT_FAILED", "no pipe")
        a_disc = DotNetIpcCadAdapter(r"\\.\pipe\gaumine-cad-v1-d", transport=t_disc)
        self.assertFalse(a_disc.connect().ok)

        # Timeout disconnects cleanly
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

        # Malformed JSON
        def handle_bad(req: dict[str, Any]) -> bytes:
            return b"{not-json"

        a_bad = DotNetIpcCadAdapter(r"\\.\pipe\gaumine-cad-v1-b", transport=FakePipeTransport(handle_bad))
        r_bad = a_bad.connect()
        self.assertFalse(r_bad.ok)
        self.assertEqual(r_bad.data["code"], "MALFORMED_JSON")

        # Protocol mismatch
        def handle_ver(req: dict[str, Any]) -> dict[str, Any]:
            r = _make_standard_handler()(req)
            r["protocol_version"] = "9.9"
            return r

        a_ver = DotNetIpcCadAdapter(r"\\.\pipe\gaumine-cad-v1-v", transport=FakePipeTransport(handle_ver))
        r_ver = a_ver.connect()
        self.assertFalse(r_ver.ok)
        self.assertEqual(r_ver.data["code"], "PROTOCOL_MISMATCH")

        # AutoCAD busy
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
