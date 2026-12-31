"""Multi-sheet Excel (.xlsx) BOQ exporter with unitless (INSUNITS=0) guard."""

from __future__ import annotations

from pathlib import Path
from typing import Iterable

from app.cad_bridge.base import ActionResult, BlockCount, CadAdapter, LengthSummary

from .models import RoomMeasurement


def _unknown_units_result(detail: str = "") -> ActionResult:
    extra = f" ({detail})" if detail else ""
    return ActionResult(
        ok=False,
        message=(
            f"Không thể xuất BOQ: Bản vẽ đang có đơn vị INSUNITS=0 (Unitless){extra}. "
            "Hãy mở AutoCAD, gõ lệnh UNITS (hoặc -DWGUNITS) để đặt đơn vị rõ ràng (mm hoặc m) rồi xuất lại."
        ),
        data={"unit_status": "UNKNOWN"},
    )


def _style_header_row(ws: object, row_idx: int, col_count: int) -> None:
    from openpyxl.styles import Alignment, Font, PatternFill

    header_fill = PatternFill(start_color="1E3A5F", end_color="1E3A5F", fill_type="solid")
    header_font = Font(bold=True, color="FFFFFF")
    for col in range(1, col_count + 1):
        cell = ws.cell(row=row_idx, column=col)  # type: ignore[attr-defined]
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center")


def _autofit_columns(ws: object, min_width: int = 10, max_width: int = 44) -> None:
    for col in ws.columns:  # type: ignore[attr-defined]
        max_len = 0
        col_letter = col[0].column_letter
        for cell in col:
            val = "" if cell.value is None else str(cell.value)
            max_len = max(max_len, len(val))
        ws.column_dimensions[col_letter].width = max(min_width, min(max_len + 4, max_width))  # type: ignore[attr-defined]


def export_boq_xlsx(
    cad: CadAdapter,
    rooms: Iterable[RoomMeasurement],
    out_path: Path | str,
    project_name: str = "",
    unit_status: str = "",
) -> ActionResult:
    """Export room areas, CAD block counts, and layer lengths to a 3-sheet .xlsx BOQ.

    Blocks export immediately when `unit_status == "UNKNOWN"` (INSUNITS=0 / Unitless).
    """
    state = cad.get_drawing_state()
    effective_unit_status = (unit_status or getattr(state, "unit_status", "") or "").strip().upper()
    if effective_unit_status == "UNKNOWN":
        return _unknown_units_result()

    try:
        blocks: list[BlockCount] = cad.count_blocks()
        lengths: list[LengthSummary] = cad.sum_lengths_by_layer()
    except Exception as exc:  # noqa: BLE001
        if type(exc).__name__ == "UnitUnknownError":
            return _unknown_units_result(str(exc))
        return ActionResult(
            ok=False,
            message=f"Không thể đọc dữ liệu CAD để xuất BOQ: {exc}",
        )

    room_list = list(rooms)
    title_label = project_name.strip() or state.drawing_name or "Dự án"

    from openpyxl import Workbook
    from openpyxl.styles import Font

    wb = Workbook()

    # Sheet 1: Tong_Hop_Phong
    ws_rooms = wb.active
    assert ws_rooms is not None
    ws_rooms.title = "Tong_Hop_Phong"
    ws_rooms.append([f"BẢNG TỔNG HỢP PHÒNG — {title_label}"])
    ws_rooms["A1"].font = Font(bold=True, size=12)
    ws_rooms.append(
        [
            f"Bản vẽ: {state.drawing_name or '(Chưa kết nối CAD)'} | "
            f"Đơn vị: {effective_unit_status or 'KNOWN'}"
        ]
    )
    ws_rooms.append(["STT", "Tên phòng", "Dài (mm)", "Rộng (mm)", "Cao (mm)", "Diện tích (m²)", "Ghi chú"])
    _style_header_row(ws_rooms, 3, 7)

    total_area_m2 = 0.0
    for idx, room in enumerate(room_list, start=1):
        area = room.area_m2
        total_area_m2 += area
        ws_rooms.append(
            [
                idx,
                room.name,
                room.length_mm,
                room.width_mm,
                room.height_mm,
                area,
                room.note,
            ]
        )
    ws_rooms.append(["", "TỔNG CỘNG", "", "", "", round(total_area_m2, 2), f"{len(room_list)} phòng"])
    for c in range(1, 8):
        ws_rooms.cell(row=ws_rooms.max_row, column=c).font = Font(bold=True)
    _autofit_columns(ws_rooms)

    # Sheet 2: Block_Thiet_Bi
    ws_blocks = wb.create_sheet(title="Block_Thiet_Bi")
    ws_blocks.append([f"THỐNG KÊ BLOCK THIẾT BỊ — {title_label}"])
    ws_blocks["A1"].font = Font(bold=True, size=12)
    ws_blocks.append(["STT", "Tên Block", "Số lượng"])
    _style_header_row(ws_blocks, 2, 3)

    total_blocks = 0
    for idx, blk in enumerate(blocks, start=1):
        total_blocks += blk.count
        ws_blocks.append([idx, blk.name, blk.count])
    ws_blocks.append(["", "TỔNG CỘNG", total_blocks])
    for c in range(1, 4):
        ws_blocks.cell(row=ws_blocks.max_row, column=c).font = Font(bold=True)
    _autofit_columns(ws_blocks)

    # Sheet 3: Chieu_Dai_Layer
    ws_layers = wb.create_sheet(title="Chieu_Dai_Layer")
    ws_layers.append([f"THỐNG KÊ CHIỀU DÀI THEO LAYER — {title_label}"])
    ws_layers["A1"].font = Font(bold=True, size=12)
    ws_layers.append(["STT", "Layer", "Số đối tượng", "Tổng chiều dài (mm)", "Tổng chiều dài (m)"])
    _style_header_row(ws_layers, 2, 5)

    total_entities = 0
    total_length_mm = 0.0
    for idx, item in enumerate(lengths, start=1):
        total_entities += item.entity_count
        total_length_mm += item.total_length
        ws_layers.append(
            [
                idx,
                item.layer,
                item.entity_count,
                round(item.total_length, 2),
                round(item.total_length / 1000.0, 3),
            ]
        )
    ws_layers.append(
        [
            "",
            "TỔNG CỘNG",
            total_entities,
            round(total_length_mm, 2),
            round(total_length_mm / 1000.0, 3),
        ]
    )
    for c in range(1, 6):
        ws_layers.cell(row=ws_layers.max_row, column=c).font = Font(bold=True)
    _autofit_columns(ws_layers)

    target = Path(out_path)
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        wb.save(target)
    except OSError as exc:
        return ActionResult(
            ok=False,
            message=(
                f"Không thể lưu file BOQ '{target}': File có thể đang được mở trong Excel "
                f"hoặc bị khóa ({exc}). Hãy đóng file rồi thử lại."
            ),
            data={"path": str(target)},
        )

    return ActionResult(
        ok=True,
        message=f"Đã xuất BOQ Excel (3 sheet) thành công: {target}",
        data={
            "path": str(target),
            "sheets": ["Tong_Hop_Phong", "Block_Thiet_Bi", "Chieu_Dai_Layer"],
            "rooms": len(room_list),
            "blocks": len(blocks),
            "layers": len(lengths),
        },
    )
