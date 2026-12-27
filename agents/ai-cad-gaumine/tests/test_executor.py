"""Unit tests for AgentExecutor and offline Vietnamese planner."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from app.agent_core.executor import AgentExecutor, PlannedAction
from app.cad_bridge.mock_adapter import MockCadAdapter
from app.config import AppConfig


class TestAgentExecutor(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.config = AppConfig(llm_api_key="", export_dir=self.tmp_dir.name)
        self.cad = MockCadAdapter()
        self.cad.connect()
        self.executor = AgentExecutor(cad=self.cad, config=self.config)

    def tearDown(self) -> None:
        self.tmp_dir.cleanup()

    def test_offline_plan_layer_and_rectangle(self) -> None:
        plan = self.executor.plan("Tạo layer NOI_THAT rồi vẽ hình chữ nhật 2400x600")
        self.assertTrue(plan.used_fallback)
        self.assertEqual([a.tool for a in plan.actions], ["ensure_layer", "add_rectangle"])

        results = self.executor.execute_plan(plan.actions)
        self.assertTrue(all(r.ok for r in results))
        self.assertEqual(self.cad.get_drawing_state().active_layer, "NOI_THAT")

    def test_offline_plan_count_and_export_csv(self) -> None:
        plan = self.executor.plan("Đếm block và xuất csv")
        results = self.executor.execute_plan(plan.actions)
        self.assertTrue(all(r.ok for r in results))

        csv_path = Path(self.tmp_dir.name) / "takeoff_report.csv"
        json_path = Path(self.tmp_dir.name) / "AI_GAUMINE_CAD_LATEST.json"
        self.assertTrue(csv_path.exists())
        self.assertTrue(json_path.exists())
        content = csv_path.read_text(encoding="utf-8-sig")
        self.assertIn("CUA_GO_900", content)
        self.assertIn("A-WALL", content)
        self.assertIn("AI_CAD_GAUMINE", json_path.read_text(encoding="utf-8"))

    def test_mutating_batch_tool_requires_confirmation(self) -> None:
        action = PlannedAction(
            tool="set_selection_layer",
            args={"layer_name": "A-WALL"},
            requires_confirmation=True,
        )
        self.assertTrue(action.requires_confirmation)
        res = self.executor.execute_action(action)
        self.assertTrue(res.ok)

    def test_local_ai_helpers(self) -> None:
        from app.agent_core.llm_client import LLMClient

        self.assertTrue(LLMClient._is_local_endpoint("http://localhost:11434/v1"))
        self.assertTrue(LLMClient._is_local_endpoint("http://127.0.0.1:1234/v1"))
        self.assertFalse(
            LLMClient._is_local_endpoint("https://generativelanguage.googleapis.com/v1beta")
        )
        parsed = LLMClient._extract_json('```json\n{"reasoning": "ok", "actions": []}\n```')
        self.assertEqual(parsed["reasoning"], "ok")

    def test_export_csv_reports_errors(self) -> None:
        self.cad.disconnect()
        res_disc = self.executor.execute_action(
            PlannedAction(tool="export_takeoff_csv", args={})
        )
        self.assertFalse(res_disc.ok)
        self.assertIn("Chưa kết nối AutoCAD", res_disc.message)


if __name__ == "__main__":
    unittest.main()
