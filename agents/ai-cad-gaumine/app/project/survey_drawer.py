"""Draw adjacent existing-condition (survey) 2D rooms with thick walls and symbols."""

from __future__ import annotations

import math
import re

from app.cad_bridge.base import ActionResult, CadAdapter, Point2D

from .models import PlotInfo, RoomMeasurement


SURVEY_LAYERS: tuple[tuple[str, int], ...] = (
    ("KT-HT-RANHDAT", 1),
    ("KT-HT-TUONG", 7),
    ("KT-HT-CUA", 4),
    ("KT-HT-KETCAU", 6),
    ("KT-HT-MEP", 5),
    ("KT-HT-TEXT", 2),
    ("KT-HT-DIM", 8),
)


def compute_room_positions(
    rooms: list[RoomMeasurement], origin: Point2D = (0.0, 0.0)
) -> list[tuple[RoomMeasurement, float, float]]:
    """Compute lower-left inner corners so adjacent rooms share their separating wall.

    When ``room.anchor_room`` matches a previously placed room (case-insensitive),
    this room attaches to that anchor instead of the immediately previous room,
    enabling L-shaped and T-shaped layouts.
    """
    placed: list[tuple[RoomMeasurement, float, float]] = []
    if not rooms:
        return placed

    placed_by_name: dict[str, tuple[RoomMeasurement, float, float]] = {}
    ox, oy = float(origin[0]), float(origin[1])

    for idx, room in enumerate(rooms):
        if room.x_mm is not None and room.y_mm is not None:
            rx = ox + float(room.x_mm)
            ry = oy + float(room.y_mm)
        elif idx == 0:
            rx, ry = ox, oy
        else:
            anchor_key = (room.anchor_room or "").strip().lower()
            anchor_r, anchor_x, anchor_y = placed_by_name.get(anchor_key, placed[-1])
            wall = max(float(room.wall_mm), float(anchor_r.wall_mm))
            direction = (room.attach_dir or "RIGHT").upper()
            if direction == "LEFT":
                rx = anchor_x - wall - float(room.length_mm)
                ry = anchor_y
            elif direction == "TOP":
                rx = anchor_x
                ry = anchor_y + float(anchor_r.width_mm) + wall
            elif direction == "BOTTOM":
                rx = anchor_x
                ry = anchor_y - wall - float(room.width_mm)
            else:  # RIGHT (default)
                rx = anchor_x + float(anchor_r.length_mm) + wall
                ry = anchor_y
        entry = (room, rx, ry)
        placed.append(entry)
        placed_by_name[room.name.strip().lower()] = entry

    return placed


def detect_room_overlaps(
    rooms: list[RoomMeasurement], origin: Point2D = (0.0, 0.0), tol_mm: float = 1.0
) -> list[tuple[str, str]]:
    """Return pairs of room names whose inner footprints overlap beyond ``tol_mm``."""
    valid = [r for r in rooms if r.length_mm > 0 and r.width_mm > 0]
    placed = compute_room_positions(valid, origin=origin)
    overlaps: list[tuple[str, str]] = []
    for i in range(len(placed)):
        ra, ax, ay = placed[i]
        ax2, ay2 = ax + float(ra.length_mm), ay + float(ra.width_mm)
        for j in range(i + 1, len(placed)):
            rb, bx, by = placed[j]
            bx2, by2 = bx + float(rb.length_mm), by + float(rb.width_mm)
            ox = min(ax2, bx2) - max(ax, bx)
            oy = min(ay2, by2) - max(ay, by)
            if ox > tol_mm and oy > tol_mm:
                overlaps.append((ra.name, rb.name))
    return overlaps


def compute_buildable_rect(
    plot: PlotInfo,
    origin: Point2D = (0.0, 0.0),
) -> tuple[float, float, float, float] | None:
    """Return (x1, y1, x2, y2) inside plot front/rear setbacks, or None if invalid/collapsed."""
    if not plot.is_set:
        return None
    ox, oy = float(origin[0]), float(origin[1])
    length = float(plot.length_mm)
    width = float(plot.width_mm)
    front_sb = max(0.0, float(plot.front_setback_mm or 0.0))
    rear_sb = max(0.0, float(plot.rear_setback_mm or 0.0))
    edge = (plot.frontage_edge or "BOTTOM").strip().upper()
    if edge not in {"BOTTOM", "TOP", "LEFT", "RIGHT"}:
        edge = "BOTTOM"
    bx1, by1, bx2, by2 = ox, oy, ox + length, oy + width
    if edge == "BOTTOM":
        by1 += front_sb
        by2 -= rear_sb
    elif edge == "TOP":
        by2 -= front_sb
        by1 += rear_sb
    elif edge == "LEFT":
        bx1 += front_sb
        bx2 -= rear_sb
    else:
        bx2 -= front_sb
        bx1 += rear_sb
    if bx2 <= bx1 or by2 <= by1:
        return None
    return (bx1, by1, bx2, by2)


def detect_out_of_bounds_rooms(
    rooms: list[RoomMeasurement],
    plot: PlotInfo | None,
    origin: Point2D = (0.0, 0.0),
    tol_mm: float = 1.0,
    respect_setbacks: bool = True,
) -> list[str]:
    """Return room names whose footprint extends outside the plot (or setback zone when set)."""
    if plot is None or not plot.is_set:
        return []
    valid = [r for r in rooms if r.length_mm > 0 and r.width_mm > 0]
    placed = compute_room_positions(valid, origin=origin)
    ox, oy = origin
    bx1, by1, bx2, by2 = ox, oy, ox + float(plot.length_mm), oy + float(plot.width_mm)
    if respect_setbacks and (plot.front_setback_mm > 0 or plot.rear_setback_mm > 0):
        inner = compute_buildable_rect(plot, origin=origin)
        if inner is not None:
            bx1, by1, bx2, by2 = inner
    out: list[str] = []
    for r, x, y in placed:
        x2 = x + float(r.length_mm)
        y2 = y + float(r.width_mm)
        if x < bx1 - tol_mm or y < by1 - tol_mm or x2 > bx2 + tol_mm or y2 > by2 + tol_mm:
            out.append(r.name)
    return out


def detect_openings(note: str) -> set[str]:
    """Detect schematic architectural & MEP symbols requested in a room's Vietnamese note."""
    low = (note or "").lower()
    found: set[str] = set()
    if any(k in low for k in ("cửa đi", "cua di", "cửa chính", "cua chinh", "door")):
        found.add("door")
    if any(k in low for k in ("cửa sổ", "cua so", "window", "kính")):
        found.add("window")
    if any(k in low for k in ("hộp kỹ thuật", "hop ky thuat", "hkt", "shaft")):
        found.add("shaft")
    if any(k in low for k in ("cột", "cot", "column", "trụ", "tru")):
        found.add("column")
    if any(k in low for k in ("dầm", "dam", "đà", "beam", "cos.d")):
        found.add("beam")
    if any(k in low for k in ("bồn rửa", "bon rua", "chậu rửa", "chau rua", "lavabo")):
        found.add("drain_sink")
    if any(k in low for k in ("thoát mưa", "thoat mua", "nước mưa", "nuoc mua")):
        found.add("drain_rain")
    if any(k in low for k in ("máy giặt", "may giat", "vòi nước", "voi nuoc")):
        found.add("drain_washer")
    if any(k in low for k in ("thoát sàn", "thoat san", "phễu thu", "pheu thu")):
        found.add("floor_drain")
    return found


_SIZE_PATTERNS: dict[str, str] = {
    "column": r"(?:cột|cot|column|trụ|tru)\s*(\d{2,4})\s*[x×*]\s*(\d{2,4})",
    "shaft": r"(?:hộp\s*kỹ\s*thuật|hop\s*ky\s*thuat|hkt|shaft)\s*(\d{2,4})\s*[x×*]\s*(\d{2,4})",
    "beam": r"(?:dầm|dam|đà|beam)\s*(\d{2,4})(?:\s*[x×*]\s*(\d{2,4}))?",
}


def parse_symbol_sizes(note: str) -> dict[str, tuple[float, float]]:
    """Parse optional custom symbol sizes (mm) from a Vietnamese room note.

    Examples: 'cột 220x400', 'hkt 400x600', 'dầm 200x350'.
    """
    low = (note or "").lower()
    sizes: dict[str, tuple[float, float]] = {}
    for key, pattern in _SIZE_PATTERNS.items():
        match = re.search(pattern, low)
        if not match:
            continue
        w = float(match.group(1))
        h = float(match.group(2)) if match.group(2) else w
        if w > 0 and h > 0:
            sizes[key] = (w, h)
    return sizes


def parse_beam_elevation_m(note: str, ceiling_mm: float = 3000.0) -> float:
    """Parse beam soffit elevation (m) from 'cos.d +2.875' or fall back to ceiling - 0.25m."""
    match = re.search(r"(?:cos\.?\s*d|dầm\s*cao|dam\s*cao)\s*\+?(\d+(?:[.,]\d+)?)", (note or "").lower())
    if match:
        try:
            val = float(match.group(1).replace(",", "."))
            if 1.5 <= val <= 10.0:
                return round(val, 3)
        except ValueError:
            pass
    return round(max(1.8, (float(ceiling_mm) - 250.0) / 1000.0), 3)


def _draw_elevation_symbol(cad: CadAdapter, center: Point2D, label: str) -> None:
    """Draw a compact architectural ceiling/beam elevation symbol (circle + cross + label)."""
    cx, cy = float(center[0]), float(center[1])
    r = 75.0
    oct_pts = [
        (round(cx + r * math.cos(math.radians(a)), 1), round(cy + r * math.sin(math.radians(a)), 1))
        for a in range(0, 360, 45)
    ]
    cad.add_polyline(oct_pts, closed=True, layer="KT-HT-TEXT")
    cad.add_line((cx - r * 1.4, cy), (cx + r * 3.8, cy), layer="KT-HT-TEXT")
    cad.add_line((cx, cy - r * 1.3), (cx, cy + r * 1.3), layer="KT-HT-TEXT")
    cad.add_text(label, position=(cx + r * 1.25, cy + 25.0), height=95.0, layer="KT-HT-TEXT")


def parse_opening_tag(
    note: str,
    kind: str,
    fallback_idx: int = 1,
) -> tuple[str, str, float | None]:
    """Parse door/window tag code and dimensions from note, e.g. 'D1 1140x2310' or 'S1 1475x1475 +0.825'."""
    if kind == "door":
        pat = r"\b(D[W\d]{1,3})\b(?:\s*(\d{3,4})\s*[x×*]\s*(\d{3,4}))?(?:\s*([±+\-]\d+(?:\.\d+)?))?"
        default_code = f"D{fallback_idx}"
    else:
        pat = r"\b(S[W\d]{1,3}|VK\d{1,3})\b(?:\s*(\d{3,4})\s*[x×*]\s*(\d{3,4}))?(?:\s*([±+\-]\d+(?:\.\d+)?))?"
        default_code = f"S{fallback_idx}"
    match = re.search(pat, note or "", flags=re.IGNORECASE)
    if not match:
        return default_code, "", None
    code = match.group(1).upper()
    w_str, h_str, elev = match.group(2), match.group(3), match.group(4)
    size_parts: list[str] = []
    width_mm: float | None = None
    if w_str and h_str:
        size_parts.append(f"{w_str}x{h_str}")
        try:
            width_mm = float(w_str)
        except ValueError:
            width_mm = None
    if elev:
        size_parts.append(elev)
    return code, " ".join(size_parts), width_mm


def _draw_opening_tag(cad: CadAdapter, center: Point2D, code: str, size_label: str = "") -> None:
    """Draw a circular door/window code bubble (D1, S1, VK01) and optional RxC text."""
    cx, cy = float(center[0]), float(center[1])
    r = 115.0
    oct_pts = [
        (round(cx + r * math.cos(math.radians(a)), 1), round(cy + r * math.sin(math.radians(a)), 1))
        for a in range(0, 360, 45)
    ]
    cad.add_polyline(oct_pts, closed=True, layer="KT-HT-CUA")
    cad.add_text(code, position=(cx - r * 0.55, cy - 45.0), height=95.0, layer="KT-HT-TEXT")
    if size_label:
        cad.add_text(size_label, position=(cx + r + 35.0, cy - 40.0), height=80.0, layer="KT-HT-TEXT")


def draw_survey_title_block(
    cad: CadAdapter,
    origin: Point2D,
    project_name: str = "",
    client_name: str = "",
    total_area_m2: float = 0.0,
) -> None:
    """Draw a compact A3-style architectural title block panel matching 1._HIỆN_TRẠNG.pdf."""
    ox, oy = float(origin[0]), float(origin[1])
    panel_w = 5850.0
    row_h = 340.0
    rows = [
        "LUU Y: DON VI DO MM | CAO DO M | KIEM TRA THUC TE TRUOC THI CONG",
        f"CHU DAU TU: {(client_name or 'CHUA NHAP').strip().upper()}",
        f"TEN CONG TRINH: {(project_name or 'NOI THAT').strip().upper()} ({total_area_m2:.1f} m2)",
        "TEN BAN VE: MAT BANG HIEN TRANG | TY LE: 1/40 | SO BAN VE: CT-01",
    ]
    total_h = len(rows) * row_h
    cad.add_rectangle((ox, oy - total_h), panel_w, total_h, layer="KT-HT-TUONG")
    for idx, text in enumerate(rows):
        if idx > 0:
            y_div = oy - idx * row_h
            cad.add_line((ox, y_div), (ox + panel_w, y_div), layer="KT-HT-TUONG")
        cad.add_text(
            text,
            position=(ox + 80.0, oy - (idx + 1) * row_h + 110.0),
            height=110.0 if idx < 3 else 125.0,
            layer="KT-HT-TEXT",
        )


def draw_room_schedule_table(
    cad: CadAdapter,
    rooms: list[RoomMeasurement],
    origin: Point2D,
) -> None:
    """Draw a compact room-area schedule table beside the survey floorplan."""
    if not rooms:
        return
    ox, oy = float(origin[0]), float(origin[1])
    col_widths = (550.0, 1750.0, 1850.0, 750.0, 950.0)
    total_w = sum(col_widths)
    row_h = 340.0
    headers = ("STT", "TEN PHONG", "D x R x C (mm)", "TUONG", "DT (m2)")

    cad.add_text(
        "BANG THONG KE PHONG",
        position=(ox, oy + 140.0),
        height=175.0,
        layer="KT-HT-TEXT",
    )

    n_rows = len(rooms) + 2  # header + rooms + total
    table_h = n_rows * row_h
    cad.add_rectangle((ox, oy - table_h), total_w, table_h, layer="KT-HT-TUONG")

    # Vertical column dividers
    cur_x = ox
    for w in col_widths[:-1]:
        cur_x += w
        cad.add_line((cur_x, oy), (cur_x, oy - table_h), layer="KT-HT-TUONG")

    # Horizontal row dividers
    for i in range(1, n_rows):
        y = oy - i * row_h
        cad.add_line((ox, y), (ox + total_w, y), layer="KT-HT-TUONG")

    # Header row text
    cx = ox
    for label, w in zip(headers, col_widths):
        cad.add_text(label, position=(cx + 60.0, oy - row_h + 100.0), height=120.0, layer="KT-HT-TEXT")
        cx += w

    total_area = 0.0
    for idx, r in enumerate(rooms, start=1):
        ry = oy - (idx + 1) * row_h
        total_area += r.area_m2
        cells = (
            str(idx),
            r.name.upper(),
            f"{int(r.length_mm)}x{int(r.width_mm)}x{int(r.height_mm)}",
            f"{int(r.wall_mm)}",
            f"{r.area_m2:.2f}",
        )
        cx = ox
        for text, w in zip(cells, col_widths):
            cad.add_text(text, position=(cx + 60.0, ry + 100.0), height=115.0, layer="KT-HT-TEXT")
            cx += w

    # Total summary row
    ty = oy - n_rows * row_h
    cad.add_text(
        f"TONG CONG ({len(rooms)} phong)",
        position=(ox + col_widths[0] + 60.0, ty + 100.0),
        height=120.0,
        layer="KT-HT-TEXT",
    )
    cad.add_text(
        f"{total_area:.2f}",
        position=(ox + sum(col_widths[:-1]) + 60.0, ty + 100.0),
        height=120.0,
        layer="KT-HT-TEXT",
    )


def draw_plot_boundary(
    cad: CadAdapter,
    plot: PlotInfo,
    origin: Point2D = (0.0, 0.0),
) -> tuple[float, float, float, float]:
    """Draw rectangular land plot boundary (KT-HT-RANHDAT), outer dims, and density summary."""
    ox, oy = float(origin[0]), float(origin[1])
    length = float(plot.length_mm)
    width = float(plot.width_mm)
    cad.add_rectangle((ox, oy), length, width, layer="KT-HT-RANHDAT")
    cad.add_dim_aligned(
        (ox, oy),
        (ox + length, oy),
        (ox + length / 2.0, oy - 1150.0),
        layer="KT-HT-DIM",
    )
    cad.add_dim_aligned(
        (ox, oy),
        (ox, oy + width),
        (ox - 1150.0, oy + width / 2.0),
        layer="KT-HT-DIM",
    )
    front_sb = max(0.0, float(plot.front_setback_mm or 0.0))
    rear_sb = max(0.0, float(plot.rear_setback_mm or 0.0))
    edge = (plot.frontage_edge or "BOTTOM").strip().upper()
    if edge not in {"BOTTOM", "TOP", "LEFT", "RIGHT"}:
        edge = "BOTTOM"

    # Frontage indicator text outside the chosen edge
    edge_vi = {"BOTTOM": "DUOI", "TOP": "TREN", "LEFT": "TRAI", "RIGHT": "PHAI"}[edge]
    if edge == "BOTTOM":
        f_pos = (ox + length / 2.0 - 900.0, oy - 520.0)
    elif edge == "TOP":
        f_pos = (ox + length / 2.0 - 900.0, oy + width + 520.0)
    elif edge == "LEFT":
        f_pos = (ox - 950.0, oy + width / 2.0)
    else:
        f_pos = (ox + length + 180.0, oy + width / 2.0)
    cad.add_text(f"MAT TIEN ({edge_vi})", position=f_pos, height=160.0, layer="KT-HT-RANHDAT")

    # Setback (chỉ giới lùi xây dựng) rectangle when front/rear setback > 0
    if front_sb > 0 or rear_sb > 0:
        inner = compute_buildable_rect(plot, origin=(ox, oy))
        if inner is not None:
            bx1, by1, bx2, by2 = inner
            cad.add_rectangle((bx1, by1), bx2 - bx1, by2 - by1, layer="KT-HT-RANHDAT")
            sb_parts: list[str] = []
            if front_sb > 0:
                sb_parts.append(f"Truoc {front_sb / 1000.0:g}m")
            if rear_sb > 0:
                sb_parts.append(f"Sau {rear_sb / 1000.0:g}m")
            cad.add_text(
                f"CHI GIOI LUI ({', '.join(sb_parts)})",
                position=(bx1 + 120.0, by1 + 120.0),
                height=140.0,
                layer="KT-HT-RANHDAT",
            )

    parts = [f"RANH DAT: {length / 1000.0:.2f}m x {width / 1000.0:.2f}m = {plot.area_m2:.1f} m2"]
    if plot.target_build_m2 > 0:
        qcvn_mark = "OK" if plot.is_coverage_valid else f"VUOT QCVN {plot.max_coverage_pct:.0f}%"
        parts.append(f"XD: {plot.target_build_m2:.1f} m2 ({plot.coverage_pct:.1f}% - {qcvn_mark})")
        parts.append(f"San: {plot.yard_m2:.1f} m2")
    else:
        parts.append(f"Max QCVN: {plot.max_build_m2:.1f} m2 ({plot.max_coverage_pct:.0f}%)")
    if front_sb > 0 or rear_sb > 0:
        parts.append(f"Lui: T{front_sb / 1000.0:g}m/S{rear_sb / 1000.0:g}m")
    if plot.floors > 1:
        floor_txt = f"{plot.floors} tang"
        if plot.total_floor_m2 > 0:
            floor_txt += f" (Tong san: {plot.total_floor_m2:.1f} m2)"
        parts.append(floor_txt)
    cad.add_text(
        " | ".join(parts),
        position=(ox, oy + width + 220.0),
        height=200.0,
        layer="KT-HT-RANHDAT",
    )
    return (ox, oy, ox + length, oy + width)


def draw_survey_floorplan(
    cad: CadAdapter,
    rooms: list[RoomMeasurement],
    origin: Point2D = (0.0, 0.0),
    project_name: str = "",
    client_name: str = "",
    plot: PlotInfo | None = None,
) -> ActionResult:
    """Draw connected 2D rooms with thick walls (110/220), symbols, tags, dims, and optional land plot."""
    if not cad.is_connected():
        return ActionResult(
            ok=False,
            message="Chưa kết nối AutoCAD. Hãy mở bản vẽ và bấm 'Kết nối' trên thanh trên cùng.",
        )
    valid_rooms = [r for r in rooms if r.length_mm > 0 and r.width_mm > 0]
    has_plot = plot is not None and plot.is_set
    if not valid_rooms and not has_plot:
        return ActionResult(
            ok=False,
            message="Chưa có thông số phòng hoặc ranh đất hợp lệ. Hãy thêm phòng hoặc nhập khu đất / Đọc Sổ đỏ.",
        )

    for layer_name, color_idx in SURVEY_LAYERS:
        cad.ensure_layer(layer_name, color_index=color_idx, set_active=False)

    # Plot-only mode: draw Sổ đỏ boundary right away before room layout exists
    if has_plot and not valid_rooms:
        assert plot is not None
        draw_plot_boundary(cad, plot, origin=origin)
        title_parts = ["MAT BANG RANH DAT"]
        if project_name.strip():
            title_parts.append(project_name.strip().upper())
        if client_name.strip():
            title_parts.append(f"KH: {client_name.strip()}")
        title_parts.append(f"DT dat: {plot.area_m2:.1f} m2")
        cad.add_text(
            " — ".join(title_parts),
            position=(float(origin[0]), float(origin[1]) + float(plot.width_mm) + 540.0),
            height=240.0,
            layer="KT-HT-TEXT",
        )
        return ActionResult(
            ok=True,
            message=(
                f"Đã dựng ranh đất {plot.length_mm / 1000.0:.2f}m × {plot.width_mm / 1000.0:.2f}m "
                f"({plot.area_m2:.1f} m²) trên KT-HT-RANHDAT."
            ),
            data={
                "room_count": 0,
                "symbol_count": 0,
                "total_area_m2": 0.0,
                "plot_drawn": True,
                "plot_area_m2": plot.area_m2,
                "coverage_pct": plot.coverage_pct,
                "schedule_table_added": False,
            },
        )

    placed = compute_room_positions(valid_rooms, origin=origin)
    total_area = 0.0
    symbol_count = 0
    door_idx = 0
    win_idx = 0

    for room, cur_x, cur_y in placed:
        length = float(room.length_mm)
        width = float(room.width_mm)
        wall = max(50.0, float(room.wall_mm))
        total_area += room.area_m2

        # Inner clear room boundary + outer thick wall face
        cad.add_rectangle(
            corner1=(cur_x, cur_y),
            width=length,
            height=width,
            layer="KT-HT-TUONG",
        )
        cad.add_rectangle(
            corner1=(cur_x - wall, cur_y - wall),
            width=length + wall * 2.0,
            height=width + wall * 2.0,
            layer="KT-HT-TUONG",
        )

        # Schematic openings/shaft symbols inferred from Vietnamese room note
        openings = detect_openings(room.note)
        if "door" in openings:
            door_idx += 1
            d_code, d_size, d_parsed_w = parse_opening_tag(room.note, "door", fallback_idx=door_idx)
            edge = (room.door_edge or "BOTTOM").upper()
            max_span = (width if edge in ("LEFT", "RIGHT") else length) * 0.65
            d_w = min(d_parsed_w or min(900.0, max_span), max_span)
            if edge == "TOP":
                hx, hy = cur_x + min(300.0, length * 0.1), cur_y + width
                cad.add_line((hx, hy), (hx, hy - d_w), layer="KT-HT-CUA")
                angles = (0.0, -22.5, -45.0, -67.5, -90.0)
                tag_pos = (hx + d_w * 0.5, hy - d_w * 0.55)
            elif edge == "LEFT":
                hx, hy = cur_x, cur_y + min(300.0, width * 0.1)
                cad.add_line((hx, hy), (hx + d_w, hy), layer="KT-HT-CUA")
                angles = (0.0, 22.5, 45.0, 67.5, 90.0)
                tag_pos = (hx + d_w * 0.55, hy + d_w * 0.5)
            elif edge == "RIGHT":
                hx, hy = cur_x + length, cur_y + min(300.0, width * 0.1)
                cad.add_line((hx, hy), (hx - d_w, hy), layer="KT-HT-CUA")
                angles = (90.0, 112.5, 135.0, 157.5, 180.0)
                tag_pos = (hx - d_w * 0.55, hy + d_w * 0.5)
            else:  # BOTTOM
                hx, hy = cur_x + min(300.0, length * 0.1), cur_y
                cad.add_line((hx, hy), (hx, hy + d_w), layer="KT-HT-CUA")
                angles = (0.0, 22.5, 45.0, 67.5, 90.0)
                tag_pos = (hx + d_w * 0.5, hy + d_w * 0.55)
            arc_pts = [
                (
                    round(hx + d_w * math.cos(math.radians(deg)), 1),
                    round(hy + d_w * math.sin(math.radians(deg)), 1),
                )
                for deg in angles
            ]
            cad.add_polyline(arc_pts, closed=False, layer="KT-HT-CUA")
            _draw_opening_tag(cad, tag_pos, d_code, d_size)
            symbol_count += 1

        if "window" in openings:
            win_idx += 1
            w_code, w_size, w_parsed_w = parse_opening_tag(room.note, "window", fallback_idx=win_idx)
            edge = (room.window_edge or "TOP").upper()
            if edge in ("LEFT", "RIGHT"):
                w_len = min(w_parsed_w or min(1400.0, width * 0.45), width * 0.8)
                wy0 = cur_y + (width - w_len) / 2.0
                wx = (cur_x - wall / 2.0) if edge == "LEFT" else (cur_x + length + wall / 2.0)
                cad.add_line((wx - 25.0, wy0), (wx - 25.0, wy0 + w_len), layer="KT-HT-CUA")
                cad.add_line((wx + 25.0, wy0), (wx + 25.0, wy0 + w_len), layer="KT-HT-CUA")
                w_tag_pos = (wx + (-220.0 if edge == "LEFT" else 220.0), wy0 + w_len / 2.0)
            else:
                w_len = min(w_parsed_w or min(1400.0, length * 0.45), length * 0.8)
                wx0 = cur_x + (length - w_len) / 2.0
                wy = (cur_y - wall / 2.0) if edge == "BOTTOM" else (cur_y + width + wall / 2.0)
                cad.add_line((wx0, wy - 25.0), (wx0 + w_len, wy - 25.0), layer="KT-HT-CUA")
                cad.add_line((wx0, wy + 25.0), (wx0 + w_len, wy + 25.0), layer="KT-HT-CUA")
                w_tag_pos = (wx0 + w_len / 2.0, wy + (-220.0 if edge == "BOTTOM" else 220.0))
            _draw_opening_tag(cad, w_tag_pos, w_code, w_size)
            symbol_count += 1

        custom_sizes = parse_symbol_sizes(room.note)

        if "shaft" in openings:
            raw_sw, raw_sh = custom_sizes.get("shaft", (350.0, 350.0))
            s_w = min(raw_sw, length * 0.4)
            s_h = min(raw_sh, width * 0.4)
            sx = cur_x + length - s_w
            sy = cur_y + width - s_h
            cad.add_rectangle((sx, sy), s_w, s_h, layer="KT-HT-TUONG")
            cad.add_line((sx, sy), (sx + s_w, sy + s_h), layer="KT-HT-TUONG")
            cad.add_line((sx, sy + s_h), (sx + s_w, sy), layer="KT-HT-TUONG")
            symbol_count += 1

        if "column" in openings:
            raw_cw, raw_ch = custom_sizes.get("column", (220.0, 220.0))
            c_w = min(raw_cw, length * 0.35)
            c_h = min(raw_ch, width * 0.35)
            col_x = cur_x
            col_y = cur_y + width - c_h
            cad.add_rectangle((col_x, col_y), c_w, c_h, layer="KT-HT-KETCAU")
            cad.add_line((col_x, col_y), (col_x + c_w, col_y + c_h), layer="KT-HT-KETCAU")
            cad.add_line((col_x, col_y + c_h), (col_x + c_w, col_y), layer="KT-HT-KETCAU")
            col_label = f"COT {int(raw_cw)}x{int(raw_ch)}" if "column" in custom_sizes else "COT"
            cad.add_text(
                col_label,
                position=(col_x + c_w + 40.0, col_y + c_h * 0.25),
                height=100.0,
                layer="KT-HT-TEXT",
            )
            symbol_count += 1

        if "beam" in openings:
            raw_bw, raw_bh = custom_sizes.get("beam", (220.0, 220.0))
            b_w = min(raw_bw, width * 0.25)
            by0 = cur_y + (width - b_w) / 2.0
            by1 = by0 + b_w
            cad.add_line((cur_x, by0), (cur_x + length, by0), layer="KT-HT-KETCAU")
            cad.add_line((cur_x, by1), (cur_x + length, by1), layer="KT-HT-KETCAU")
            beam_label = f"DAM {int(raw_bw)}x{int(raw_bh)}" if "beam" in custom_sizes else "DAM"
            cad.add_text(
                beam_label,
                position=(cur_x + length * 0.65, by1 + 40.0),
                height=100.0,
                layer="KT-HT-TEXT",
            )
            beam_elev_m = parse_beam_elevation_m(room.note, room.height_mm)
            _draw_elevation_symbol(
                cad,
                (cur_x + length * 0.32, by0 + b_w / 2.0),
                f"cos.d +{beam_elev_m:.3f}",
            )
            symbol_count += 1

        # Existing MEP drain points (rain, sink, washer, floor drain) for HVAC condensate routing
        mep_defs = (
            ("drain_rain", "THOAT MUA", 0.18, 0.86),
            ("drain_sink", "THOAT BON RUA", 0.50, 0.86),
            ("drain_washer", "THOAT MAY GIAT", 0.82, 0.86),
            ("floor_drain", "THOAT SAN", 0.82, 0.16),
        )
        for key, label, fx, fy in mep_defs:
            if key in openings:
                mx = cur_x + length * fx
                my = cur_y + width * fy
                mr = 65.0
                cad.add_rectangle((mx - mr, my - mr), mr * 2.0, mr * 2.0, layer="KT-HT-MEP")
                cad.add_line((mx - mr, my - mr), (mx + mr, my + mr), layer="KT-HT-MEP")
                cad.add_line((mx - mr, my + mr), (mx + mr, my - mr), layer="KT-HT-MEP")
                cad.add_text(label, position=(mx + mr + 35.0, my - 35.0), height=85.0, layer="KT-HT-MEP")
                symbol_count += 1

        # Room tag (name, area, ceiling height, cos.t symbol, note)
        cx = cur_x + length * 0.12
        cy = cur_y + width * 0.54
        cad.add_text(
            f"{room.name.upper()} ({room.area_m2:.1f} m2 | H={room.height_mm / 1000.0:.2f}m)",
            position=(cx, cy),
            height=170.0,
            layer="KT-HT-TEXT",
        )
        _draw_elevation_symbol(
            cad,
            (cur_x + length * 0.18, cur_y + width * 0.74),
            f"cos.t +{room.height_mm / 1000.0:.3f}",
        )
        if room.note:
            cad.add_text(
                f"Ghi chu: {room.note}",
                position=(cx, cy - 250.0),
                height=125.0,
                layer="KT-HT-TEXT",
            )

        # Length & width aligned dimensions offset cleanly outside outer wall
        cad.add_dim_aligned(
            (cur_x, cur_y - wall),
            (cur_x + length, cur_y - wall),
            (cur_x + length / 2.0, cur_y - wall - 350.0),
            layer="KT-HT-DIM",
        )
        cad.add_dim_aligned(
            (cur_x - wall, cur_y),
            (cur_x - wall, cur_y + width),
            (cur_x - wall - 350.0, cur_y + width / 2.0),
            layer="KT-HT-DIM",
        )

    # Full outer bounding box for overall DIMs and CAD title header
    min_x = min(px - max(50.0, float(r.wall_mm)) for r, px, _ in placed)
    min_y = min(py - max(50.0, float(r.wall_mm)) for r, _, py in placed)
    max_x = max(px + float(r.length_mm) + max(50.0, float(r.wall_mm)) for r, px, _ in placed)
    max_y = max(py + float(r.width_mm) + max(50.0, float(r.wall_mm)) for r, _, py in placed)
    overall_length = round(max_x - min_x, 1)
    overall_width = round(max_y - min_y, 1)
    overall_dims_added = len(valid_rooms) >= 2

    if overall_dims_added:
        cad.add_dim_aligned(
            (min_x, min_y),
            (max_x, min_y),
            ((min_x + max_x) / 2.0, min_y - 750.0),
            layer="KT-HT-DIM",
        )
        cad.add_dim_aligned(
            (min_x, min_y),
            (min_x, max_y),
            (min_x - 750.0, (min_y + max_y) / 2.0),
            layer="KT-HT-DIM",
        )

    plot_drawn = False
    plot_area_m2 = 0.0
    coverage_pct = 0.0
    title_x = min_x
    title_y = max_y + 420.0
    table_x = max_x + 900.0
    table_y = max_y

    if has_plot and plot is not None:
        has_explicit_coords = any(r.x_mm is not None and r.y_mm is not None for r in valid_rooms)
        if has_explicit_coords:
            plot_ox, plot_oy = float(origin[0]), float(origin[1])
        else:
            plot_ox = min_x - float(plot.front_setback_mm)
            plot_oy = min_y - float(plot.rear_setback_mm)
        _, _, px1, py1 = draw_plot_boundary(cad, plot, origin=(plot_ox, plot_oy))
        plot_drawn = True
        plot_area_m2 = plot.area_m2
        coverage_pct = plot.coverage_pct
        title_x = min(min_x, plot_ox)
        title_y = max(max_y, py1) + 540.0
        table_x = max(max_x, px1) + 900.0
        table_y = max(max_y, py1)

    title_parts = ["MAT BANG HIEN TRANG"]
    if project_name.strip():
        title_parts.append(project_name.strip().upper())
    if client_name.strip():
        title_parts.append(f"KH: {client_name.strip()}")
    title_parts.append(f"{len(valid_rooms)} phong | Tong: {total_area:.1f} m2")
    if plot_drawn:
        title_parts.append(f"Dat: {plot_area_m2:.1f} m2")
    cad.add_text(
        " — ".join(title_parts),
        position=(title_x, title_y),
        height=240.0,
        layer="KT-HT-TEXT",
    )

    draw_room_schedule_table(cad, valid_rooms, origin=(table_x, table_y))
    table_h = (len(valid_rooms) + 2) * 340.0
    draw_survey_title_block(
        cad,
        origin=(table_x, table_y - table_h - 450.0),
        project_name=project_name,
        client_name=client_name,
        total_area_m2=total_area,
    )
    cad.add_text(
        "GHI CHU: Tuong hien trang son hoan thien | Tran phang | Kiem tra cos.t, cos.d & MEP truoc thi cong.",
        position=(min_x, min_y - 1250.0),
        height=130.0,
        layer="KT-HT-TEXT",
    )

    extras: list[str] = []
    if plot_drawn:
        extras.append("ranh đất")
    if overall_dims_added:
        extras.append("DIM tổng")
    extras.append("bảng thống kê & khung tên")
    dim_note = ", kèm " + " & ".join(extras)
    return ActionResult(
        ok=True,
        message=(
            f"Đã dựng mặt bằng hiện trạng ghép tường dày ({len(valid_rooms)} phòng, "
            f"{symbol_count} ký hiệu cửa/hộp KT/cột/dầm{dim_note}, tổng {total_area:.1f} m²) "
            "trên KT-HT-RANHDAT / KT-HT-TUONG / KT-HT-CUA / KT-HT-KETCAU / KT-HT-MEP / KT-HT-TEXT / KT-HT-DIM."
        ),
        data={
            "room_count": len(valid_rooms),
            "symbol_count": symbol_count,
            "total_area_m2": round(total_area, 2),
            "overall_dims_added": overall_dims_added,
            "overall_length_mm": overall_length,
            "overall_width_mm": overall_width,
            "schedule_table_added": True,
            "title_block_added": True,
            "plot_drawn": plot_drawn,
            "plot_area_m2": plot_area_m2,
            "coverage_pct": coverage_pct,
        },
    )
