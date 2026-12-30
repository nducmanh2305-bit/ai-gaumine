"""Draw existing-condition (survey) 2D room floor plan straight into AutoCAD."""

from __future__ import annotations

from app.cad_bridge.base import ActionResult, CadAdapter, Point2D

from .models import RoomMeasurement


SURVEY_LAYERS: tuple[tuple[str, int], ...] = (
    ("KT-HT-TUONG", 7),
    ("KT-HT-TEXT", 2),
    ("KT-HT-DIM", 8),
)


def draw_survey_floorplan(
    cad: CadAdapter,
    rooms: list[RoomMeasurement],
    origin: Point2D = (0.0, 0.0),
    gap_mm: float = 800.0,
) -> ActionResult:
    """Generate clean 2D room outlines, labels (area + height + notes), and dims."""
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

    cur_x, cur_y = float(origin[0]), float(origin[1])
    total_area = 0.0
    for room in valid_rooms:
        length = float(room.length_mm)
        width = float(room.width_mm)
        total_area += room.area_m2

        cad.add_rectangle(
            corner1=(cur_x, cur_y),
            width=length,
            height=width,
            layer="KT-HT-TUONG",
        )

        cx = cur_x + length * 0.15
        cy = cur_y + width * 0.52
        cad.add_text(
            f"{room.name.upper()} ({room.area_m2:.1f} m2 | H={room.height_mm / 1000.0:.2f}m)",
            position=(cx, cy),
            height=180.0,
            layer="KT-HT-TEXT",
        )
        if room.note:
            cad.add_text(
                f"Ghi chu: {room.note}",
                position=(cx, cy - 260.0),
                height=130.0,
                layer="KT-HT-TEXT",
            )

        # Length & width aligned dimensions
        cad.add_dim_aligned(
            (cur_x, cur_y),
            (cur_x + length, cur_y),
            (cur_x + length / 2.0, cur_y - 350.0),
            layer="KT-HT-DIM",
        )
        cad.add_dim_aligned(
            (cur_x, cur_y),
            (cur_x, cur_y + width),
            (cur_x - 350.0, cur_y + width / 2.0),
            layer="KT-HT-DIM",
        )

        cur_x += length + gap_mm

    return ActionResult(
        ok=True,
        message=(
            f"Đã dựng mặt bằng hiện trạng ({len(valid_rooms)} phòng, tổng {total_area:.1f} m²) "
            "trên layer KT-HT-TUONG / KT-HT-TEXT / KT-HT-DIM."
        ),
        data={"room_count": len(valid_rooms), "total_area_m2": round(total_area, 2)},
    )
