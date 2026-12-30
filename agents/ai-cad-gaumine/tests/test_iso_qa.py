"""Unit tests for Stage 4 ISO QA checker and customizable HVAC indoor elevation."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from app.cad_bridge.mock_adapter import MockCadAdapter
from app.hvac_designer import AcUnitSpec, draw_split_ac_1_to_1
from app.project import check_drawing_against_iso, parse_iso_layers


class TestIsoQaAndElevation(unittest.TestCase):
    def test_parse_iso_layers_and_check_drawing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            iso_dir = Path(tmp)
            (iso_dir / "Mau_iso.md").write_text(
                "# QUY CHUẨN ISO\n"
                "## Danh sách Layer & Màu (ACI)\n"
                "- KT-TUONG (màu 7)\n"
                "- ME-AC-OUTDOOR (màu 3)\n"
                "- KT-NOI-THAT (màu 2)\n",
                encoding="utf-8",
            )
            expected = parse_iso_layers(iso_dir)
            self.assertEqual(expected, {"KT-TUONG": 7, "ME-AC-OUTDOOR": 3, "KT-NOI-THAT": 2})

            cad = MockCadAdapter()
            self.assertFalse(check_drawing_against_iso(cad, iso_dir).ok)

            cad.connect()
            cad.ensure_layer("KT-TUONG", color_index=7, set_active=False)
            cad.ensure_layer("ME-AC-OUTDOOR", color_index=1, set_active=False)  # wrong color (1 vs 3)

            res = check_drawing_against_iso(cad, iso_dir)
            self.assertFalse(res.ok)
            self.assertEqual(res.data["matched"], 1)
            self.assertEqual(res.data["missing"], ["KT-NOI-THAT"])
            self.assertEqual(len(res.data["wrong_color"]), 1)

    def test_hvac_custom_indoor_elevation_tag(self) -> None:
        cad = MockCadAdapter()
        cad.connect()
        spec = AcUnitSpec(
            unit_code="AC02",
            model_name="DAIKIN_FTKB35YVMV",
            btu=12000,
            indoor_elevation_m=2.60,
        )
        res = draw_split_ac_1_to_1(cad, spec, (0.0, 0.0), (2000.0, 0.0), (0.0, -1500.0))
        self.assertTrue(res.ok)
        texts = [e.payload.get("text", "") for e in cad._entities if e.kind == "Text"]
        self.assertTrue(any("| H=+2.60m" in t for t in texts))

    def test_fix_iso_layers_and_cassette_ducted_blocks(self) -> None:
        from app.project import fix_drawing_iso_layers

        with tempfile.TemporaryDirectory() as tmp:
            iso_dir = Path(tmp)
            (iso_dir / "Chuan_iso.md").write_text(
                "- KT-TUONG (màu 7)\n- ME-AC-OUTDOOR (màu 3)\n",
                encoding="utf-8",
            )
            cad = MockCadAdapter()
            cad.connect()
            cad.ensure_layer("ME-AC-OUTDOOR", color_index=1, set_active=False)

            fix_res = fix_drawing_iso_layers(cad, iso_dir)
            self.assertTrue(fix_res.ok)
            self.assertEqual(fix_res.data["created"], ["KT-TUONG"])
            self.assertEqual(fix_res.data["recolored"], ["ME-AC-OUTDOOR"])
            self.assertTrue(check_drawing_against_iso(cad, iso_dir).ok)

            cs_res = draw_split_ac_1_to_1(
                cad,
                AcUnitSpec("AC03", "DAIKIN_FTKB50YVMV", 18000, ac_type="cassette"),
                (0.0, 0.0),
                (3000.0, 0.0),
                (0.0, -2000.0),
            )
            self.assertTrue(cs_res.indoor_block.startswith("CS_"))

            og_res = draw_split_ac_1_to_1(
                cad,
                AcUnitSpec("AC04", "DAIKIN_FTKB60YVMV", 24000, ac_type="ducted"),
                (0.0, 3000.0),
                (3000.0, 3000.0),
                (0.0, 1500.0),
            )
            self.assertTrue(og_res.indoor_block.startswith("OG_"))


if __name__ == "__main__":
    unittest.main()
