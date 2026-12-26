"""Cross-platform screen capture utility for context awareness."""

from __future__ import annotations

import base64
import io
from dataclasses import dataclass
from datetime import datetime, timezone


@dataclass
class ScreenCaptureResult:
    ok: bool
    message: str
    width: int = 0
    height: int = 0
    image_base64: str = ""
    captured_at: str = ""


def capture_primary_screen(max_width: int = 960) -> ScreenCaptureResult:
    """Capture the primary monitor and return a resized base64-encoded JPEG."""
    try:
        import mss  # type: ignore[import-untyped]
        from PIL import Image  # type: ignore[import-untyped]

        with mss.mss() as sct:
            monitor = sct.monitors[1] if len(sct.monitors) > 1 else sct.monitors[0]
            raw = sct.grab(monitor)
            img = Image.frombytes("RGB", raw.size, raw.bgra, "raw", "BGRX")

        if img.width > max_width:
            ratio = max_width / float(img.width)
            new_size = (max_width, int(img.height * ratio))
            img = img.resize(new_size, Image.Resampling.LANCZOS)

        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=82, optimize=True)
        b64 = base64.b64encode(buf.getvalue()).decode("ascii")
        now = datetime.now(timezone.utc).isoformat()
        return ScreenCaptureResult(
            ok=True,
            message=f"Đã chụp màn hình ({img.width}x{img.height}).",
            width=img.width,
            height=img.height,
            image_base64=b64,
            captured_at=now,
        )
    except Exception as exc:  # noqa: BLE001
        return ScreenCaptureResult(
            ok=False,
            message=f"Không thể chụp màn hình trong môi trường hiện tại: {exc}",
        )
