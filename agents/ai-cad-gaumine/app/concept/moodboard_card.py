"""Render a crisp 2-column Concept presentation PNG (PA1 Base vs PA2 Secondary)."""

from __future__ import annotations

import textwrap
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from .models import ConceptPackage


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
    for path in (_BOLD_FONT_CANDIDATES if bold else _FONT_CANDIDATES):
        if Path(path).is_file():
            try:
                return ImageFont.truetype(path, size=size)
            except OSError:
                continue
    return ImageFont.load_default()


def _fit_cover(img: Image.Image, target_w: int, target_h: int) -> Image.Image:
    """Resize and center-crop an image cleanly to fill a swatch box."""
    src_w, src_h = img.size
    if src_w <= 0 or src_h <= 0:
        return img.resize((target_w, target_h))
    scale = max(target_w / src_w, target_h / src_h)
    nw, nh = max(1, int(src_w * scale)), max(1, int(src_h * scale))
    resized = img.resize((nw, nh), Image.Resampling.LANCZOS)
    left = (nw - target_w) // 2
    top = (nh - target_h) // 2
    return resized.crop((left, top, left + target_w, top + target_h))


def _build_concept_canvas(
    pkg: ConceptPackage,
    swatch_paths: list[Path | str] | None = None,
) -> Image.Image:
    """Build the PIL canvas for a PA1/PA2 Moodboard + Functional Layout + Pros/Cons board."""
    valid_swatches: list[Path] = []
    if swatch_paths:
        for p in swatch_paths[:6]:
            sp = Path(p)
            if sp.is_file():
                valid_swatches.append(sp)

    swatch_strip_h = 118 if valid_swatches else 0
    width, height = 1280, 760 + swatch_strip_h
    pad = 32
    bg = (16, 20, 27)
    card_bg = (26, 33, 45)
    base_outline = (56, 189, 248)
    alt_outline = (75, 85, 99)
    text_main = (236, 241, 248)
    text_muted = (156, 163, 175)
    green = (74, 222, 128)
    red = (248, 113, 113)
    amber = (251, 191, 36)

    f_title = _load_font(26, bold=True)
    f_sub = _load_font(15)
    f_head = _load_font(20, bold=True)
    f_label = _load_font(15, bold=True)
    f_body = _load_font(16)
    f_cap = _load_font(12)

    canvas = Image.new("RGB", (width, height), bg)
    draw = ImageDraw.Draw(canvas)

    # Header
    draw.rectangle([0, 0, width, 86], fill=(23, 30, 42))
    draw.rectangle([0, 82, width, 86], fill=base_outline)
    status_vi = "ĐÃ CHỐT BASE" if pkg.status == "APPROVED" else "CHỜ DUYỆT"
    draw.text(
        (pad, 16),
        f"CONCEPT {pkg.version} — {pkg.project_name}",
        fill=text_main,
        font=f_title,
    )
    draw.text(
        (pad, 52),
        f"{pkg.project_type} • Trạng thái: {status_vi} • Phương án base: {pkg.selected_base}",
        fill=text_muted,
        font=f_sub,
    )

    # 2 side-by-side option cards
    col_gap = 24
    col_w = (width - pad * 2 - col_gap) // 2
    card_top = 112
    card_h = 492

    for idx in range(2):
        x0 = pad + idx * (col_w + col_gap)
        y0 = card_top
        x1, y1 = x0 + col_w, y0 + card_h
        opt = pkg.options[idx] if idx < len(pkg.options) else None
        is_base = opt is not None and opt.code == pkg.selected_base
        border_col = base_outline if is_base else alt_outline

        draw.rounded_rectangle(
            [x0, y0, x1, y1],
            radius=12,
            fill=card_bg,
            outline=border_col,
            width=3 if is_base else 2,
        )
        if opt is None:
            continue

        cy = y0 + 20
        badge = " [BASE]" if is_base else ""
        draw.text(
            (x0 + 20, cy),
            f"{opt.code} — {opt.title}{badge}"[:44],
            fill=base_outline if is_base else text_main,
            font=f_head,
        )
        cy += 30
        draw.text((x0 + 20, cy), opt.role, fill=text_muted, font=f_sub)
        cy += 32

        sections = (
            ("MẶT BẰNG CÔNG NĂNG", opt.functional_layout, text_main, 3),
            ("MOODBOARD VẬT LIỆU", opt.moodboard_materials, text_main, 3),
        )
        for sec_title, sec_body, sec_col, max_lines in sections:
            draw.text((x0 + 20, cy), sec_title, fill=amber, font=f_label)
            cy += 22
            for ln in (textwrap.wrap(sec_body or "(Chưa nhập)", width=54) or ["(Chưa nhập)"])[:max_lines]:
                draw.text((x0 + 20, cy), ln, fill=sec_col, font=f_body)
                cy += 22
            cy += 14

        draw.text((x0 + 20, cy), "ƯU ĐIỂM", fill=green, font=f_label)
        cy += 22
        for item in (opt.pros or ["—"])[:3]:
            for ln in textwrap.wrap(f"+ {item}", width=54)[:2]:
                draw.text((x0 + 20, cy), ln, fill=text_main, font=f_body)
                cy += 21
        cy += 12

        draw.text((x0 + 20, cy), "NHƯỢC ĐIỂM", fill=red, font=f_label)
        cy += 22
        for item in (opt.cons or ["—"])[:3]:
            for ln in textwrap.wrap(f"- {item}", width=54)[:2]:
                draw.text((x0 + 20, cy), ln, fill=text_main, font=f_body)
                cy += 21

    cur_y = card_top + card_h + 18

    # Optional real material swatch thumbnails strip
    if valid_swatches:
        draw.rounded_rectangle(
            [pad, cur_y, width - pad, cur_y + 102],
            radius=10,
            fill=card_bg,
            outline=alt_outline,
            width=2,
        )
        draw.text((pad + 18, cur_y + 8), "ẢNH VẬT LIỆU THỰC TẾ (MOODBOARD SWATCH)", fill=amber, font=f_cap)
        sw_w, sw_h = 180, 62
        sw_gap = 16
        sx = pad + 18
        sy = cur_y + 28
        for sp in valid_swatches:
            try:
                with Image.open(sp) as im:
                    thumb = _fit_cover(im.convert("RGB"), sw_w, sw_h)
                canvas.paste(thumb, (sx, sy))
                draw.rectangle([sx, sy, sx + sw_w, sy + sw_h], outline=base_outline, width=1)
                cap = sp.stem[:20]
                draw.rectangle([sx, sy + sw_h - 18, sx + sw_w, sy + sw_h], fill=(15, 23, 42))
                draw.text((sx + 6, sy + sw_h - 16), cap, fill=text_main, font=f_cap)
                sx += sw_w + sw_gap
            except Exception:  # noqa: BLE001
                continue
        cur_y += swatch_strip_h

    # Bottom persuasion strip
    by0 = cur_y
    by1 = height - pad
    draw.rounded_rectangle([pad, by0, width - pad, by1], radius=10, fill=(24, 34, 48), outline=base_outline, width=2)
    draw.text((pad + 20, by0 + 14), "LUẬN ĐIỂM THUYẾT PHỤC KHÁCH HÀNG", fill=base_outline, font=f_label)
    script = pkg.persuasion_script or "Tập trung dẫn dắt khách về phương án Base dựa trên công năng, độ bền và ngân sách."
    sy = by0 + 38
    for ln in textwrap.wrap(script, width=112)[:3]:
        draw.text((pad + 20, sy), ln, fill=text_main, font=f_body)
        sy += 22

    return canvas


def render_concept_board(
    pkg: ConceptPackage,
    output_path: Path,
    swatch_paths: list[Path | str] | None = None,
) -> Path:
    """Render a side-by-side PA1/PA2 Moodboard + Functional Layout + Pros/Cons PNG."""
    canvas = _build_concept_canvas(pkg, swatch_paths=swatch_paths)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(output_path, format="PNG")
    return output_path


def export_concept_pdf(
    pkg: ConceptPackage,
    output_pdf_path: Path,
    swatch_paths: list[Path | str] | None = None,
) -> Path:
    """Export the Concept presentation board as a crisp 1-page PDF using Pillow."""
    canvas = _build_concept_canvas(pkg, swatch_paths=swatch_paths)
    output_pdf_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(output_pdf_path, format="PDF", resolution=150.0)
    return output_pdf_path
