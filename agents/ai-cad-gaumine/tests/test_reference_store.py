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

    def test_reference_image_paths_and_pdf_extract_fallback(self) -> None:
        from unittest.mock import patch

        from app.screen_context.reference_store import (
            extract_pdf_page_images,
            get_reference_image_paths,
        )

        with tempfile.TemporaryDirectory() as tmp:
            store = Path(tmp) / "refs_3dnt"
            store.mkdir()
            (store / "render_01.jpg").write_bytes(b"\xff\xd8\xff\xd9")
            (store / "model.skp").write_bytes(b"SKP")
            pdf = store / "3dnt_sample.pdf"
            pdf.write_bytes(b"%PDF-1.4")

            imgs = get_reference_image_paths(store)
            self.assertEqual([p.name for p in imgs], ["render_01.jpg"])

            bad_ok, bad_list, _ = extract_pdf_page_images(store / "model.skp", store)
            self.assertFalse(bad_ok)
            self.assertEqual(bad_list, [])

            with patch("shutil.which", return_value=None):
                ok_miss, list_miss, msg_miss = extract_pdf_page_images(pdf, store)
                self.assertFalse(ok_miss)
                self.assertEqual(list_miss, [])
                self.assertIn("pypdf", msg_miss)

    def test_remove_single_reference_and_export_3dnt_brief(self) -> None:
        from app.concept import parse_concept_reply
        from app.project import RoomMeasurement
        from app.screen_context.reference_store import export_3dnt_brief, remove_reference_file

        with tempfile.TemporaryDirectory() as src_tmp, tempfile.TemporaryDirectory() as store_tmp:
            store = Path(store_tmp) / "refs_3dnt"
            f1 = Path(src_tmp) / "phong_khach.jpg"
            f1.write_bytes(b"\xff\xd8\xff\xd9")
            f2 = Path(src_tmp) / "noi_that.skp"
            f2.write_bytes(b"SKP")
            add_reference_files([f1, f2], note="Tham chiếu phòng khách", store_dir=store)

            self.assertTrue(remove_reference_file("phong_khach.jpg", store_dir=store))
            self.assertFalse((store / "phong_khach.jpg").exists())
            self.assertEqual([x["name"] for x in list_references(store_dir=store)], ["noi_that.skp"])

            rooms = [RoomMeasurement(name="Phòng khách", length_mm=5000, width_mm=4000, height_mm=2800)]
            pkg = parse_concept_reply("Phương án gỗ ấm", project_name="Nhà phố Q7", version="V2")
            pkg.status = "APPROVED"
            pkg.swatch_files = ["/tmp/go_soi.jpg"]
            brief_p = export_3dnt_brief(
                project_name="Nhà phố Q7",
                rooms=rooms,
                store_dir=store,
                concept_pkg=pkg,
                client_note="Ưu tiên ánh sáng 3000K",
            )
            self.assertTrue(brief_p.is_file())
            txt = brief_p.read_text(encoding="utf-8")
            self.assertIn("Phòng khách", txt)
            self.assertIn("20.0 m²", txt)
            self.assertIn("V2", txt)
            self.assertIn("go_soi.jpg", txt)
            self.assertIn("noi_that.skp", txt)
            self.assertIn("Ưu tiên ánh sáng 3000K", txt)

    def test_build_3dnt_hvac_suggestion_prompt(self) -> None:
        from app.project import RoomMeasurement
        from app.screen_context.reference_store import build_3dnt_hvac_suggestion_prompt

        rooms = [RoomMeasurement(name="Phòng ngủ master", length_mm=4500, width_mm=4000, height_mm=2800)]
        prompt = build_3dnt_hvac_suggestion_prompt(
            project_name="Căn hộ A1",
            rooms=rooms,
            ref_context="[KHO THAM CHIẾU]: master_3d.pdf",
            extra_note="Ưu tiên cassette phòng khách",
        )
        self.assertIn("Căn hộ A1", prompt)
        self.assertIn("Phòng ngủ master: 18.0 m²", prompt)
        self.assertIn("master_3d.pdf", prompt)
        self.assertIn("DL", prompt)
        self.assertIn("CS", prompt)
        self.assertIn("OG", prompt)
        self.assertIn("DN", prompt)
        self.assertIn("Ưu tiên cassette phòng khách", prompt)


if __name__ == "__main__":
    unittest.main()
