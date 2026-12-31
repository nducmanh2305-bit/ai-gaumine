"""Unit tests for the 4-stage project models, storage, and survey CAD floorplan drawer."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from app.cad_bridge.mock_adapter import MockCadAdapter
from app.project import (
    ProjectData,
    RoomMeasurement,
    draw_survey_floorplan,
    import_site_photos,
    list_projects,
    load_project,
    save_project,
    slugify_name,
)


class TestProjectSurvey(unittest.TestCase):
    def test_slugify_and_storage_roundtrip(self) -> None:
        self.assertEqual(slugify_name("Căn hộ Chị Trang - Q7"), "can_ho_chi_trang_q7")

        with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryDirectory() as photo_tmp:
            projects_dir = Path(tmp)
            photo = Path(photo_tmp) / "hien_trang_01.jpg"
            photo.write_bytes(b"\xff\xd8\xff\xd9")
            pdf_file = Path(photo_tmp) / "so_do.pdf"
            pdf_file.write_bytes(b"%PDF-1.4")

            proj = ProjectData(
                project_name="Căn hộ Chị Trang",
                client_name="Chị Trang",
                rooms=[
                    RoomMeasurement("Phòng khách", 5000.0, 4000.0, 3000.0, "Cửa kính logia"),
                    RoomMeasurement("PN Master", 4000.0, 3500.0, 3000.0, "Cửa WC phải"),
                ],
                concept_notes="Tối giản, ấm áp",
            )
            saved_path = save_project(proj, projects_dir)
            self.assertTrue(saved_path.is_file())

            added = import_site_photos(proj, [photo, pdf_file], projects_dir)
            self.assertEqual(added, ["hien_trang_01.jpg", "so_do.pdf"])

            loaded = load_project(saved_path)
            self.assertEqual(loaded.project_name, "Căn hộ Chị Trang")
            self.assertEqual(len(loaded.rooms), 2)
            self.assertEqual(loaded.rooms[0].area_m2, 20.0)
            self.assertEqual(loaded.site_photos, ["hien_trang_01.jpg", "so_do.pdf"])
            self.assertEqual(len(list_projects(projects_dir)), 1)

    def test_draw_survey_floorplan_requires_connection_and_rooms(self) -> None:
        cad = MockCadAdapter()
        rooms = [RoomMeasurement("Phòng ngủ", 4000.0, 3000.0, 2900.0)]
        self.assertFalse(draw_survey_floorplan(cad, rooms).ok)

        cad.connect()
        self.assertFalse(draw_survey_floorplan(cad, []).ok)

    def test_draw_survey_floorplan_creates_layers_rooms_tags_and_dims(self) -> None:
        cad = MockCadAdapter()
        cad.connect()
        rooms = [
            RoomMeasurement("Phòng khách", 5000.0, 4000.0, 3000.0, "Ban công trái"),
            RoomMeasurement("PN Master", 4000.0, 3500.0, 3000.0),
        ]
        res = draw_survey_floorplan(cad, rooms)
        self.assertTrue(res.ok)
        self.assertEqual(res.data["room_count"], 2)
        self.assertEqual(res.data["total_area_m2"], 34.0)

        state = cad.get_drawing_state()
        layer_names = {l.name for l in state.layers}
        self.assertTrue({"KT-HT-TUONG", "KT-HT-TEXT", "KT-HT-DIM"}.issubset(layer_names))

        texts = [e.payload.get("text", "") for e in cad._entities if e.kind == "Text"]
        self.assertTrue(any("PHÒNG KHÁCH (20.0 m2 | H=3.00m)" in t for t in texts))
        self.assertTrue(any("Ban công trái" in t for t in texts))

    def test_import_site_video_validation_and_fallback(self) -> None:
        from unittest.mock import patch

        from app.project import import_site_video

        with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryDirectory() as vid_tmp:
            proj = ProjectData(project_name="Test Video")
            bad = Path(vid_tmp) / "note.txt"
            bad.write_text("not video", encoding="utf-8")
            ok_bad, frames_bad, _ = import_site_video(proj, bad, Path(tmp))
            self.assertFalse(ok_bad)
            self.assertEqual(frames_bad, [])

            mp4 = Path(vid_tmp) / "khao_sat.mp4"
            mp4.write_bytes(b"mock mp4 bytes")
            with (
                patch("app.project.video_frames._extract_with_cv2", return_value=[]),
                patch("app.project.video_frames._extract_with_ffmpeg", return_value=[]),
            ):
                ok_miss, _, msg_miss = import_site_video(proj, mp4, Path(tmp))
                self.assertFalse(ok_miss)
                self.assertIn("ffmpeg", msg_miss)

            with patch(
                "app.project.video_frames._extract_with_cv2",
                return_value=["khao_sat_f01.jpg", "khao_sat_f02.jpg"],
            ):
                ok_good, frames_good, msg_good = import_site_video(proj, mp4, Path(tmp))
                self.assertTrue(ok_good)
                self.assertEqual(frames_good, ["khao_sat_f01.jpg", "khao_sat_f02.jpg"])
                self.assertIn("2 ảnh", msg_good)
                self.assertEqual(proj.site_photos, ["khao_sat_f01.jpg", "khao_sat_f02.jpg"])

    def test_adjacent_room_snapping_and_opening_symbols(self) -> None:
        from app.project import compute_room_positions, detect_openings

        rooms = [
            RoomMeasurement("Phòng khách", 5000.0, 4000.0, 3000.0, "cửa đi chính, cửa sổ", wall_mm=220.0),
            RoomMeasurement("PN Master", 4000.0, 3500.0, 3000.0, "hộp kỹ thuật", wall_mm=110.0, attach_dir="RIGHT"),
            RoomMeasurement("WC", 2000.0, 1800.0, 2800.0, "cửa đi", wall_mm=110.0, attach_dir="TOP"),
        ]
        placed = compute_room_positions(rooms, origin=(0.0, 0.0))
        self.assertEqual((placed[0][1], placed[0][2]), (0.0, 0.0))
        # Second room shares separating max wall thickness (220mm)
        self.assertEqual((placed[1][1], placed[1][2]), (5220.0, 0.0))
        # Third room stacks above second room sharing 110mm wall
        self.assertEqual((placed[2][1], placed[2][2]), (5220.0, 3610.0))

        self.assertEqual(detect_openings("cửa đi chính, cửa sổ, hộp kỹ thuật"), {"door", "window", "shaft"})

        cad = MockCadAdapter()
        cad.connect()
        res = draw_survey_floorplan(cad, rooms)
        self.assertTrue(res.ok)
        self.assertEqual(res.data["symbol_count"], 4)
        layer_names = {l.name for l in cad.get_drawing_state().layers}
        self.assertIn("KT-HT-CUA", layer_names)

    def test_parse_sketch_rooms_normalizes_meters_and_handles_invalid(self) -> None:
        from app.project import parse_sketch_rooms

        raw = (
            "Đọc được 2 phòng:\n"
            "```json\n"
            '{"rooms":[{"name":"Khách","length_mm":5.2,"width_mm":4.0,"wall_mm":220,"attach_dir":"RIGHT","note":"cửa chính"},'
            '{"name":"Ngủ","length_mm":4000,"width_mm":3500,"wall_mm":110,"attach_dir":"TOP","note":"cửa sổ"}]}\n'
            "```"
        )
        rooms = parse_sketch_rooms(raw)
        self.assertEqual(len(rooms), 2)
        self.assertEqual(rooms[0].length_mm, 5200.0)
        self.assertEqual(rooms[0].width_mm, 4000.0)
        self.assertEqual(rooms[0].wall_mm, 220.0)
        self.assertEqual(rooms[1].attach_dir, "TOP")
        self.assertEqual(parse_sketch_rooms("không có json"), [])

    def test_export_survey_report(self) -> None:
        from app.project import export_survey_report

        with tempfile.TemporaryDirectory() as tmp:
            proj = ProjectData(
                project_name="Căn hộ Mẫu",
                client_name="Anh Nam",
                rooms=[
                    RoomMeasurement("Phòng khách", 5000.0, 4000.0, 3000.0, "cửa đi chính"),
                    RoomMeasurement("Bếp", 3000.0, 2500.0, 2900.0, "hộp kỹ thuật"),
                ],
                site_photos=["anh_01.jpg", "anh_02.jpg"],
            )
            md_p, csv_p = export_survey_report(proj, Path(tmp))
            self.assertTrue(md_p.is_file())
            self.assertTrue(csv_p.is_file())
            md_txt = md_p.read_text(encoding="utf-8")
            self.assertIn("27.50 m²", md_txt)
            self.assertIn("anh_01.jpg", md_txt)
            csv_txt = csv_p.read_text(encoding="utf-8-sig")
            self.assertIn("TONG CONG", csv_txt)
            self.assertIn("27.5", csv_txt)

            # Xây mới (plot-only) export
            from app.project import PlotInfo

            proj_new = ProjectData(
                project_name="Hà Nội",
                client_name="Gau",
                project_mode="NEW",
                plot=PlotInfo(length_mm=20000.0, width_mm=5000.0, target_build_m2=90.0, floors=1, note="Mặt tiền 5m"),
                site_photos=["Thua_dat_100m2.pdf"],
            )
            md_n, csv_n = export_survey_report(proj_new, Path(tmp))
            md_n_txt = md_n.read_text(encoding="utf-8")
            self.assertIn("100.00 m²", md_n_txt)
            self.assertIn("90.00 m²", md_n_txt)
            self.assertIn("QCVN", md_n_txt)
            self.assertIn("Thua_dat_100m2.pdf", md_n_txt)
            csv_n_txt = csv_n.read_text(encoding="utf-8-sig")
            self.assertIn("Dien tich dat (m2)", csv_n_txt)
            self.assertIn("100.0", csv_n_txt)

    def test_door_and_window_edge_placement(self) -> None:
        from app.project import parse_sketch_rooms

        cad = MockCadAdapter()
        cad.connect()
        room = RoomMeasurement(
            "PN",
            4000.0,
            3000.0,
            3000.0,
            note="cửa đi, cửa sổ",
            wall_mm=100.0,
            door_edge="LEFT",
            window_edge="RIGHT",
        )
        res = draw_survey_floorplan(cad, [room], origin=(0.0, 0.0))
        self.assertTrue(res.ok)
        self.assertEqual(res.data["symbol_count"], 2)

        # Door hinge sits at x=0 (LEFT edge), window center sits around x=4050 (RIGHT wall)
        cua_lines = [e for e in cad._entities if e.kind == "Line" and e.layer == "KT-HT-CUA"]
        self.assertTrue(any(e.payload["start"][0] == 0.0 for e in cua_lines))
        self.assertTrue(any(e.payload["start"][0] > 4000.0 for e in cua_lines))

        parsed = parse_sketch_rooms(
            '```json\n{"rooms":[{"name":"Bếp","length_mm":3000,"width_mm":2500,"door_edge":"TOP","window_edge":"LEFT"}]}\n```'
        )
        self.assertEqual(parsed[0].door_edge, "TOP")
        self.assertEqual(parsed[0].window_edge, "LEFT")

        res_hdr = draw_survey_floorplan(
            cad,
            [room],
            origin=(0.0, 0.0),
            project_name="Căn hộ A1",
            client_name="Anh Minh",
        )
        self.assertTrue(res_hdr.ok)
        texts = [e.payload.get("text", "") for e in cad._entities if e.kind == "Text"]
        self.assertTrue(any("MAT BANG HIEN TRANG" in t and "CĂN HỘ A1" in t and "KH: Anh Minh" in t for t in texts))

    def test_column_beam_symbols_and_overall_dims(self) -> None:
        from app.project import detect_openings

        self.assertEqual(detect_openings("cột, dầm chính, hộp kỹ thuật"), {"column", "beam", "shaft"})

        cad = MockCadAdapter()
        cad.connect()
        single = [RoomMeasurement("Khách", 5000.0, 4000.0, 3000.0, note="cột, dầm", wall_mm=110.0)]
        res_single = draw_survey_floorplan(cad, single, origin=(0.0, 0.0))
        self.assertTrue(res_single.ok)
        self.assertEqual(res_single.data["symbol_count"], 2)
        self.assertFalse(res_single.data["overall_dims_added"])

        layer_names = {l.name for l in cad.get_drawing_state().layers}
        self.assertIn("KT-HT-KETCAU", layer_names)
        texts = [e.payload.get("text", "") for e in cad._entities if e.kind == "Text"]
        self.assertIn("COT", texts)
        self.assertIn("DAM", texts)

        cad2 = MockCadAdapter()
        cad2.connect()
        multi = [
            RoomMeasurement("Khách", 5000.0, 4000.0, 3000.0, note="cột", wall_mm=220.0),
            RoomMeasurement("Ngủ", 4000.0, 3500.0, 3000.0, note="dầm", wall_mm=110.0, attach_dir="RIGHT"),
        ]
        res_multi = draw_survey_floorplan(cad2, multi, origin=(0.0, 0.0))
        self.assertTrue(res_multi.ok)
        self.assertTrue(res_multi.data["overall_dims_added"])
        # min_x=-220, max_x=5220+4000+110=9330 -> overall_length=9550
        self.assertEqual(res_multi.data["overall_length_mm"], 9550.0)
        # min_y=-220, max_y=4220 -> overall_width=4440
        self.assertEqual(res_multi.data["overall_width_mm"], 4440.0)

    def test_custom_symbol_sizes_lt_anchor_and_schedule_table(self) -> None:
        from app.project import compute_room_positions, parse_sketch_rooms, parse_symbol_sizes

        # 1. Custom symbol size parsing
        sizes = parse_symbol_sizes("cột 220x400, dầm 200x350, hkt 400x600")
        self.assertEqual(sizes["column"], (220.0, 400.0))
        self.assertEqual(sizes["beam"], (200.0, 350.0))
        self.assertEqual(sizes["shaft"], (400.0, 600.0))

        # 2. L-shaped layout using anchor_room
        rooms = [
            RoomMeasurement("Khách", 5000.0, 4000.0, 3000.0, note="cột 220x400, dầm 200x350", wall_mm=110.0),
            RoomMeasurement("Ngủ 1", 4000.0, 3500.0, 3000.0, wall_mm=110.0, attach_dir="RIGHT"),
            RoomMeasurement("WC", 2000.0, 1800.0, 2800.0, note="hkt 400x600", wall_mm=110.0, attach_dir="TOP", anchor_room="Khách"),
        ]
        placed = compute_room_positions(rooms, origin=(0.0, 0.0))
        # WC attaches above Khách (x=0, y=4000+110=4110), NOT above Ngủ 1!
        self.assertEqual((placed[2][1], placed[2][2]), (0.0, 4110.0))

        # 3. Draw includes custom labels and schedule table
        cad = MockCadAdapter()
        cad.connect()
        res = draw_survey_floorplan(cad, rooms, origin=(0.0, 0.0), project_name="Nhà Phố L")
        self.assertTrue(res.ok)
        self.assertTrue(res.data["schedule_table_added"])
        texts = [e.payload.get("text", "") for e in cad._entities if e.kind == "Text"]
        self.assertIn("COT 220x400", texts)
        self.assertIn("DAM 200x350", texts)
        self.assertIn("BANG THONG KE PHONG", texts)
        self.assertTrue(any("TONG CONG (3 phong)" in t for t in texts))

        # 4. Sketch parser preserves anchor_room
        parsed = parse_sketch_rooms(
            '```json\n{"rooms":[{"name":"Khách","length_mm":5000,"width_mm":4000},'
            '{"name":"WC","length_mm":2000,"width_mm":1800,"attach_dir":"TOP","anchor_room":"Khách"}]}\n```'
        )
        self.assertEqual(parsed[1].anchor_room, "Khách")

    def test_plot_info_land_title_and_boundary_drawing(self) -> None:
        from app.project import PlotInfo, parse_land_title

        # 1. PlotInfo metrics for 100m2 plot with 60m2 house footprint
        plot = PlotInfo(length_mm=20000.0, width_mm=5000.0, target_build_m2=60.0, floors=1)
        self.assertTrue(plot.is_set)
        self.assertEqual(plot.area_m2, 100.0)
        self.assertEqual(plot.coverage_pct, 60.0)
        self.assertEqual(plot.yard_m2, 40.0)

        # 2. Storage roundtrip keeps plot info & project_mode
        with tempfile.TemporaryDirectory() as tmp:
            proj = ProjectData(project_name="Nhà dân 100m2", plot=plot, project_mode="NEW")
            saved = save_project(proj, Path(tmp))
            loaded = load_project(saved)
            self.assertEqual(loaded.plot.area_m2, 100.0)
            self.assertEqual(loaded.plot.target_build_m2, 60.0)
            self.assertEqual(loaded.project_mode, "NEW")

            proj_reno = ProjectData(project_name="Cải tạo A1", project_mode="RENOVATE")
            saved_reno = save_project(proj_reno, Path(tmp))
            self.assertEqual(load_project(saved_reno).project_mode, "RENOVATE")

            # Legacy dict without project_mode defaults to RENOVATE when no plot is set
            legacy = ProjectData.from_dict({"project_name": "Cũ", "rooms": []})
            self.assertEqual(legacy.project_mode, "RENOVATE")

        # 3. Parse Sổ đỏ Vision JSON (meters normalized to mm)
        raw = (
            '```json\n{"plot":{"length_mm":20.0,"width_mm":5.0,'
            '"frontage_edge":"BOTTOM","note":"Đất ở chữ nhật 100m2"}}\n```'
        )
        parsed_plot = parse_land_title(raw)
        self.assertIsNotNone(parsed_plot)
        assert parsed_plot is not None
        self.assertEqual(parsed_plot.length_mm, 20000.0)
        self.assertEqual(parsed_plot.width_mm, 5000.0)
        self.assertEqual(parsed_plot.area_m2, 100.0)

        # 4. Plot-only draw succeeds even with 0 rooms
        cad = MockCadAdapter()
        cad.connect()
        res_plot = draw_survey_floorplan(cad, [], plot=plot, project_name="Nhà dân")
        self.assertTrue(res_plot.ok)
        self.assertTrue(res_plot.data["plot_drawn"])
        self.assertEqual(res_plot.data["plot_area_m2"], 100.0)
        self.assertIn("KT-HT-RANHDAT", {l.name for l in cad.get_drawing_state().layers})

        # 5. Plot + rooms draw renders both boundary and schedule table
        cad2 = MockCadAdapter()
        cad2.connect()
        rooms = [
            RoomMeasurement("Khách", 4800.0, 4500.0, 3200.0),
            RoomMeasurement("Bếp", 4800.0, 3000.0, 3200.0, attach_dir="RIGHT"),
        ]
        res_both = draw_survey_floorplan(cad2, rooms, plot=plot, project_name="Nhà dân")
        self.assertTrue(res_both.ok)
        self.assertTrue(res_both.data["plot_drawn"])
        self.assertTrue(res_both.data["schedule_table_added"])
        texts = [e.payload.get("text", "") for e in cad2._entities if e.kind == "Text"]
        self.assertTrue(any("RANH DAT: 20.00m x 5.00m = 100.0 m2" in t for t in texts))

    def test_load_document_for_vision_pdf_fallbacks(self) -> None:
        from unittest.mock import patch

        from app.project import load_document_for_vision

        with tempfile.TemporaryDirectory() as tmp:
            pdf = Path(tmp) / "Thua_dat_100m2.pdf"
            pdf.write_bytes(b"%PDF-1.4 mock")

            with (
                patch("app.project.sketch_parser._pdf_first_page_to_b64", return_value="b64img"),
                patch("app.project.sketch_parser._pdf_extract_text", return_value="100m2"),
            ):
                b64, txt = load_document_for_vision(pdf)
                self.assertEqual(b64, "b64img")
                self.assertEqual(txt, "100m2")

            with (
                patch("app.project.sketch_parser._pdf_first_page_to_b64", return_value=None),
                patch("app.project.sketch_parser._pdf_extract_text", return_value="Thua dat 5m x 20m"),
            ):
                b64, txt = load_document_for_vision(pdf)
                self.assertIsNone(b64)
                self.assertIn("5m x 20m", txt)

            with (
                patch("app.project.sketch_parser._pdf_first_page_to_b64", return_value=None),
                patch("app.project.sketch_parser._pdf_extract_text", return_value=""),
            ):
                with self.assertRaises(ValueError) as ctx:
                    load_document_for_vision(pdf)
                self.assertIn("pymupdf", str(ctx.exception))

    def test_render_and_save_markup_png(self) -> None:
        from app.project import MarkupStroke, PlotInfo, save_markup_to_project

        with tempfile.TemporaryDirectory() as tmp:
            proj = ProjectData(
                project_name="Nhà dân vẽ tay",
                project_mode="NEW",
                plot=PlotInfo(length_mm=20000.0, width_mm=5000.0, target_build_m2=60.0),
                rooms=[
                    RoomMeasurement("Khách", 4800.0, 4500.0, 3200.0),
                    RoomMeasurement("Bếp", 4800.0, 3000.0, 3200.0, attach_dir="RIGHT"),
                ],
            )
            strokes = [
                MarkupStroke(kind="pen", color="#ef4444", width=3, points=[(0.2, 0.3), (0.3, 0.35), (0.4, 0.32)]),
                MarkupStroke(kind="line", color="#38bdf8", width=2, points=[(0.1, 0.5), (0.6, 0.5)]),
                MarkupStroke(kind="arrow", color="#facc15", width=3, points=[(0.5, 0.7), (0.65, 0.55)]),
                MarkupStroke(kind="text", color="#f8fafc", width=3, points=[(0.66, 0.5)], text="HKT"),
            ]
            out = save_markup_to_project(proj, strokes, Path(tmp))
            self.assertTrue(out.is_file())
            self.assertTrue(out.name.startswith("ve_tay_"))
            self.assertGreater(out.stat().st_size, 500)
            self.assertIn(out.name, proj.site_photos)

    def test_explicit_room_coordinates_and_sketch_xy(self) -> None:
        from app.project import compute_room_positions, parse_sketch_rooms

        # 1. Explicit (x_mm, y_mm) roundtrip via dict
        r = RoomMeasurement("Khách", 5000.0, 4000.0, 3000.0, x_mm=100.0, y_mm=200.0)
        loaded = RoomMeasurement.from_dict(r.to_dict())
        self.assertEqual((loaded.x_mm, loaded.y_mm), (100.0, 200.0))

        # 2. compute_room_positions honors explicit coords directly
        rooms = [
            RoomMeasurement("Khách", 5000.0, 4000.0, x_mm=0.0, y_mm=0.0),
            RoomMeasurement("Ngủ", 4000.0, 3500.0, x_mm=0.0, y_mm=4110.0),
            RoomMeasurement("WC", 2000.0, 1800.0, x_mm=5110.0, y_mm=4110.0),
        ]
        placed = compute_room_positions(rooms, origin=(1000.0, 2000.0))
        self.assertEqual((placed[0][1], placed[0][2]), (1000.0, 2000.0))
        self.assertEqual((placed[1][1], placed[1][2]), (1000.0, 6110.0))
        self.assertEqual((placed[2][1], placed[2][2]), (6110.0, 6110.0))

        # 3. parse_sketch_rooms reads x_mm/y_mm in both mm and meter shorthand
        parsed_mm = parse_sketch_rooms(
            '```json\n{"rooms":[{"name":"Khách","x_mm":0,"y_mm":0,"length_mm":5000,"width_mm":4000},'
            '{"name":"Bếp","x_mm":5110,"y_mm":0,"length_mm":4000,"width_mm":3500}]}\n```'
        )
        self.assertEqual((parsed_mm[1].x_mm, parsed_mm[1].y_mm), (5110.0, 0.0))

        parsed_m = parse_sketch_rooms(
            '```json\n{"rooms":[{"name":"Khách","x_mm":0,"y_mm":0,"length_mm":5.0,"width_mm":4.0},'
            '{"name":"Ngủ","x_mm":0,"y_mm":4.11,"length_mm":4.0,"width_mm":3.5}]}\n```'
        )
        self.assertEqual((parsed_m[1].x_mm, parsed_m[1].y_mm), (0.0, 4110.0))

    def test_qcvn_coverage_and_total_floor_area(self) -> None:
        from app.project import PlotInfo, qcvn_max_coverage_pct

        self.assertEqual(qcvn_max_coverage_pct(80.0), 100.0)
        self.assertEqual(qcvn_max_coverage_pct(90.0), 100.0)
        self.assertEqual(qcvn_max_coverage_pct(100.0), 90.0)
        self.assertEqual(qcvn_max_coverage_pct(150.0), 80.0)  # linear interp between 100 (90%) and 200 (70%)
        self.assertEqual(qcvn_max_coverage_pct(200.0), 70.0)
        self.assertEqual(qcvn_max_coverage_pct(300.0), 60.0)
        self.assertEqual(qcvn_max_coverage_pct(500.0), 50.0)
        self.assertEqual(qcvn_max_coverage_pct(1200.0), 40.0)

        p_ok = PlotInfo(length_mm=20000.0, width_mm=5000.0, target_build_m2=60.0, floors=2)
        self.assertEqual(p_ok.max_coverage_pct, 90.0)
        self.assertEqual(p_ok.max_build_m2, 90.0)
        self.assertTrue(p_ok.is_coverage_valid)
        self.assertEqual(p_ok.total_floor_m2, 120.0)

        p_over = PlotInfo(length_mm=20000.0, width_mm=5000.0, target_build_m2=95.0, floors=1)
        self.assertFalse(p_over.is_coverage_valid)

    def test_overlap_detection_and_concept_handoff(self) -> None:
        from app.project import PlotInfo, build_concept_handoff_summary, detect_room_overlaps

        # Touching rooms sharing a wall do NOT overlap
        touching = [
            RoomMeasurement("Khách", 5000.0, 4000.0, x_mm=0.0, y_mm=0.0),
            RoomMeasurement("Ngủ", 4000.0, 3500.0, x_mm=5110.0, y_mm=0.0),
        ]
        self.assertEqual(detect_room_overlaps(touching), [])

        # Overlapping rooms are flagged
        overlapping = [
            RoomMeasurement("Khách", 5000.0, 4000.0, x_mm=0.0, y_mm=0.0),
            RoomMeasurement("Ngủ", 4000.0, 3500.0, x_mm=3000.0, y_mm=1000.0),
        ]
        self.assertEqual(detect_room_overlaps(overlapping), [("Khách", "Ngủ")])

        # Handoff summary for Xây mới
        proj_new = ProjectData(
            project_name="Hà Nội",
            client_name="Gau",
            project_mode="NEW",
            plot=PlotInfo(length_mm=20000.0, width_mm=5000.0, target_build_m2=60.0, floors=2),
            site_photos=["Thua_dat_100m2.pdf"],
        )
        s_new = build_concept_handoff_summary(proj_new)
        self.assertIn("Xây mới", s_new)
        self.assertIn("100.0 m²", s_new)
        self.assertIn("60.0 m²", s_new)
        self.assertIn("120.0 m²", s_new)
        self.assertIn("1 file", s_new)

        # Handoff summary for Cải tạo
        proj_reno = ProjectData(
            project_name="Căn hộ A1",
            project_mode="RENOVATE",
            rooms=touching,
        )
        s_reno = build_concept_handoff_summary(proj_reno)
        self.assertIn("Cải tạo", s_reno)
        self.assertIn("Khách", s_reno)
        self.assertIn("34.0 m²", s_reno)

    def test_program_layout_prompt_parse_and_draw(self) -> None:
        from app.project import (
            PlotInfo,
            build_program_layout_prompt,
            detect_out_of_bounds_rooms,
            detect_room_overlaps,
            parse_sketch_rooms,
        )

        plot = PlotInfo(length_mm=20000.0, width_mm=5000.0, target_build_m2=60.0, floors=1, frontage_edge="LEFT")
        prompt = build_program_layout_prompt(plot, "1 phòng khách, 1 phòng ngủ, 1 khu bếp, 1 WC")
        self.assertIn("20000 mm", prompt)
        self.assertIn("5000 mm", prompt)
        self.assertIn("60.0 m²", prompt)
        self.assertIn("1 phòng khách, 1 phòng ngủ, 1 khu bếp, 1 WC", prompt)

        fake_reply = """```json
        {
          "rooms": [
            {"name": "Phòng khách", "x_mm": 220, "y_mm": 220, "length_mm": 4500, "width_mm": 4560, "height_mm": 3200, "wall_mm": 220, "door_edge": "LEFT", "window_edge": "LEFT", "note": "cửa đi chính"},
            {"name": "Bếp", "x_mm": 4940, "y_mm": 220, "length_mm": 3500, "width_mm": 4560, "height_mm": 3200, "wall_mm": 110, "door_edge": "LEFT", "window_edge": "TOP", "note": "cửa sổ"},
            {"name": "Phòng ngủ", "x_mm": 8550, "y_mm": 220, "length_mm": 3600, "width_mm": 3200, "height_mm": 3200, "wall_mm": 110, "door_edge": "LEFT", "window_edge": "RIGHT", "note": "cửa đi, cửa sổ"},
            {"name": "WC", "x_mm": 8550, "y_mm": 3530, "length_mm": 2000, "width_mm": 1250, "height_mm": 2800, "wall_mm": 110, "door_edge": "LEFT", "window_edge": "TOP", "note": "cửa đi, hkt 400x400"}
          ]
        }
        ```"""
        rooms = parse_sketch_rooms(fake_reply)
        self.assertEqual(len(rooms), 4)
        self.assertEqual(detect_room_overlaps(rooms), [])
        self.assertEqual(detect_out_of_bounds_rooms(rooms, plot), [])
        for r in rooms:
            self.assertGreaterEqual(r.x_mm, 0.0)
            self.assertGreaterEqual(r.y_mm, 0.0)
            self.assertLessEqual(r.x_mm + r.length_mm, plot.length_mm)
            self.assertLessEqual(r.y_mm + r.width_mm, plot.width_mm)

        # Out-of-bounds room check
        oob_room = RoomMeasurement("Sân sau", 3000.0, 4000.0, x_mm=18500.0, y_mm=200.0)
        self.assertEqual(detect_out_of_bounds_rooms([*rooms, oob_room], plot), ["Sân sau"])

        cad = MockCadAdapter()
        cad.connect()
        res = draw_survey_floorplan(cad, rooms, project_name="Nhà dân 100m2", client_name="Gau", plot=plot)
        self.assertTrue(res.ok)
        self.assertTrue(res.data["plot_drawn"])
        self.assertEqual(res.data["room_count"], 4)
        self.assertTrue(res.data["schedule_table_added"])

    def test_plot_setback_and_frontage_cad_and_prompt(self) -> None:
        from app.project import PlotInfo, build_program_layout_prompt, draw_plot_boundary

        plot = PlotInfo(
            length_mm=20000.0,
            width_mm=5000.0,
            target_build_m2=60.0,
            floors=2,
            front_setback_mm=3000.0,
            rear_setback_mm=2000.0,
            frontage_edge="LEFT",
        )
        prompt = build_program_layout_prompt(plot, "1 khách, 1 bếp, 1 ngủ, 1 WC")
        self.assertIn("3000 mm", prompt)
        self.assertIn("2000 mm", prompt)
        self.assertIn("LEFT", prompt)

        cad = MockCadAdapter()
        cad.connect()
        bbox = draw_plot_boundary(cad, plot, origin=(0.0, 0.0))
        self.assertEqual(bbox, (0.0, 0.0, 20000.0, 5000.0))
        texts = [e.payload.get("text", "") for e in cad._entities if e.kind == "Text"]
        self.assertTrue(any("MAT TIEN (TRAI)" in t for t in texts))
        self.assertTrue(any("CHI GIOI LUI (Truoc 3m, Sau 2m)" in t for t in texts))
        # Outer plot rect + setback inner rect on KT-HT-RANHDAT
        plot_rects = [e for e in cad._entities if e.layer == "KT-HT-RANHDAT" and e.kind != "Text"]
        self.assertGreaterEqual(len(plot_rects), 2)
    def test_elevation_symbols_and_mep_drains(self) -> None:
        from app.cad_bridge import MockCadAdapter
        from app.project.survey_drawer import detect_openings, draw_survey_floorplan, parse_beam_elevation_m

        self.assertEqual(parse_beam_elevation_m("Dầm ngang, cos.d +2.875", 3080.0), 2.875)
        self.assertEqual(parse_beam_elevation_m("Dầm giữa phòng", 3000.0), 2.75)

        openings = detect_openings("Logia có thoát mưa, thoát máy giặt, bồn rửa, thoát sàn, cos.d 2.85")
        self.assertTrue({"beam", "drain_rain", "drain_washer", "drain_sink", "floor_drain"}.issubset(openings))

        cad = MockCadAdapter()
        cad.connect()
        rooms = [
            RoomMeasurement(
                name="Logia",
                length_mm=3300.0,
                width_mm=1200.0,
                height_mm=3105.0,
                note="dầm, cos.d +2.875, thoát mưa, thoát máy giặt",
            )
        ]
        res = draw_survey_floorplan(cad, rooms, origin=(0.0, 0.0))
        self.assertTrue(res.ok)
        texts = [e.payload.get("text", "") for e in cad._entities if e.kind == "Text"]
        self.assertIn("cos.t +3.105", texts)
        self.assertIn("cos.d +2.875", texts)
        self.assertIn("THOAT MUA", texts)
        self.assertIn("THOAT MAY GIAT", texts)
        mep_entities = [e for e in cad._entities if e.layer == "KT-HT-MEP"]
        self.assertGreaterEqual(len(mep_entities), 4)

    def test_opening_tags_and_title_block(self) -> None:
        from app.cad_bridge import MockCadAdapter
        from app.project.survey_drawer import draw_survey_floorplan, parse_opening_tag

        self.assertEqual(parse_opening_tag("cửa đi D1 1140x2310", "door"), ("D1", "1140x2310", 1140.0))
        self.assertEqual(parse_opening_tag("vách kính VK01 3345x2155 +0.770", "window"), ("VK01", "3345x2155 +0.770", 3345.0))
        self.assertEqual(parse_opening_tag("cửa đi", "door", fallback_idx=2), ("D2", "", None))

        cad = MockCadAdapter()
        cad.connect()
        rooms = [
            RoomMeasurement(
                name="Phòng khách",
                length_mm=4450.0,
                width_mm=3730.0,
                height_mm=3080.0,
                note="cửa đi D1 1140x2310, cửa sổ S2 1070x1470 +0.950",
            )
        ]
        res = draw_survey_floorplan(
            cad,
            rooms,
            origin=(0.0, 0.0),
            project_name="P408 Chung cu X2B",
            client_name="Chi Trang",
        )
        self.assertTrue(res.ok)
        self.assertTrue(res.data["title_block_added"])
        texts = [e.payload.get("text", "") for e in cad._entities if e.kind == "Text"]
        self.assertIn("D1", texts)
        self.assertIn("1140x2310", texts)
        self.assertIn("S2", texts)
        self.assertIn("1070x1470 +0.950", texts)
        self.assertTrue(any("CHU DAU TU: CHI TRANG" in t for t in texts))
        self.assertTrue(any("SO BAN VE: CT-01" in t for t in texts))
        self.assertTrue(any(t.startswith("GHI CHU:") for t in texts))

    def test_qa_audit_setback_alignment_export_and_handoff(self) -> None:
        from app.project import (
            PlotInfo,
            build_concept_handoff_summary,
            compute_buildable_rect,
            detect_out_of_bounds_rooms,
            export_survey_report,
        )

        plot = PlotInfo(
            length_mm=20000.0,
            width_mm=5000.0,
            target_build_m2=60.0,
            floors=2,
            front_setback_mm=3000.0,
            rear_setback_mm=2000.0,
            frontage_edge="LEFT",
        )
        self.assertEqual(compute_buildable_rect(plot), (3000.0, 0.0, 18000.0, 5000.0))

        # Room inside plot (x=500) but violates front_setback_mm=3000
        violating = RoomMeasurement("Phòng khách", 4500.0, 4500.0, x_mm=500.0, y_mm=250.0)
        ok_room = RoomMeasurement("Bếp", 3500.0, 4500.0, x_mm=3200.0, y_mm=250.0)
        self.assertEqual(detect_out_of_bounds_rooms([violating, ok_room], plot), ["Phòng khách"])
        self.assertEqual(detect_out_of_bounds_rooms([violating, ok_room], plot, respect_setbacks=False), [])

        # Explicit room coords must keep plot origin at (0, 0) (no double-shift)
        cad = MockCadAdapter()
        cad.connect()
        res = draw_survey_floorplan(cad, [ok_room], origin=(0.0, 0.0), project_name="QA Plot", plot=plot)
        self.assertTrue(res.ok)
        self.assertTrue(res.data["plot_drawn"])
        plot_polys = [e for e in cad._entities if e.layer == "KT-HT-RANHDAT" and e.kind == "Polyline"]
        outer_pts = plot_polys[0].payload.get("points", [])
        self.assertEqual(outer_pts[0], (0.0, 0.0))

        # Xây mới export includes frontage, setbacks, and suggested rooms
        proj = ProjectData(
            project_name="QA Build",
            client_name="Gau",
            project_mode="NEW",
            plot=plot,
            rooms=[ok_room],
        )
        with tempfile.TemporaryDirectory() as tmp:
            md_p, csv_p = export_survey_report(proj, Path(tmp))
            md_txt = md_p.read_text(encoding="utf-8")
            csv_txt = csv_p.read_text(encoding="utf-8-sig")
            self.assertIn("Mặt tiền", md_txt)
            self.assertIn("Lùi trước 3m", md_txt)
            self.assertIn("Bếp", md_txt)
            self.assertIn("Bếp", csv_txt)
            self.assertIn("Mat tien / Lui", csv_txt)

        # Concept handoff summary for Xây mới includes frontage, setbacks, and suggested rooms
        summary = build_concept_handoff_summary(proj)
        self.assertIn("Mặt tiền: LEFT", summary)
        self.assertIn("Lùi trước: 3m", summary)
        self.assertIn("Bếp", summary)


if __name__ == "__main__":
    unittest.main()
