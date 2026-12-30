"""Unit tests for DotNetIpcCadAdapter L1 typed atomic write mode."""

from __future__ import annotations

import json
import unittest
from typing import Any

from app.cad_bridge.dotnet_ipc import DotNetIpcCadAdapter


class _FakeL1Transport:
    def __init__(self) -> None:
        self.opened = False
        self.calls: list[dict[str, Any]] = []

    def open(self, pipe_name: str, timeout: float) -> None:
        self.opened = True

    def close(self) -> None:
        self.opened = False

    def send_and_receive(self, payload_line: bytes, timeout: float) -> bytes:
        req = json.loads(payload_line.decode("utf-8"))
        self.calls.append(req)
        method = req["method"]
        if method == "cad.ping":
            result = {
                "session_id": "sess-l1",
                "document_id": "doc-1",
                "process_id": 1234,
                "acad_version": "26.0s",
                "read_only": False,
                "bridge_level": "L1",
            }
        else:
            result = {
                "session_id": "sess-l1",
                "document_id": "doc-1",
                "ok": True,
                "message": f"OK {method}",
                "handle": "FF01",
            }
        return (
            json.dumps(
                {
                    "jsonrpc": "2.0",
                    "id": req["id"],
                    "protocol_version": "1.0",
                    "result": result,
                }
            )
            + "\n"
        ).encode("utf-8")


class TestDotNetIpcL1(unittest.TestCase):
    def test_l0_client_rejects_l1_server_by_default(self) -> None:
        adapter = DotNetIpcCadAdapter(pipe_name="test", transport=_FakeL1Transport())
        res = adapter.connect()
        self.assertFalse(res.ok)
        self.assertEqual(res.data["code"], "UNSAFE_SERVER")

    def test_l1_client_executes_four_typed_writes_and_blocks_raw_command(self) -> None:
        transport = _FakeL1Transport()
        adapter = DotNetIpcCadAdapter(
            pipe_name="test",
            transport=transport,
            allow_l1_write=True,
        )
        conn = adapter.connect()
        self.assertTrue(conn.ok)
        self.assertEqual(adapter.bridge_level, "L1")

        self.assertTrue(adapter.ensure_layer("ME-AC-PIPE-GAS", 1, True).ok)
        self.assertTrue(adapter.add_line((0, 0), (100, 200), layer="0").ok)
        self.assertTrue(
            adapter.add_polyline([(0, 0), (500, 0), (500, 300)], layer="ME-AC-PIPE-GAS", constant_width=25.0).ok
        )
        self.assertTrue(adapter.add_text("AC01", (10, 20), height=180.0).ok)

        # Raw command and L3 selection mutations remain strictly blocked
        raw = adapter.send_command("ERASE ALL")
        self.assertFalse(raw.ok)
        self.assertEqual(raw.data["code"], "COMMAND_DISABLED_V0")
        sel = adapter.set_selection_layer("0")
        self.assertFalse(sel.ok)
        self.assertEqual(sel.data["code"], "READ_ONLY_V0")

        sent_methods = [c["method"] for c in transport.calls]
        self.assertEqual(
            sent_methods,
            ["cad.ping", "cad.ensure_layer", "cad.add_line", "cad.add_polyline", "cad.add_text"],
        )


if __name__ == "__main__":
    unittest.main()
