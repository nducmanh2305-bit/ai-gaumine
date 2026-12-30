"""Render an annotated floor-plan preview image with AI-suggested HVAC markers."""

from __future__ import annotations

import base64
import io
import json
import math
import re
import textwrap
from datetime import datetime
from pathlib import Path
from typing import Any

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


def extract_overlay_units(text: str) -> list[dict[str, Any]]:
    """Extract normalized (0..1) HVAC overlay unit coordinates from JSON block in AI reply."""
    for match in re.finditer(r"```(?:json)?\s*(\{.*?\})\s*```", text, flags=re.DOTALL):
        raw = match.group(1)
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            continue
        units = data.get("units")
        if isinstance(units, list) and units:
            return [u for u in units if isinstance(u, dict)]
    # Fallback: try bare JSON object containing "units"
    m = re.search(r'\{\s*"units"\s*:\s*\[.*?\]\s*\}', text, flags=re.DOTALL)
    if m:
        try:
            data = json.loads(m.group(0))
            units = data.get("units")
            if isinstance(units, list) and units:
                return [u for u in units if isinstance(u, dict)]
        except json.JSONDecodeError:
            pass
    return []


def strip_overlay_json(text: str) -> str:
    """Remove raw JSON overlay block from human-readable summary text."""
    cleaned = re.sub(r"```(?:json)?\s*\{.*?\}\s*```", "", text, flags=re.DOTALL)
    return re.sub(r"\n{3,}", "\n\n", cleaned).strip()


def extract_latest_suggestion(log_text: str) -> str:
    """Return the most recent AI suggestion block from the execution log."""
    text = log_text.strip()
    if not text:
        return "Chưa có nội dung gợi ý trong Nhật ký thực thi."
    for marker in ("[AI Tư vấn Điều hòa]:", "[Agent hiểu]:"):
        idx = text.rfind(marker)
        if idx != -1:
            snippet = text[idx:].strip()
            parts = snippet.split("\n\n")
            return strip_overlay_json("\n\n".join(parts[:4]).strip())
    parts = [p.strip() for p in text.split("\n\n") if p.strip()]
    return strip_overlay_json("\n\n".join(parts[-2:]) if parts else text)


def _clamp01(v: Any) -> float | None:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(f):
        return None
    # Handle LLMs that occasionally return 0..100 or 0..1000 instead of 0..1
    if f > 1.0:
        f = f / 1000.0 if f > 100.0 else f / 100.0
    return max(0.02, min(0.98, f))


def _norm_pt(val: Any) -> tuple[float, float] | None:
    if not isinstance(val, (list, tuple)) or len(val) < 2:
        return None
    x = _clamp01(val[0])
    y = _clamp01(val[1])
    if x is None or y is None:
        return None
    return (x, y)


def _draw_dashed_line(
    draw: ImageDraw.ImageDraw,
    p1: tuple[float, float],
    p2: tuple[float, float],
    color: tuple[int, int, int],
    width: int = 3,
    dash: float = 12.0,
    gap: float = 8.0,
) -> None:
    dx, dy = p2[0] - p1[0], p2[1] - p1[1]
    dist = math.hypot(dx, dy)
    if dist < 1.0:
        return
    ux, uy = dx / dist, dy / dist
    pos = 0.0
    while pos < dist:
        end = min(pos + dash, dist)
        a = (p1[0] + ux * pos, p1[1] + uy * pos)
        b = (p1[0] + ux * end, p1[1] + uy * end)
        draw.line([a, b], fill=color, width=width)
        pos += dash + gap


def _draw_arrow_head(
    draw: ImageDraw.ImageDraw,
    tip: tuple[float, float],
    from_pt: tuple[float, float],
    color: tuple[int, int, int],
    size: float = 12.0,
) -> None:
    dx, dy = tip[0] - from_pt[0], tip[1] - from_pt[1]
    dist = math.hypot(dx, dy)
    if dist < 1.0:
        return
    ux, uy = dx / dist, dy / dist
    px, py = -uy, ux
    left = (tip[0] - ux * size + px * (size * 0.5), tip[1] - uy * size + py * (size * 0.5))
    right = (tip[0] - ux * size - px * (size * 0.5), tip[1] - uy * size - py * (size * 0.5))
    draw.polygon([tip, left, right], fill=color)


def _draw_overlay_on_plan(
    base_img: Image.Image,
    units: list[dict[str, Any]],
) -> Image.Image:
    """Draw colored DL/DN boxes, airflow arrows, gas & drain routes directly on floor plan."""
    img = base_img.copy().convert("RGBA")
    overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    w, h = img.size

    cyan = (56, 189, 248)
    red = (248, 113, 113)
    green = (74, 222, 128)
    blue = (96, 165, 250)
    dark = (15, 23, 42, 220)
    font_tag = _load_font(max(13, min(18, w // 70)), bold=True)

    # First pass: draw pipes underneath unit badges
    for u in units:
        dl = _norm_pt(u.get("dl"))
        dn = _norm_pt(u.get("dn"))
        drain = _norm_pt(u.get("drain"))
        if dl is None:
            continue
        dl_px = (dl[0] * w, dl[1] * h)

        if dn is not None:
            dn_px = (dn[0] * w, dn[1] * h)
            elbow = (dn_px[0], dl_px[1])
            draw.line([dl_px, elbow, dn_px], fill=green, width=4)

        if drain is not None:
            dr_px = (drain[0] * w, drain[1] * h)
            elbow = (dl_px[0], dr_px[1])
            _draw_dashed_line(draw, dl_px, elbow, blue, width=3)
            _draw_dashed_line(draw, elbow, dr_px, blue, width=3)
            _draw_arrow_head(draw, dr_px, elbow, blue, size=11.0)
            draw.ellipse([dr_px[0] - 5, dr_px[1] - 5, dr_px[0] + 5, dr_px[1] + 5], fill=blue)

    # Second pass: draw DL/DN boxes, airflow arrows, and labels on top
    for idx, u in enumerate(units, start=1):
        code = str(u.get("code") or f"AC{idx:02d}")
        btu_raw = u.get("btu")
        btu_lbl = f" {int(btu_raw)//1000}K" if isinstance(btu_raw, (int, float)) and btu_raw >= 1000 else ""
        dl = _norm_pt(u.get("dl"))
        dn = _norm_pt(u.get("dn"))
        blow = u.get("blow_dir")

        if dl is not None:
            x, y = dl[0] * w, dl[1] * h
            bw, bh = max(56, w // 22), max(24, h // 32)
            # Airflow arrow pointing out from DL
            if isinstance(blow, (list, tuple)) and len(blow) >= 2:
                try:
                    bx, by = float(blow[0]), float(blow[1])
                    norm = math.hypot(bx, by)
                    if norm > 1e-4:
                        bx, by = bx / norm, by / norm
                        arr_len = max(36, w // 26)
                        tip = (x + bx * arr_len, y + by * arr_len)
                        draw.line([(x, y), tip], fill=cyan, width=4)
                        _draw_arrow_head(draw, tip, (x, y), cyan, size=13.0)
                except (TypeError, ValueError):
                    pass
            draw.rounded_rectangle(
                [x - bw / 2, y - bh / 2, x + bw / 2, y + bh / 2],
                radius=6,
                fill=dark,
                outline=cyan,
                width=3,
            )
            label = f"{code}{btu_lbl}"
            draw.text((x - bw / 2 + 6, y - bh / 2 + 3), label, fill=cyan, font=font_tag)

        if dn is not None:
            x, y = dn[0] * w, dn[1] * h
            bw, bh = max(54, w // 24), max(22, h // 34)
            draw.rounded_rectangle(
                [x - bw / 2, y - bh / 2, x + bw / 2, y + bh / 2],
                radius=6,
                fill=dark,
                outline=red,
                width=3,
            )
            draw.text((x - bw / 2 + 6, y - bh / 2 + 2), f"DN {code}", fill=red, font=font_tag)

    return Image.alpha_composite(img, overlay).convert("RGB")


def _badge_color(line: str) -> tuple[int, int, int] | None:
    low = line.lower()
    if any(k in low for k in ("dàn lạnh", "dan lanh", "dl ", "dl_")):
        return (56, 189, 248)
    if any(k in low for k in ("dàn nóng", "dan nong", "dn ", "dn_")):
        return (248, 113, 113)
    if any(k in low for k in ("ống đồng", "ong dong", "gas")):
        return (74, 222, 128)
    if any(k in low for k in ("thoát nước", "thoat nuoc", "thoát ngưng", "thoat ngung", "drain")):
        return (96, 165, 250)
    return None


def render_suggestion_preview(
    log_text: str,
    output_path: Path,
    screenshot_b64: str | None = None,
    overlay_units: list[dict[str, Any]] | None = None,
    title: str = "AI CAD GAUMINE — PHƯƠNG ÁN VỊ TRÍ ĐỀ XUẤT",
) -> Path:
    """Generate a visual PNG drawing HVAC unit markers & pipe routes directly on the floor plan."""
    width = 1280
    pad = 32
    bg_color = (18, 22, 29)
    panel_color = (29, 35, 46)
    border_color = (55, 65, 81)
    text_color = (232, 238, 247)
    muted_color = (156, 163, 175)
    accent = (59, 130, 246)

    font_title = _load_font(26, bold=True)
    font_sub = _load_font(15, bold=False)
    font_body = _load_font(18, bold=False)
    font_badge = _load_font(15, bold=True)

    units = overlay_units if overlay_units is not None else extract_overlay_units(log_text)
    wrapped_lines: list[tuple[str, tuple[int, int, int] | None]] = []
    if units:
        for idx, u in enumerate(units[:6], start=1):
            code = str(u.get("code") or f"AC{idx:02d}")
            btu_raw = u.get("btu")
            btu_str = f" ({int(btu_raw)//1000}K)" if isinstance(btu_raw, (int, float)) and btu_raw >= 1000 else ""
            note = str(u.get("note") or u.get("room") or "").strip()
            line = f"{code}{btu_str}: {note}" if note else f"{code}{btu_str} — đã ghim DL / DN / ống đồng / thoát ngưng"
            for chunk in (textwrap.wrap(line, width=92) or [line])[:1]:
                wrapped_lines.append((chunk, (56, 189, 248)))
    else:
        suggestion = extract_latest_suggestion(log_text)
        for raw_line in suggestion.splitlines():
            raw_line = raw_line.strip()
            if not raw_line:
                continue
            color = _badge_color(raw_line)
            for chunk in textwrap.wrap(raw_line, width=92) or [raw_line]:
                wrapped_lines.append((chunk, color))
                if len(wrapped_lines) >= 4:
                    break
            if len(wrapped_lines) >= 4:
                break

    # Load and annotate floor-plan screenshot if available
    cad_img: Image.Image | None = None
    if screenshot_b64:
        try:
            raw_bytes = base64.b64decode(screenshot_b64)
            loaded = Image.open(io.BytesIO(raw_bytes)).convert("RGB")
            max_w = width - pad * 2
            max_h = 720
            scale = min(max_w / loaded.width, max_h / loaded.height, 1.0)
            new_size = (max(1, int(loaded.width * scale)), max(1, int(loaded.height * scale)))
            cad_img = loaded.resize(new_size, Image.Resampling.LANCZOS)
            if units:
                cad_img = _draw_overlay_on_plan(cad_img, units)
        except Exception:  # noqa: BLE001
            cad_img = None

    header_h = 80
    img_block_h = (cad_img.height + 20) if cad_img is not None else 0
    line_h = 26
    body_h = max(70, min(176, len(wrapped_lines) * line_h + 28))
    legend_h = 44
    total_h = header_h + img_block_h + body_h + legend_h + pad * 2

    canvas = Image.new("RGB", (width, total_h), bg_color)
    draw = ImageDraw.Draw(canvas)

    draw.rectangle([0, 0, width, header_h], fill=(24, 31, 44))
    draw.rectangle([0, header_h - 4, width, header_h], fill=accent)
    draw.text((pad, 15), title, fill=text_color, font=font_title)
    mode_txt = f"Đã ghim {len(units)} cụm máy trên mặt bằng" if (cad_img and units) else "Chưa có tọa độ AI — xem tóm tắt ngắn"
    ts = datetime.now().strftime("%d/%m/%Y %H:%M")
    draw.text((pad, 50), f"{mode_txt} • {ts}", fill=muted_color, font=font_sub)

    y = header_h + pad
    if cad_img is not None:
        x_img = (width - cad_img.width) // 2
        draw.rounded_rectangle(
            [x_img - 2, y - 2, x_img + cad_img.width + 2, y + cad_img.height + 2],
            radius=8,
            outline=border_color,
            width=2,
        )
        canvas.paste(cad_img, (x_img, y))
        y += cad_img.height + 20

    panel_rect = [pad, y, width - pad, y + body_h]
    draw.rounded_rectangle(panel_rect, radius=10, fill=panel_color, outline=border_color, width=2)
    text_y = y + 14
    max_text_y = y + body_h - 18
    for line, dot_color in wrapped_lines:
        if text_y > max_text_y:
            break
        if not line:
            text_y += line_h // 2
            continue
        x_text = pad + 22
        if dot_color is not None:
            draw.ellipse([x_text, text_y + 7, x_text + 10, text_y + 17], fill=dot_color)
            x_text += 18
        draw.text((x_text, text_y), line, fill=text_color, font=font_body)
        text_y += line_h

    ly = y + body_h + 14
    legend_items = (
        ("Dàn lạnh (DL) + hướng gió", (56, 189, 248)),
        ("Dàn nóng (DN)", (248, 113, 113)),
        ("Ống đồng (xanh lá)", (74, 222, 128)),
        ("Thoát ngưng (nét đứt)", (96, 165, 250)),
    )
    lx = pad + 8
    for label, color in legend_items:
        draw.ellipse([lx, ly + 4, lx + 12, ly + 16], fill=color)
        draw.text((lx + 20, ly + 1), label, fill=muted_color, font=font_badge)
        lx += 245

    output_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(output_path, format="PNG")
    return output_path
