"""Unit tests for the local 3DNT PDF / SketchUp (.skp) reference store."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from app.screen_context.reference_store import (
    add_reference_files,
    build_reference_context,
    clear_references,
    list_references,
)


class TestReferenceStore(unittest.TestCase):
    def test_add_list_context_and_clear_references(self) -> None:
        with tempfile.TemporaryDirectory() as src_tmp, tempfile.TemporaryDirectory() as store_tmp:
            store = Path(store_tmp)
            pdf = Path(src_tmp) / "3dnt_can_ho.pdf"
            pdf.write_bytes(b"%PDF-1.4 mock content")
            skp = Path(src_tmp) / "noi_that.skp"
            skp.write_bytes(b"SKP mock bytes")
            note_txt = Path(src_tmp) / "ghi_chu.txt"
            note_txt.write_text("Phòng con gái đặt AC trên cửa sổ.", encoding="utf-8")
            ignored = Path(src_tmp) / "bad.exe"
            ignored.write_bytes(b"MZ")

            added = add_reference_files([pdf, skp, note_txt, ignored], note="Căn hộ mẫu", store_dir=store)
            self.assertEqual(len(added), 3)
            items = list_references(store_dir=store)
            kinds = {x["kind"] for x in items}
            self.assertEqual(kinds, {"PDF_3DNT", "SKETCHUP_3D", "NOTE"})

            ctx = build_reference_context(store_dir=store)
            self.assertIn("3dnt_can_ho.pdf", ctx)
            self.assertIn("noi_that.skp", ctx)
            self.assertIn("Căn hộ mẫu", ctx)
            self.assertIn("Phòng con gái đặt AC trên cửa sổ.", ctx)

            clear_references(store_dir=store)
            self.assertEqual(list_references(store_dir=store), [])
            self.assertEqual(build_reference_context(store_dir=store), "")

    def test_import_iso_from_dwg_extracts_layers_and_blocks(self) -> None:
        from app.cad_bridge.mock_adapter import MockCadAdapter
        from app.screen_context.reference_store import import_iso_from_dwg

        with tempfile.TemporaryDirectory() as src_tmp, tempfile.TemporaryDirectory() as iso_tmp:
            iso_dir = Path(iso_tmp)
            dwg = Path(src_tmp) / "MockDrawing.dwg"
            dwg.write_bytes(b"AC1032 mock dwg")

            cad = MockCadAdapter(drawing_name="MockDrawing.dwg")
            # When CAD is disconnected, .dwg is still archived with a helpful hint
            ok_off, msg_off = import_iso_from_dwg(dwg, cad=cad, iso_dir=iso_dir)
            self.assertTrue(ok_off)
            self.assertIn("AutoCAD chưa mở", msg_off)

            # When CAD is connected with the matching drawing, extract layers & blocks into _iso.md
            cad.connect()
            cad.ensure_layer("KT-ISO-TUONG", color_index=3, set_active=False)
            cad.insert_named_box_block("BLK_CUA_DI", (0.0, 0.0), 900.0, 2200.0, layer="KT-ISO-TUONG")
            ok_on, msg_on = import_iso_from_dwg(dwg, cad=cad, iso_dir=iso_dir)
            self.assertTrue(ok_on)
            self.assertIn("Layer", msg_on)
            md_path = iso_dir / "MockDrawing_iso.md"
            self.assertTrue(md_path.is_file())
            md_txt = md_path.read_text(encoding="utf-8")
            self.assertIn("KT-ISO-TUONG (màu 3)", md_txt)
            self.assertIn("BLK_CUA_DI", md_txt)


if __name__ == "__main__":
    unittest.main()
