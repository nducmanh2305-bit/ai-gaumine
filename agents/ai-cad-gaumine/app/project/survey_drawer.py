"""Draw adjacent existing-condition (survey) 2D rooms with thick walls and symbols."""

from __future__ import annotations

import math

from app.cad_bridge.base import ActionResult, CadAdapter, Point2D

from .models import RoomMeasurement


SURVEY_LAYERS: tuple[tuple[str, int], ...] = (
    ("KT-HT-TUONG", 7),
    ("KT-HT-CUA", 4),
    ("KT-HT-KETCAU", 6),
    ("KT-HT-TEXT", 2),
    ("KT-HT-DIM", 8),
)


def compute_room_positions(
    rooms: list[RoomMeasurement], origin: Point2D = (0.0, 0.0)
) -> list[tuple[RoomMeasurement, float, float]]:
    """Compute lower-left inner corners so adjacent rooms share their separating wall."""
    placed: list[tuple[RoomMeasurement, float, float]] = []
    if not rooms:
        return placed

    prev_r, prev_x, prev_y = rooms[0], float(origin[0]), float(origin[1])
    placed.append((prev_r, prev_x, prev_y))

    for room in rooms[1:]:
        wall = max(float(room.wall_mm), float(prev_r.wall_mm))
        direction = (room.attach_dir or "RIGHT").upper()
        if direction == "LEFT":
            rx = prev_x - wall - float(room.length_mm)
            ry = prev_y
        elif direction == "TOP":
            rx = prev_x
            ry = prev_y + float(prev_r.width_mm) + wall
        elif direction == "BOTTOM":
            rx = prev_x
            ry = prev_y - wall - float(room.width_mm)
        else:  # RIGHT (default)
            rx = prev_x + float(prev_r.length_mm) + wall
            ry = prev_y
        placed.append((room, rx, ry))
        prev_r, prev_x, prev_y = room, rx, ry

    return placed


def detect_openings(note: str) -> set[str]:
    """Detect schematic architectural symbols requested in a room's Vietnamese note."""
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
    if any(k in low for k in ("dầm", "dam", "đà", "beam")):
        found.add("beam")
    return found


def draw_survey_floorplan(
    cad: CadAdapter,
    rooms: list[RoomMeasurement],
    origin: Point2D = (0.0, 0.0),
    project_name: str = "",
    client_name: str = "",
) -> ActionResult:
    """Draw connected 2D rooms with thick walls (110/220), symbols, tags, and dims."""
    if not cad.is_connected():
        return ActionResult(
            ok=False,
            message="Chưa kết nối AutoCAD. Hãy mở bản vẽ và bấm 'Kết nối AutoCAD đang mở' ở tab 4. Hồ sơ CAD.",
        )
    valid_rooms = [r for r in rooms if r.length_mm > 0 and r.width_mm > 0]
    if not valid_rooms:
        return ActionResult(
            ok=False,
            message="Chưa có thông số phòng hợp lệ. Hãy thêm ít nhất 1 phòng (Dài > 0, Rộng > 0).",
        )

    for layer_name, color_idx in SURVEY_LAYERS:
        cad.ensure_layer(layer_name, color_index=color_idx, set_active=False)

    placed = compute_room_positions(valid_rooms, origin=origin)
    total_area = 0.0
    symbol_count = 0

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
            edge = (room.door_edge or "BOTTOM").upper()
            d_w = min(900.0, (width if edge in ("LEFT", "RIGHT") else length) * 0.35)
            if edge == "TOP":
                hx, hy = cur_x + min(300.0, length * 0.1), cur_y + width
                cad.add_line((hx, hy), (hx, hy - d_w), layer="KT-HT-CUA")
                angles = (0.0, -22.5, -45.0, -67.5, -90.0)
            elif edge == "LEFT":
                hx, hy = cur_x, cur_y + min(300.0, width * 0.1)
                cad.add_line((hx, hy), (hx + d_w, hy), layer="KT-HT-CUA")
                angles = (0.0, 22.5, 45.0, 67.5, 90.0)
            elif edge == "RIGHT":
                hx, hy = cur_x + length, cur_y + min(300.0, width * 0.1)
                cad.add_line((hx, hy), (hx - d_w, hy), layer="KT-HT-CUA")
                angles = (90.0, 112.5, 135.0, 157.5, 180.0)
            else:  # BOTTOM
                hx, hy = cur_x + min(300.0, length * 0.1), cur_y
                cad.add_line((hx, hy), (hx, hy + d_w), layer="KT-HT-CUA")
                angles = (0.0, 22.5, 45.0, 67.5, 90.0)
            arc_pts = [
                (
                    round(hx + d_w * math.cos(math.radians(deg)), 1),
                    round(hy + d_w * math.sin(math.radians(deg)), 1),
                )
                for deg in angles
            ]
            cad.add_polyline(arc_pts, closed=False, layer="KT-HT-CUA")
            symbol_count += 1

        if "window" in openings:
            edge = (room.window_edge or "TOP").upper()
            if edge in ("LEFT", "RIGHT"):
                w_len = min(1400.0, width * 0.45)
                wy0 = cur_y + (width - w_len) / 2.0
                wx = (cur_x - wall / 2.0) if edge == "LEFT" else (cur_x + length + wall / 2.0)
                cad.add_line((wx - 25.0, wy0), (wx - 25.0, wy0 + w_len), layer="KT-HT-CUA")
                cad.add_line((wx + 25.0, wy0), (wx + 25.0, wy0 + w_len), layer="KT-HT-CUA")
            else:
                w_len = min(1400.0, length * 0.45)
                wx0 = cur_x + (length - w_len) / 2.0
                wy = (cur_y - wall / 2.0) if edge == "BOTTOM" else (cur_y + width + wall / 2.0)
                cad.add_line((wx0, wy - 25.0), (wx0 + w_len, wy - 25.0), layer="KT-HT-CUA")
                cad.add_line((wx0, wy + 25.0), (wx0 + w_len, wy + 25.0), layer="KT-HT-CUA")
            symbol_count += 1

        if "shaft" in openings:
            s_sz = min(350.0, length * 0.15, width * 0.15)
            sx = cur_x + length - s_sz
            sy = cur_y + width - s_sz
            cad.add_rectangle((sx, sy), s_sz, s_sz, layer="KT-HT-TUONG")
            cad.add_line((sx, sy), (sx + s_sz, sy + s_sz), layer="KT-HT-TUONG")
            cad.add_line((sx, sy + s_sz), (sx + s_sz, sy), layer="KT-HT-TUONG")
            symbol_count += 1

        if "column" in openings:
            c_sz = min(220.0, length * 0.12, width * 0.12)
            col_x = cur_x
            col_y = cur_y + width - c_sz
            cad.add_rectangle((col_x, col_y), c_sz, c_sz, layer="KT-HT-KETCAU")
            cad.add_line((col_x, col_y), (col_x + c_sz, col_y + c_sz), layer="KT-HT-KETCAU")
            cad.add_line((col_x, col_y + c_sz), (col_x + c_sz, col_y), layer="KT-HT-KETCAU")
            cad.add_text(
                "COT",
                position=(col_x + c_sz + 40.0, col_y + c_sz * 0.25),
                height=100.0,
                layer="KT-HT-TEXT",
            )
            symbol_count += 1

        if "beam" in openings:
            b_w = min(220.0, width * 0.1)
            by0 = cur_y + (width - b_w) / 2.0
            by1 = by0 + b_w
            cad.add_line((cur_x, by0), (cur_x + length, by0), layer="KT-HT-KETCAU")
            cad.add_line((cur_x, by1), (cur_x + length, by1), layer="KT-HT-KETCAU")
            cad.add_text(
                "DAM",
                position=(cur_x + length * 0.72, by1 + 40.0),
                height=100.0,
                layer="KT-HT-TEXT",
            )
            symbol_count += 1

        # Room tag (name, area, ceiling height, note)
        cx = cur_x + length * 0.12
        cy = cur_y + width * 0.54
        cad.add_text(
            f"{room.name.upper()} ({room.area_m2:.1f} m2 | H={room.height_mm / 1000.0:.2f}m)",
            position=(cx, cy),
            height=170.0,
            layer="KT-HT-TEXT",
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

    title_parts = ["MAT BANG HIEN TRANG"]
    if project_name.strip():
        title_parts.append(project_name.strip().upper())
    if client_name.strip():
        title_parts.append(f"KH: {client_name.strip()}")
    title_parts.append(f"{len(valid_rooms)} phong | Tong: {total_area:.1f} m2")
    cad.add_text(
        " — ".join(title_parts),
        position=(min_x, max_y + 420.0),
        height=240.0,
        layer="KT-HT-TEXT",
    )

    dim_note = ", kèm DIM tổng" if overall_dims_added else ""
    return ActionResult(
        ok=True,
        message=(
            f"Đã dựng mặt bằng hiện trạng ghép tường dày ({len(valid_rooms)} phòng, "
            f"{symbol_count} ký hiệu cửa/hộp KT/cột/dầm{dim_note}, tổng {total_area:.1f} m²) "
            "trên KT-HT-TUONG / KT-HT-CUA / KT-HT-KETCAU / KT-HT-TEXT / KT-HT-DIM."
        ),
        data={
            "room_count": len(valid_rooms),
            "symbol_count": symbol_count,
            "total_area_m2": round(total_area, 2),
            "overall_dims_added": overall_dims_added,
            "overall_length_mm": overall_length,
            "overall_width_mm": overall_width,
        },
    )
