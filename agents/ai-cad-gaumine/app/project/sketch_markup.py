"""Floorplan preview and freehand markup PNG renderer for Tab 1 (Hiện trạng)."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont

from .models import PlotInfo, ProjectData, RoomMeasurement
from .storage import project_dir, save_project
from .survey_drawer import compute_buildable_rect, compute_room_positions


@dataclass
class MarkupStroke:
    """A single freehand annotation item in normalized canvas coordinates (0..1)."""

    kind: str  # "pen" | "line" | "arrow" | "text"
    color: str = "#ef4444"
    width: int = 3
    points: list[tuple[float, float]] = field(default_factory=list)
    text: str = ""


def _load_font(size: int) -> ImageFont.ImageFont | ImageFont.FreeTypeFont:
    for candidate in (
        "DejaVuSans.ttf",
        "arial.ttf",
        "SegoeUI.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ):
        try:
            return ImageFont.truetype(candidate, size=size)
        except OSError:
            continue
    return ImageFont.load_default()


def compute_floorplan_transform(
    rooms: list[RoomMeasurement],
    plot: PlotInfo | None,
    width: int,
    height: int,
    pad: int = 56,
) -> tuple[float, float, float, float]:
    """Compute (min_x, max_y, scale, offset_y) mapping world mm -> pixel (px, py).

    Returns ``(min_x, min_y, scale, world_h)`` so callers can map any world (x, y)
    consistently across both tk.Canvas and Pillow exports.
    """
    valid_rooms = [r for r in rooms if r.length_mm > 0 and r.width_mm > 0]
    has_plot = plot is not None and plot.is_set

    xs: list[float] = []
    ys: list[float] = []
    placed = compute_room_positions(valid_rooms, origin=(0.0, 0.0)) if valid_rooms else []

    if placed:
        for r, px, py in placed:
            w = max(50.0, float(r.wall_mm))
            xs.extend([px - w, px + float(r.length_mm) + w])
            ys.extend([py - w, py + float(r.width_mm) + w])
        min_rx, max_rx = min(xs), max(xs)
        min_ry, max_ry = min(ys), max(ys)
        if has_plot and plot is not None:
            has_explicit_coords = any(r.x_mm is not None and r.y_mm is not None for r in valid_rooms)
            if has_explicit_coords:
                ox, oy = 0.0, 0.0
            else:
                ox = min_rx - float(plot.front_setback_mm)
                oy = min_ry - float(plot.rear_setback_mm)
            xs.extend([ox, ox + float(plot.length_mm)])
            ys.extend([oy, oy + float(plot.width_mm)])
    elif has_plot and plot is not None:
        xs = [0.0, float(plot.length_mm)]
        ys = [0.0, float(plot.width_mm)]
    else:
        return (0.0, 0.0, 1.0, float(max(1, height - pad * 2)))

    min_x, max_x = min(xs), max(xs)
    min_y, max_y = min(ys), max(ys)
    world_w = max(1.0, max_x - min_x)
    world_h = max(1.0, max_y - min_y)
    avail_w = max(1.0, width - pad * 2)
    avail_h = max(1.0, height - pad * 2)
    scale = min(avail_w / world_w, avail_h / world_h)
    return (min_x, min_y, scale, world_h)


def _to_px(
    wx: float,
    wy: float,
    transform: tuple[float, float, float, float],
    pad: int = 56,
) -> tuple[float, float]:
    min_x, min_y, scale, world_h = transform
    px = pad + (wx - min_x) * scale
    py = pad + (world_h - (wy - min_y)) * scale
    return (px, py)


def render_markup_png(
    rooms: list[RoomMeasurement],
    plot: PlotInfo | None,
    strokes: list[MarkupStroke],
    output_path: Path | str,
    size: tuple[int, int] = (1200, 760),
    project_name: str = "",
) -> Path:
    """Render the current floorplan + plot boundary + freehand markup strokes to PNG."""
    w_px, h_px = size
    pad = 56
    img = Image.new("RGB", (w_px, h_px), "#0f172a")
    draw = ImageDraw.Draw(img)
    font_title = _load_font(18)
    font_lbl = _load_font(15)
    font_small = _load_font(13)

    # Subtle grid background
    for gx in range(0, w_px, 40):
        draw.line([(gx, 0), (gx, h_px)], fill="#1e293b", width=1)
    for gy in range(0, h_px, 40):
        draw.line([(0, gy), (w_px, gy)], fill="#1e293b", width=1)

    header = "GHI CHU VE TAY HIEN TRANG"
    if project_name.strip():
        header += f" — {project_name.strip().upper()}"
    draw.text((20, 14), header, fill="#e2e8f0", font=font_title)

    valid_rooms = [r for r in rooms if r.length_mm > 0 and r.width_mm > 0]
    has_plot = plot is not None and plot.is_set
    tf = compute_floorplan_transform(valid_rooms, plot if has_plot else None, w_px, h_px, pad=pad)
    placed = compute_room_positions(valid_rooms, origin=(0.0, 0.0)) if valid_rooms else []

    # Plot boundary & setback zone
    if has_plot and plot is not None:
        has_explicit_coords = any(r.x_mm is not None and r.y_mm is not None for r in valid_rooms)
        if placed and not has_explicit_coords:
            min_rx = min(px - max(50.0, float(r.wall_mm)) for r, px, _ in placed)
            min_ry = min(py - max(50.0, float(r.wall_mm)) for r, _, py in placed)
            ox = min_rx - float(plot.front_setback_mm)
            oy = min_ry - float(plot.rear_setback_mm)
        else:
            ox, oy = 0.0, 0.0
        p0 = _to_px(ox, oy + float(plot.width_mm), tf, pad=pad)
        p1 = _to_px(ox + float(plot.length_mm), oy, tf, pad=pad)
        draw.rectangle([p0, p1], outline="#ef4444", width=2)
        edge = (plot.frontage_edge or "BOTTOM").strip().upper()
        edge_vi = {"BOTTOM": "DUOI", "TOP": "TREN", "LEFT": "TRAI", "RIGHT": "PHAI"}.get(edge, "DUOI")
        draw.text(
            (p0[0] + 6, max(38, p0[1] - 20)),
            f"DAT {plot.length_mm / 1000.0:.2f}x{plot.width_mm / 1000.0:.2f}m = {plot.area_m2:.1f} m2 | MT: {edge_vi}",
            fill="#fca5a5",
            font=font_small,
        )
        if plot.front_setback_mm > 0 or plot.rear_setback_mm > 0:
            inner = compute_buildable_rect(plot, origin=(ox, oy))
            if inner is not None:
                bx1, by1, bx2, by2 = inner
                s0 = _to_px(bx1, by2, tf, pad=pad)
                s1 = _to_px(bx2, by1, tf, pad=pad)
                draw.rectangle([s0, s1], outline="#f59e0b", width=1)
                draw.text(
                    (s0[0] + 4, s0[1] + 4),
                    f"CHI GIOI LUI (T:{plot.front_setback_mm / 1000.0:g}m / S:{plot.rear_setback_mm / 1000.0:g}m)",
                    fill="#fcd34d",
                    font=font_small,
                )

    # Rooms
    for room, rx, ry in placed:
        wall = max(50.0, float(room.wall_mm))
        o0 = _to_px(rx - wall, ry + float(room.width_mm) + wall, tf, pad=pad)
        o1 = _to_px(rx + float(room.length_mm) + wall, ry - wall, tf, pad=pad)
        i0 = _to_px(rx, ry + float(room.width_mm), tf, pad=pad)
        i1 = _to_px(rx + float(room.length_mm), ry, tf, pad=pad)
        draw.rectangle([o0, o1], outline="#64748b", width=2)
        draw.rectangle([i0, i1], fill="#1e293b", outline="#cbd5e1", width=2)
        cx = (i0[0] + i1[0]) / 2.0
        cy = (i0[1] + i1[1]) / 2.0
        draw.text((cx - 36, cy - 14), room.name.upper(), fill="#f8fafc", font=font_lbl)
        draw.text(
            (cx - 42, cy + 4),
            f"{room.length_mm / 1000.0:.2f}x{room.width_mm / 1000.0:.2f}m ({room.area_m2:.1f}m2)",
            fill="#94a3b8",
            font=font_small,
        )

    # Freehand annotations (normalized 0..1 -> canvas px)
    for st in strokes:
        pts_px = [(x * w_px, y * h_px) for x, y in st.points]
        if not pts_px:
            continue
        if st.kind == "text" and st.text:
            draw.text(pts_px[0], st.text, fill=st.color, font=font_lbl)
        elif st.kind == "pen" and len(pts_px) >= 2:
            draw.line(pts_px, fill=st.color, width=max(1, st.width))
        elif st.kind in ("line", "arrow") and len(pts_px) >= 2:
            start, end = pts_px[0], pts_px[-1]
            draw.line([start, end], fill=st.color, width=max(1, st.width))
            if st.kind == "arrow":
                ang = math.atan2(end[1] - start[1], end[0] - start[0])
                head_len = 14.0
                left = (end[0] - head_len * math.cos(ang - 0.45), end[1] - head_len * math.sin(ang - 0.45))
                right = (end[0] - head_len * math.cos(ang + 0.45), end[1] - head_len * math.sin(ang + 0.45))
                draw.polygon([end, left, right], fill=st.color)

    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    img.save(out, format="PNG")
    return out


def save_markup_to_project(
    project: ProjectData,
    strokes: list[MarkupStroke],
    projects_dir: Path,
    size: tuple[int, int] = (1200, 760),
) -> Path:
    """Save a rendered markup PNG straight into the project's site_photos folder."""
    photos_dir = project_dir(project.project_name, projects_dir) / "site_photos"
    photos_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    fname = f"ve_tay_{stamp}.png"
    out_path = photos_dir / fname
    plot_arg: Any = project.plot if project.project_mode == "NEW" and project.plot.is_set else None
    render_markup_png(
        rooms=project.rooms,
        plot=plot_arg,
        strokes=strokes,
        output_path=out_path,
        size=size,
        project_name=project.project_name,
    )
    if fname not in project.site_photos:
        project.site_photos.append(fname)
    save_project(project, projects_dir)
    return out_path
