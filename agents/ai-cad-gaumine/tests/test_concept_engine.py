"""Unit tests for the 2-option Lead Architect Concept engine (PA1 Base vs PA2)."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from PIL import Image

from app.concept import (
    build_concept_prompt,
    list_concept_packages,
    next_version_label,
    parse_concept_reply,
    render_concept_board,
    save_concept_package,
)


class TestConceptEngine(unittest.TestCase):
    def test_next_version_label(self) -> None:
        self.assertEqual(next_version_label([]), "V1")
        self.assertEqual(next_version_label(["V1", "V2"]), "V3")

    def test_build_prompt_includes_iso_and_feedback(self) -> None:
        p = build_concept_prompt(
            project_name="Showroom ABC",
            project_type="Showroom / F&B",
            brief="Tối giản, sang trọng",
            rooms_summary="- Khu trưng bày: 8000x6000",
            iso_context="Lối đi tối thiểu 1200mm",
            client_feedback="Khách muốn thêm quầy bar",
        )
        self.assertIn("PA1", p)
        self.assertIn("PA2", p)
        self.assertIn("ISO CÔNG TY", p)
        self.assertIn("Khách muốn thêm quầy bar", p)

    def test_parse_save_list_and_render_board(self) -> None:
        raw = (
            "Đề xuất 2 phương án:\n"
            "```json\n"
            '{"options":['
            '{"code":"PA1","role":"Chính (Chủ trì đề xuất)","title":"Tối ưu trục giao thông",'
            '"functional_layout":"Sảnh mở liên thông phòng khách và bếp.",'
            '"moodboard_materials":"Gỗ sồi ấm, đá travertine, ánh sáng 3000K.",'
            '"pros":["Thoáng","Dễ thi công"],"cons":["Chi phí đá cao"]},'
            '{"code":"PA2","role":"Phụ (Đối chiếu)","title":"Tách khu riêng tư",'
            '"functional_layout":"Vách kính chia khách và bếp.",'
            '"moodboard_materials":"Óc chó, kính sóng, đèn spotlight.",'
            '"pros":["Chặn mùi bếp"],"cons":["Bí hơn PA1","Tốn thêm vách kính"]}'
            '],"selected_base":"PA1","persuasion_script":"PA1 rộng thoáng và bền vững hơn."}\n'
            "```"
        )
        pkg = parse_concept_reply(raw, project_name="Nhà phố Q2", project_type="Nhà phố", version="V1")
        self.assertEqual(len(pkg.options), 2)
        self.assertEqual(pkg.selected_base, "PA1")

        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp)
            json_p, md_p = save_concept_package(pkg, out_dir)
            self.assertTrue(json_p.is_file())
            self.assertTrue(md_p.is_file())
            self.assertIn("⭐ BASE", md_p.read_text(encoding="utf-8"))
            self.assertEqual(len(list_concept_packages(out_dir)), 1)

            png_p = out_dir / "board.png"
            render_concept_board(pkg, png_p)
            self.assertTrue(png_p.is_file())
            with Image.open(png_p) as im:
                self.assertEqual(im.size, (1280, 760))

    def test_parse_fallback_when_no_json(self) -> None:
        pkg = parse_concept_reply("Nội dung thuần văn bản", project_name="Test")
        self.assertEqual(len(pkg.options), 2)
        self.assertEqual(pkg.selected_base, "PA1")

    def test_swatches_and_pdf_export(self) -> None:
        from app.concept import export_concept_pdf

        pkg = parse_concept_reply("Nội dung thuần văn bản", project_name="Villa Q9")
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            swatch = t / "go_soi.jpg"
            Image.new("RGB", (300, 200), (160, 120, 80)).save(swatch, format="JPEG")

            png_sw = t / "board_sw.png"
            render_concept_board(pkg, png_sw, swatch_paths=[swatch])
            with Image.open(png_sw) as im:
                self.assertGreater(im.height, 760)

            pdf_p = t / "concept_v1.pdf"
            export_concept_pdf(pkg, pdf_p, swatch_paths=[swatch])
            self.assertTrue(pdf_p.is_file())
            self.assertTrue(pdf_p.read_bytes().startswith(b"%PDF"))


if __name__ == "__main__":
    unittest.main()
