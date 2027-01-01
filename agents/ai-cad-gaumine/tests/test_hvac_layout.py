"""Unit tests for 1-to-1 split AC layout engine."""

from __future__ import annotations

import unittest

from app.cad_bridge.mock_adapter import MockCadAdapter
from app.hvac_designer import AcUnitSpec, draw_split_ac_1_to_1


class TestHvacLayout(unittest.TestCase):
    def test_draw_split_ac_1_to_1_creates_layers_blocks_and_pipes(self) -> None:
        cad = MockCadAdapter()
        cad.connect()

        spec = AcUnitSpec(unit_code="AC01", model_name="Daikin FTKB25", btu=9000)
        res = draw_split_ac_1_to_1(
            cad=cad,
            spec=spec,
            indoor_pos=(1000.0, 2000.0),
            outdoor_pos=(5000.0, 4000.0),
            drain_pos=(1000.0, 500.0),
        )
        self.assertTrue(res.ok)
        self.assertEqual(res.indoor_block, "DL_DAIKIN_FTKB25_9000BTU_AC01")
        self.assertEqual(res.outdoor_block, "DN_DAIKIN_FTKB25_9000BTU_AC01")
        # Gas pipe: |5000-1000| + |4000-2000| = 6000 mm = 6.0 m
        self.assertEqual(res.gas_pipe_length_m, 6.0)
        # Drain pipe: |500-2000| = 1500 mm = 1.5 m
        self.assertEqual(res.drain_pipe_length_m, 1.5)

        state = cad.get_drawing_state()
        layer_names = {l.name for l in state.layers}
        self.assertTrue(
            {"ME-AC-INDOOR", "ME-AC-OUTDOOR", "ME-AC-PIPE-GAS", "ME-AC-PIPE-DRAIN"}
            <= layer_names
        )

        blocks = {b.name: b.count for b in cad.count_blocks("AC01")}
        self.assertEqual(blocks["DL_DAIKIN_FTKB25_9000BTU_AC01"], 1)
        self.assertEqual(blocks["DN_DAIKIN_FTKB25_9000BTU_AC01"], 1)

    def test_catalog_sync_and_custom_dimensions(self) -> None:
        from app.hvac_designer import find_model_spec, get_models_for_btu

        models_9k = get_models_for_btu(9000)
        self.assertTrue(all(m.btu == 9000 for m in models_9k))
        self.assertEqual(models_9k[0].model_name, "DAIKIN_FTKB25YVMV")

        spec_18k = find_model_spec("DAIKIN_FTKB50YVMV", 18000)
        self.assertEqual(spec_18k.indoor_size, (990.0, 275.0))
        self.assertEqual(spec_18k.copper_pipe, "Ø6.35/Ø12.7")

    def test_direction_angle_custom_pipes_and_hvac_export(self) -> None:
        import tempfile
        from pathlib import Path
        from app.hvac_designer import export_hvac_takeoff, rotation_from_direction

        self.assertEqual(rotation_from_direction((0.0, 0.0), (0.0, -500.0)), 0.0)
        self.assertEqual(rotation_from_direction((0.0, 0.0), (500.0, 0.0)), 90.0)

        cad = MockCadAdapter()
        cad.connect()
        spec = AcUnitSpec(unit_code="AC02-12K", model_name="DAIKIN_FTKB35YVMV", btu=12000)
        res = draw_split_ac_1_to_1(
            cad=cad,
            spec=spec,
            indoor_pos=(0.0, 0.0),
            outdoor_pos=(3000.0, 0.0),
            drain_pos=(0.0, -2000.0),
            gas_path=[(0.0, 0.0), (0.0, 1000.0), (3000.0, 1000.0), (3000.0, 0.0)],
            drain_path=[(0.0, 0.0), (0.0, -2000.0)],
        )
        self.assertEqual(res.gas_pipe_length_m, 5.0)
        self.assertEqual(res.drain_pipe_length_m, 2.0)

        with tempfile.TemporaryDirectory() as tmp:
            import json

            csv_p, json_p = export_hvac_takeoff([(spec, res)], tmp)
            self.assertTrue(Path(csv_p).exists())
            self.assertTrue(Path(json_p).exists())
            csv_text = Path(csv_p).read_text(encoding="utf-8-sig")
            self.assertIn("AC02-12K", csv_text)
            self.assertIn("DL", csv_text)
            self.assertIn("2.30", csv_text)
            payload = json.loads(Path(json_p).read_text(encoding="utf-8"))
            self.assertEqual(payload["units"][0]["ac_type"], "DL")
            self.assertEqual(payload["units"][0]["indoor_elevation_m"], 2.3)

            cs_spec = AcUnitSpec(
                unit_code="ACPK-12K",
                model_name="DAIKIN_FTKB35YVMV",
                btu=12000,
                indoor_elevation_m=2.65,
                ac_type="cassette",
            )
            slug_csv, slug_json = export_hvac_takeoff(
                [(cs_spec, res)], tmp, project_slug="nha-pho-q7"
            )
            self.assertTrue(slug_csv.endswith("hvac_takeoff_nha-pho-q7.csv"))
            self.assertTrue(slug_json.endswith("hvac_takeoff_nha-pho-q7.json"))
            slug_payload = json.loads(Path(slug_json).read_text(encoding="utf-8"))
            self.assertEqual(slug_payload["units"][0]["ac_type"], "CS")
            self.assertEqual(slug_payload["units"][0]["indoor_elevation_m"], 2.65)
            slug_csv_text = Path(slug_csv).read_text(encoding="utf-8-sig")
            self.assertIn("CS", slug_csv_text)
            self.assertIn("2.65", slug_csv_text)

    def test_pipe_styling_and_schedule_table(self) -> None:
        from app.hvac_designer import draw_hvac_table

        cad = MockCadAdapter()
        cad.connect()
        spec = AcUnitSpec(unit_code="AC01-9K", model_name="DAIKIN_FTKB25YVMV", btu=9000)
        res = draw_split_ac_1_to_1(
            cad=cad,
            spec=spec,
            indoor_pos=(0.0, 0.0),
            outdoor_pos=(3000.0, 0.0),
            drain_pos=(0.0, -1500.0),
        )
        gas_polys = [
            e for e in cad._entities
            if e.kind == "Polyline" and e.layer == "ME-AC-PIPE-GAS"
        ]
        drain_polys = [
            e for e in cad._entities
            if e.kind == "Polyline" and e.layer == "ME-AC-PIPE-DRAIN"
        ]
        self.assertEqual(gas_polys[0].payload.get("constant_width"), 25.0)
        self.assertEqual(drain_polys[0].payload.get("linetype"), "DASHED")

        tbl = draw_hvac_table(cad, (10000.0, 5000.0), [(spec, res)])
        self.assertTrue(tbl.ok)
        texts = [
            e.payload.get("text")
            for e in cad._entities
            if e.kind == "Text" and e.layer == "ME-AC-TEXT"
        ]
        self.assertIn("BANG THONG KE DIEU HOA (AI CAD GAUMINE)", texts)
        self.assertIn("TONG", texts)

    def test_fillet_polyline_and_longest_segment_midpoint(self) -> None:
        from app.hvac_designer.layout_engine import fillet_polyline, longest_segment_midpoint

        l_shape = [(0.0, 0.0), (2000.0, 0.0), (2000.0, 600.0)]
        rounded = fillet_polyline(l_shape, radius=150.0, arc_segments=5)
        self.assertEqual(rounded[0], (0.0, 0.0))
        self.assertEqual(rounded[-1], (2000.0, 600.0))
        self.assertGreater(len(rounded), len(l_shape))
        self.assertNotIn((2000.0, 0.0), rounded)

        # Short segments clamp safely without self-intersection
        short = [(0.0, 0.0), (100.0, 0.0), (100.0, 100.0)]
        self.assertGreater(len(fillet_polyline(short, radius=500.0)), 3)

        # Longest leg of l_shape is (0,0)->(2000,0), so midpoint is (1000, 0)
        self.assertEqual(longest_segment_midpoint(l_shape), (1000.0, 0.0))


if __name__ == "__main__":
    unittest.main()
