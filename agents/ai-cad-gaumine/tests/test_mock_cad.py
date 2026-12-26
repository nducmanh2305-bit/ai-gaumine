"""Unit tests for MockCadAdapter."""

from __future__ import annotations

import unittest

from app.cad_bridge.mock_adapter import MockCadAdapter


class TestMockCadAdapter(unittest.TestCase):
    def setUp(self) -> None:
        self.cad = MockCadAdapter()

    def test_requires_connection_before_operations(self) -> None:
        self.assertFalse(self.cad.is_connected())
        res = self.cad.ensure_layer("NOI_THAT")
        self.assertFalse(res.ok)
        self.cad.connect()
        self.assertTrue(self.cad.is_connected())
        self.assertEqual(self.cad.list_open_documents(), ["NoiThat_CanHo_A1.dwg"])
        self.assertTrue(self.cad.activate_document("MatBang_DienNuoc.dwg").ok)
        self.assertEqual(self.cad.get_drawing_state().drawing_name, "MatBang_DienNuoc.dwg")
        self.assertTrue(self.cad.disconnect().ok)
        self.assertFalse(self.cad.is_connected())

    def test_connect_and_draw_basic_entities(self) -> None:
        self.assertTrue(self.cad.connect().ok)
        state = self.cad.get_drawing_state()
        self.assertTrue(state.connected)
        self.assertEqual(state.drawing_name, "NoiThat_CanHo_A1.dwg")

        layer_res = self.cad.ensure_layer("A-CABINET", color_index=4, set_active=True)
        self.assertTrue(layer_res.ok)
        self.assertEqual(self.cad.get_drawing_state().active_layer, "A-CABINET")

        self.assertTrue(self.cad.add_rectangle((0.0, 0.0), 2400.0, 600.0).ok)
        self.assertTrue(self.cad.add_circle((500.0, 500.0), 150.0).ok)
        self.assertTrue(self.cad.add_text("TU BEP", (100.0, 100.0)).ok)
        self.assertTrue(
            self.cad.add_dim_aligned((0.0, 0.0), (2400.0, 0.0), (1200.0, -300.0)).ok
        )

        lengths = {s.layer: s for s in self.cad.sum_lengths_by_layer()}
        self.assertIn("A-CABINET", lengths)
        # Perimeter of 2400x600 rectangle = 6000.0
        self.assertEqual(lengths["A-CABINET"].total_length, 6000.0)

    def test_count_blocks_and_selection_layer(self) -> None:
        self.cad.connect()
        blocks = {b.name: b.count for b in self.cad.count_blocks()}
        self.assertEqual(blocks["CUA_GO_900"], 2)
        self.assertEqual(blocks["TU_AO_2400"], 1)

        move_res = self.cad.set_selection_layer("A-DEMO")
        self.assertTrue(move_res.ok)
        self.assertEqual(move_res.data["changed_count"], 1)


if __name__ == "__main__":
    unittest.main()
