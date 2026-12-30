"""Unit tests for visual HVAC floor-plan overlay preview generation."""

from __future__ import annotations

import base64
import io
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from app.screen_context.suggestion_card import (
    extract_latest_suggestion,
    extract_overlay_units,
    render_suggestion_preview,
    strip_overlay_json,
)


class TestSuggestionCard(unittest.TestCase):
    def test_extract_overlay_units_and_strip_json(self) -> None:
        raw = (
            "[AI Tư vấn Điều hòa]:\n"
            "- Phòng khách đặt AC04 18K.\n"
            "```json\n"
            '{"units":[{"code":"AC04","btu":18000,"dl":[0.5,0.4],"blow_dir":[1,0],"dn":[0.1,0.2],"drain":[0.3,0.7]}]}\n'
            "```"
        )
        units = extract_overlay_units(raw)
        self.assertEqual(len(units), 1)
        self.assertEqual(units[0]["code"], "AC04")
        cleaned = strip_overlay_json(raw)
        self.assertNotIn("```json", cleaned)
        self.assertIn("Phòng khách đặt AC04 18K.", cleaned)

    def test_extract_latest_suggestion_prefers_ai_hvac_block(self) -> None:
        log = (
            "AI CAD Gaumine đã sẵn sàng.\n\n"
            "[AI Tư vấn Điều hòa]:\n"
            "- Phòng khách: Dàn lạnh AC04 18000 BTU\n"
            "- Logia: Dàn nóng DN đặt góc trái"
        )
        out = extract_latest_suggestion(log)
        self.assertTrue(out.startswith("[AI Tư vấn Điều hòa]:"))
        self.assertIn("AC04 18000 BTU", out)

    def test_render_draws_markers_onto_floor_plan_screenshot(self) -> None:
        sample_log = (
            "[AI Tư vấn Điều hòa]:\n"
            "1) Dàn lạnh AC01 đặt trên cửa phòng ngủ\n"
            "2) Dàn nóng đặt ngoài ban công\n"
            "```json\n"
            '{"units":[{"code":"AC01","btu":12000,"dl":[0.5,0.5],"blow_dir":[1,0],"dn":[0.15,0.2],"drain":[0.8,0.8]}]}\n'
            "```"
        )
        buf = io.BytesIO()
        Image.new("RGB", (640, 360), (40, 50, 70)).save(buf, format="JPEG")
        b64 = base64.b64encode(buf.getvalue()).decode("ascii")

        with tempfile.TemporaryDirectory() as tmp:
            p_plain = Path(tmp) / "plain.png"
            p_marked = Path(tmp) / "marked.png"
            render_suggestion_preview(sample_log, p_plain, screenshot_b64=b64, overlay_units=[])
            render_suggestion_preview(sample_log, p_marked, screenshot_b64=b64)
            with Image.open(p_plain) as im_plain, Image.open(p_marked) as im_marked:
                self.assertEqual(im_plain.width, im_marked.width)
                self.assertLessEqual(im_marked.height, im_plain.height)
                # Ensure overlay actually painted markers on top of the floor plan
                crop_box = (0, 80, 1280, 480)
                self.assertNotEqual(
                    im_plain.crop(crop_box).tobytes(),
                    im_marked.crop(crop_box).tobytes(),
                )


if __name__ == "__main__":
    unittest.main()
