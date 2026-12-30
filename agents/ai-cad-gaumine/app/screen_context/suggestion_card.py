"""Render a clean visual preview card from AI placement suggestions in the log."""

from __future__ import annotations

import base64
import io
import textwrap
from datetime import datetime
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


_FONT_CANDIDATES = (
    r"C:\Windows\Fonts\segoeui.ttf",
    r"C:\Windows\Fonts\arial.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
)
_BOLD_FONT_CANDIDATES = (
    r"C:\Windows\Fonts\segoeuib.ttf",
    r"C:\Windows\Fonts\arialbd.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
)


def _load_font(size: int, bold: bool = False) -> ImageFont.ImageFont:
    candidates = _BOLD_FONT_CANDIDATES if bold else _FONT_CANDIDATES
    for path in candidates:
        if Path(path).is_file():
            try:
                return ImageFont.truetype(path, size=size)
            except OSError:
                continue
    return ImageFont.load_default()


def extract_latest_suggestion(log_text: str) -> str:
    """Return the most recent AI suggestion block from the execution log."""
    text = log_text.strip()
    if not text:
        return "Chưa có nội dung gợi ý trong Nhật ký thực thi."
    for marker in ("[AI Tư vấn Điều hòa]:", "[Agent hiểu]:"):
        idx = text.rfind(marker)
        if idx != -1:
            snippet = text[idx:].strip()
            # Keep the latest suggestion block concise
            parts = snippet.split("\n\n")
            return "\n\n".join(parts[:3]).strip()
    # Fallback: last non-empty section
    parts = [p.strip() for p in text.split("\n\n") if p.strip()]
    return "\n\n".join(parts[-2:]) if parts else text


def _badge_color(line: str) -> tuple[int, int, int] | None:
    low = line.lower()
    if any(k in low for k in ("dàn lạnh", "dan lanh", "dl ", "dl_")):
        return (56, 189, 248)   # cyan - indoor unit
    if any(k in low for k in ("dàn nóng", "dan nong", "dn ", "dn_")):
        return (248, 113, 113)  # red - outdoor unit
    if any(k in low for k in ("ống đồng", "ong dong", "gas")):
        return (74, 222, 128)   # green - copper gas pipe
    if any(k in low for k in ("thoát nước", "thoat nuoc", "thoát ngưng", "thoat ngung", "drain")):
        return (96, 165, 250)   # blue - drain pipe
    return None


def render_suggestion_preview(
    log_text: str,
    output_path: Path,
    screenshot_b64: str | None = None,
    title: str = "AI CAD GAUMINE — GỢI Ý VỊ TRÍ LẮP ĐẶT",
) -> Path:
    """Generate a high-clarity PNG combining the CAD screenshot (if any) and AI suggestions."""
    width = 1280
    pad = 36
    bg_color = (18, 22, 29)
    panel_color = (29, 35, 46)
    border_color = (55, 65, 81)
    text_color = (232, 238, 247)
    muted_color = (156, 163, 175)
    accent = (59, 130, 246)

    font_title = _load_font(28, bold=True)
    font_sub = _load_font(16, bold=False)
    font_body = _load_font(20, bold=False)
    font_badge = _load_font(15, bold=True)

    suggestion = extract_latest_suggestion(log_text)
    wrapped_lines: list[tuple[str, tuple[int, int, int] | None]] = []
    for raw_line in suggestion.splitlines():
        raw_line = raw_line.strip()
        if not raw_line:
            wrapped_lines.append(("", None))
            continue
        color = _badge_color(raw_line)
        for chunk in textwrap.wrap(raw_line, width=78) or [raw_line]:
            wrapped_lines.append((chunk, color))

    # Optional CAD floor-plan screenshot preview
    cad_img: Image.Image | None = None
    if screenshot_b64:
        try:
            raw_bytes = base64.b64decode(screenshot_b64)
            loaded = Image.open(io.BytesIO(raw_bytes)).convert("RGB")
            max_w = width - pad * 2
            max_h = 560
            scale = min(max_w / loaded.width, max_h / loaded.height, 1.0)
            new_size = (max(1, int(loaded.width * scale)), max(1, int(loaded.height * scale)))
            cad_img = loaded.resize(new_size, Image.Resampling.LANCZOS)
        except Exception:  # noqa: BLE001
            cad_img = None

    header_h = 92
    img_block_h = (cad_img.height + 28) if cad_img is not None else 0
    line_h = 30
    body_h = max(140, len(wrapped_lines) * line_h + 64)
    legend_h = 52
    total_h = header_h + img_block_h + body_h + legend_h + pad * 2

    canvas = Image.new("RGB", (width, total_h), bg_color)
    draw = ImageDraw.Draw(canvas)

    # Header bar
    draw.rectangle([0, 0, width, header_h], fill=(24, 31, 44))
    draw.rectangle([0, header_h - 4, width, header_h], fill=accent)
    draw.text((pad, 20), title, fill=text_color, font=font_title)
    ts = datetime.now().strftime("%d/%m/%Y %H:%M")
    draw.text((pad, 58), f"Tạo từ Nhật ký thực thi lúc {ts}", fill=muted_color, font=font_sub)

    y = header_h + pad

    # Embedded screenshot if available
    if cad_img is not None:
        x_img = (width - cad_img.width) // 2
        draw.rounded_rectangle(
            [x_img - 3, y - 3, x_img + cad_img.width + 3, y + cad_img.height + 3],
            radius=8,
            outline=border_color,
            width=2,
        )
        canvas.paste(cad_img, (x_img, y))
        y += cad_img.height + 28

    # Structured AI suggestion panel
    panel_rect = [pad, y, width - pad, y + body_h]
    draw.rounded_rectangle(panel_rect, radius=12, fill=panel_color, outline=border_color, width=2)
    text_y = y + 26
    for line, dot_color in wrapped_lines:
        if not line:
            text_y += line_h // 2
            continue
        x_text = pad + 26
        if dot_color is not None:
            draw.ellipse([x_text, text_y + 8, x_text + 12, text_y + 20], fill=dot_color)
            x_text += 22
        draw.text((x_text, text_y), line, fill=text_color, font=font_body)
        text_y += line_h

    # Bottom color legend
    ly = y + body_h + 18
    legend_items = (
        ("Dàn lạnh (DL)", (56, 189, 248)),
        ("Dàn nóng (DN)", (248, 113, 113)),
        ("Ống đồng", (74, 222, 128)),
        ("Thoát ngưng", (96, 165, 250)),
    )
    lx = pad + 8
    for label, color in legend_items:
        draw.ellipse([lx, ly + 4, lx + 14, ly + 18], fill=color)
        draw.text((lx + 22, ly + 2), label, fill=muted_color, font=font_badge)
        lx += 190

    output_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(output_path, format="PNG")
    return output_path
