"""Unit tests for visual suggestion preview card generation."""

from __future__ import annotations

import base64
import io
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from app.screen_context.suggestion_card import (
    extract_latest_suggestion,
    render_suggestion_preview,
)


class TestSuggestionCard(unittest.TestCase):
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

    def test_render_suggestion_preview_creates_png_with_and_without_screenshot(self) -> None:
        sample_log = (
            "[AI Tư vấn Điều hòa]:\n"
            "1) Dàn lạnh AC01 đặt trên cửa phòng ngủ\n"
            "2) Dàn nóng đặt ngoài ban công\n"
            "3) Ống đồng đi sát trần, thoát nước về WC"
        )
        buf = io.BytesIO()
        Image.new("RGB", (640, 360), (40, 50, 70)).save(buf, format="JPEG")
        b64 = base64.b64encode(buf.getvalue()).decode("ascii")

        with tempfile.TemporaryDirectory() as tmp:
            p_text_only = Path(tmp) / "text_only.png"
            render_suggestion_preview(sample_log, p_text_only)
            self.assertTrue(p_text_only.is_file())
            self.assertGreater(p_text_only.stat().st_size, 1000)

            p_with_img = Path(tmp) / "with_img.png"
            render_suggestion_preview(sample_log, p_with_img, screenshot_b64=b64)
            self.assertTrue(p_with_img.is_file())
            img_no = Image.open(p_text_only)
            img_yes = Image.open(p_with_img)
            self.assertGreater(img_yes.height, img_no.height)


if __name__ == "__main__":
    unittest.main()
