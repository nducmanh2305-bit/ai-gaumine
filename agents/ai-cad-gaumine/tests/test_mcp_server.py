"""Unit tests for AutoCadMcpTools."""

from __future__ import annotations

import json
import unittest

from app.cad_bridge.mock_adapter import MockCadAdapter
from app.mcp_server import AutoCadMcpTools


class TestMcpServer(unittest.TestCase):
    def setUp(self) -> None:
        self.cad = MockCadAdapter()
        self.tools = AutoCadMcpTools(self.cad)

    def test_mcp_tools_auto_connect_and_execute(self) -> None:
        state = json.loads(self.tools.cad_get_drawing_state())
        self.assertTrue(state["connected"])
        self.assertEqual(state["drawing_name"], "NoiThat_CanHo_A1.dwg")

        layer_res = json.loads(self.tools.cad_ensure_layer("MCP_WALL", color_index=1))
        self.assertTrue(layer_res["ok"])

        rect_res = json.loads(self.tools.cad_add_rectangle(0, 0, 1200, 500))
        self.assertTrue(rect_res["ok"])

        blocks = json.loads(self.tools.cad_count_blocks())
        self.assertTrue(len(blocks["blocks"]) >= 2)


if __name__ == "__main__":
    unittest.main()
