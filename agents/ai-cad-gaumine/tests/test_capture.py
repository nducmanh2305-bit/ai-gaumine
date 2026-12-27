"""Unit tests for saving captured screenshots to Google Drive export dir."""

from __future__ import annotations

import base64
import tempfile
import unittest
from pathlib import Path

from app.screen_context import ScreenCaptureResult, save_capture_to_dir


class TestCaptureSave(unittest.TestCase):
    def test_save_capture_to_dir_writes_jpeg(self) -> None:
        raw = b"\xff\xd8\xff\xe0fakejpeg"
        cap = ScreenCaptureResult(
            ok=True,
            message="ok",
            width=1280,
            height=720,
            image_base64=base64.b64encode(raw).decode("ascii"),
        )
        with tempfile.TemporaryDirectory() as tmp:
            ok, msg, out_path = save_capture_to_dir(cap, tmp)
            self.assertTrue(ok)
            self.assertTrue(Path(out_path).exists())
            self.assertEqual(Path(out_path).read_bytes(), raw)
            self.assertIn("1280x720", msg)

    def test_save_capture_to_dir_rejects_failed_capture(self) -> None:
        cap = ScreenCaptureResult(ok=False, message="capture failed")
        with tempfile.TemporaryDirectory() as tmp:
            ok, msg, out_path = save_capture_to_dir(cap, tmp)
            self.assertFalse(ok)
            self.assertEqual(out_path, "")
            self.assertIn("capture failed", msg)


if __name__ == "__main__":
    unittest.main()
