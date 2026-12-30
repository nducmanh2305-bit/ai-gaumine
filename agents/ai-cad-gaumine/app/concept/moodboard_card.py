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


def render_concept_board(pkg: ConceptPackage, output_path: Path) -> Path:
    """Render a side-by-side PA1/PA2 Moodboard + Functional Layout + Pros/Cons board."""
    width, height = 1280, 760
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

    # Bottom persuasion strip
    by0 = card_top + card_h + 18
    by1 = height - pad
    draw.rounded_rectangle([pad, by0, width - pad, by1], radius=10, fill=(24, 34, 48), outline=base_outline, width=2)
    draw.text((pad + 20, by0 + 14), "LUẬN ĐIỂM THUYẾT PHỤC KHÁCH HÀNG", fill=base_outline, font=f_label)
    script = pkg.persuasion_script or "Tập trung dẫn dắt khách về phương án Base dựa trên công năng, độ bền và ngân sách."
    sy = by0 + 38
    for ln in textwrap.wrap(script, width=112)[:3]:
        draw.text((pad + 20, sy), ln, fill=text_main, font=f_body)
        sy += 22

    output_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(output_path, format="PNG")
    return output_path
