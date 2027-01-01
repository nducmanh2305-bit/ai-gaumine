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

    def test_swatch_persistence_diff_and_delete(self) -> None:
        from app.concept import (
            copy_concept_swatches,
            delete_concept_package,
            diff_concept_packages,
            export_concept_pdf,
        )

        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            src_sw = t / "da_travertine.jpg"
            Image.new("RGB", (200, 150), (210, 200, 180)).save(src_sw, format="JPEG")
            concepts_dir = t / "CONCEPTS"

            saved_sw = copy_concept_swatches([src_sw], concepts_dir)
            self.assertEqual(len(saved_sw), 1)
            self.assertTrue(Path(saved_sw[0]).is_file())
            self.assertIn("swatches", saved_sw[0])

            pkg_v1 = parse_concept_reply("Bản đầu tiên", project_name="Spa Quận 1", version="V1")
            pkg_v1.swatch_files = saved_sw
            json_p, md_p = save_concept_package(pkg_v1, concepts_dir)
            png_p = concepts_dir / f"{json_p.stem}.png"
            pdf_p = concepts_dir / f"{json_p.stem}.pdf"
            render_concept_board(pkg_v1, png_p, swatch_paths=pkg_v1.swatch_files)
            export_concept_pdf(pkg_v1, pdf_p, swatch_paths=pkg_v1.swatch_files)

            loaded = list_concept_packages(concepts_dir)
            self.assertEqual(len(loaded), 1)
            self.assertEqual(loaded[0].swatch_files, saved_sw)

            pkg_v2 = parse_concept_reply("Bản cập nhật", project_name="Spa Quận 1", version="V2")
            pkg_v2.selected_base = "PA2"
            pkg_v2.client_feedback = "Đổi sang ánh sáng ấm hơn"
            pkg_v2.options[0].title = "Tối ưu góc đón khách"
            pkg_v2.options[0].moodboard_materials = "Đá travertine, gỗ tần bì"
            diff_txt = diff_concept_packages(loaded[0], pkg_v2)
            self.assertIn("PA1 → PA2", diff_txt)
            self.assertIn("Đổi sang ánh sáng ấm hơn", diff_txt)
            self.assertIn("swatch", diff_txt)
            self.assertIn("đổi tên", diff_txt)

            same_txt = diff_concept_packages(pkg_v1, pkg_v1)
            self.assertIn("Không có thay đổi", same_txt)

            removed = delete_concept_package(pkg_v1, concepts_dir)
            self.assertEqual(removed, 4)
            self.assertFalse(json_p.exists())
            self.assertFalse(md_p.exists())
            self.assertFalse(png_p.exists())
            self.assertFalse(pdf_p.exists())

    def test_parse_bare_and_truncated_json(self) -> None:
        # 1. Bare unfenced JSON object parses cleanly
        bare = (
            '{"options":['
            '{"code":"PA1","title":"Hiện đại","functional_layout":"Khách liền bếp","moodboard_materials":"Gỗ sồi"},'
            '{"code":"PA2","title":"Tối giản","functional_layout":"Ngăn vách kính","moodboard_materials":"Đá sáng"}'
            '],"selected_base":"PA1","persuasion_script":"Chọn PA1"}'
        )
        pkg = parse_concept_reply(bare, project_name="Nhà dân")
        self.assertEqual(pkg.options[0].title, "Hiện đại")
        self.assertEqual(pkg.options[0].functional_layout, "Khách liền bếp")
        self.assertEqual(pkg.options[1].title, "Tối giản")

        # 2. Truncated JSON never leaks raw '{"options":' into functional_layout
        trunc = (
            '{"options": [{"code": "PA1", "role": "Chính", '
            '"title": "Hiện đại Tối giản & Không gian mở", '
            '"functional_layout": "Bố trí không gian liên'
        )
        pkg_t = parse_concept_reply(trunc, project_name="Nhà dân")
        self.assertNotIn('{"options"', pkg_t.options[0].functional_layout)
        self.assertEqual(pkg_t.options[0].title, "Hiện đại Tối giản & Không gian mở")
        self.assertEqual(pkg_t.options[0].functional_layout, "Bố trí không gian liên")

    def test_copy_concept_swatches_isolated_by_project(self) -> None:
        from app.concept import copy_concept_swatches

        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            src_a = t / "a" / "go.jpg"
            src_b = t / "b" / "go.jpg"
            src_a.parent.mkdir(parents=True)
            src_b.parent.mkdir(parents=True)
            Image.new("RGB", (60, 60), (200, 100, 50)).save(src_a, format="JPEG")
            Image.new("RGB", (60, 60), (30, 80, 190)).save(src_b, format="JPEG")

            concepts_dir = t / "CONCEPTS"
            saved_a = copy_concept_swatches([src_a], concepts_dir, project_name="Biệt thự Q2")
            saved_b = copy_concept_swatches([src_b], concepts_dir, project_name="Showroom Q7")

            self.assertEqual(len(saved_a), 1)
            self.assertEqual(len(saved_b), 1)
            path_a, path_b = Path(saved_a[0]), Path(saved_b[0])
            self.assertNotEqual(path_a.resolve(), path_b.resolve())
            self.assertEqual(path_a.name, "go.jpg")
            self.assertEqual(path_b.name, "go.jpg")
            self.assertNotEqual(path_a.read_bytes(), path_b.read_bytes())


if __name__ == "__main__":
    unittest.main()
