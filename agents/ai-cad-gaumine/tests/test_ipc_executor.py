"""Tests for optional IPC L0 read-only fast-path in AgentExecutor."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from app.agent_core.executor import AgentExecutor, PlannedAction
from app.cad_bridge.base import BlockCount, DrawingState, LengthSummary
from app.cad_bridge.dotnet_ipc import IpcBridgeError, try_connect_latest_ipc
from app.cad_bridge.mock_adapter import MockCadAdapter
from app.config import AppConfig


class _FakeIpcReadAdapter:
    def __init__(self, fail: bool = False) -> None:
        self._fail = fail

    def get_drawing_state(self) -> DrawingState:
        if self._fail:
            raise IpcBridgeError("DOC_MISMATCH", "drawing switched")
        return DrawingState(connected=True, drawing_name="IPC_TEST.dwg", active_layer="0")

    def count_blocks(self, block_name_filter: str | None = None) -> list[BlockCount]:
        if self._fail:
            raise IpcBridgeError("TIMEOUT", "pipe timeout")
        return [BlockCount(name="AC01_DL", count=4)]

    def sum_lengths_by_layer(self, layer_filter: str | None = None) -> list[LengthSummary]:
        if self._fail:
            raise IpcBridgeError("UNIT_UNKNOWN", "unknown units")
        return [LengthSummary(layer="ME-AC-PIPE-GAS", entity_count=2, total_length=5500.0)]


class TestIpcExecutorFastPath(unittest.TestCase):
    def _make_config(self, tmp_dir: str) -> AppConfig:
        return AppConfig(export_dir=tmp_dir)

    def test_count_blocks_uses_ipc_when_available(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            com = MockCadAdapter()
            com.connect()
            exe = AgentExecutor(com, self._make_config(tmp), ipc_read_adapter=_FakeIpcReadAdapter())  # type: ignore[arg-type]
            res = exe.execute_action(PlannedAction(tool="count_blocks", args={}))
            self.assertTrue(res.ok)
            self.assertEqual(res.data["read_backend"], "dotnet_ipc")
            self.assertIn("[IPC L0]", res.message)
            self.assertIn("AC01_DL: 4", res.message)

    def test_sum_lengths_uses_ipc_when_available(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            com = MockCadAdapter()
            com.connect()
            exe = AgentExecutor(com, self._make_config(tmp), ipc_read_adapter=_FakeIpcReadAdapter())  # type: ignore[arg-type]
            res = exe.execute_action(PlannedAction(tool="sum_lengths_by_layer", args={}))
            self.assertTrue(res.ok)
            self.assertEqual(res.data["read_backend"], "dotnet_ipc")
            self.assertIn("[IPC L0]", res.message)
            self.assertIn("ME-AC-PIPE-GAS", res.message)

    def test_export_csv_uses_ipc_and_records_backend(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            com = MockCadAdapter()
            com.connect()
            exe = AgentExecutor(com, self._make_config(tmp), ipc_read_adapter=_FakeIpcReadAdapter())  # type: ignore[arg-type]
            res = exe.execute_action(
                PlannedAction(tool="export_takeoff_csv", args={"filename": "ipc_test.csv"})
            )
            self.assertTrue(res.ok)
            self.assertEqual(res.data["read_backend"], "dotnet_ipc")
            self.assertIn("[IPC L0]", res.message)
            payload = json.loads((Path(tmp) / "AI_GAUMINE_CAD_LATEST.json").read_text(encoding="utf-8"))
            self.assertEqual(payload["read_backend"], "dotnet_ipc")
            self.assertEqual(payload["drawing_name"], "IPC_TEST.dwg")

    def test_falls_back_to_default_adapter_when_ipc_fails(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            com = MockCadAdapter()
            com.connect()
            exe = AgentExecutor(
                com,
                self._make_config(tmp),
                ipc_read_adapter=_FakeIpcReadAdapter(fail=True),  # type: ignore[arg-type]
            )
            res = exe.execute_action(PlannedAction(tool="count_blocks", args={}))
            self.assertTrue(res.ok)
            self.assertEqual(res.data["read_backend"], "com")
            self.assertNotIn("[IPC L0]", res.message)

    def test_try_connect_latest_ipc_missing_dir_returns_none(self) -> None:
        self.assertIsNone(try_connect_latest_ipc(Path("/nonexistent_gaumine_ipc_dir_xyz")))


if __name__ == "__main__":
    unittest.main()
