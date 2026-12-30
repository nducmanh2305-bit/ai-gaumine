"""Vision-assisted parser for hand-drawn site-survey floorplan sketches."""

from __future__ import annotations

import base64
import io
import json
import re
from pathlib import Path
from typing import Any

from PIL import Image

from .models import ATTACH_DIRS, PlotInfo, RoomMeasurement


def encode_image_file_b64(image_path: Path | str, max_width: int = 1600) -> str:
    """Load, resize, and base64-encode a phone sketch photo for Vision AI."""
    with Image.open(image_path) as im:
        rgb = im.convert("RGB")
        if rgb.width > max_width:
            scale = max_width / float(rgb.width)
            rgb = rgb.resize((max_width, max(1, int(rgb.height * scale))), Image.Resampling.LANCZOS)
        buf = io.BytesIO()
        rgb.save(buf, format="JPEG", quality=85)
    return base64.b64encode(buf.getvalue()).decode("ascii")


def build_sketch_prompt() -> str:
    """Build a crisp Vietnamese prompt to extract room measurements from a hand sketch."""
    return (
        "Hãy đọc kỹ ảnh chụp PHÁC THẢO TAY mặt bằng hiện trạng này (KHÔNG chạy tool CAD, để actions=[]). "
        "Trích xuất danh sách từng phòng với kích thước (đổi sang đơn vị mm; nếu ghi 4.5m thì ghi 4500), "
        "chiều cao trần (mặc định 3000 nếu không ghi), độ dày tường (110 hoặc 220 mm), "
        "hướng ghép phòng tiếp theo so với phòng mốc (attach_dir: RIGHT / LEFT / TOP / BOTTOM, anchor_room: tên phòng mốc nếu ghép chữ L/T hoặc '' nếu nối tiếp), "
        "cạnh đặt cửa đi/cửa sổ (door_edge, window_edge: TOP / BOTTOM / LEFT / RIGHT), "
        "và ghi chú cửa đi, cửa sổ, cột, dầm, hộp kỹ thuật kèm kích thước nếu có (VD: 'cột 220x400', 'dầm 200x350', 'hkt 400x600').\n"
        "Trong trường 'reasoning', BẮT BUỘC trả về đúng 1 khối JSON:\n"
        "```json\n"
        "{\n"
        '  "rooms": [\n'
        '    {"name": "Phòng khách", "length_mm": 5000, "width_mm": 4000, "height_mm": 3000, "wall_mm": 110, "attach_dir": "RIGHT", "anchor_room": "", "door_edge": "BOTTOM", "window_edge": "TOP", "note": "cửa đi chính, cửa sổ"},\n'
        '    {"name": "PN Master", "length_mm": 4000, "width_mm": 3500, "height_mm": 3000, "wall_mm": 110, "attach_dir": "RIGHT", "anchor_room": "Phòng khách", "door_edge": "LEFT", "window_edge": "TOP", "note": "cửa đi, hkt 400x600"}\n'
        "  ]\n"
        "}\n"
        "```"
    )


def _to_mm(val: Any, fallback: float) -> float:
    try:
        num = float(val)
    except (TypeError, ValueError):
        return fallback
    if num <= 0:
        return fallback
    # Common hand-sketch shorthand: values < 50 are usually in meters (e.g., 4.5 -> 4500mm)
    if num < 50.0:
        return round(num * 1000.0, 1)
    return round(num, 1)


def parse_sketch_rooms(raw_text: str) -> list[RoomMeasurement]:
    """Extract RoomMeasurement list from Vision AI JSON output."""
    candidates: list[str] = [
        m.group(1) for m in re.finditer(r"```(?:json)?\s*(\{.*?\})\s*```", raw_text, flags=re.DOTALL)
    ]
    bare = re.search(r'\{\s*"rooms"\s*:\s*\[.*?\]\s*\}', raw_text, flags=re.DOTALL)
    if bare:
        candidates.append(bare.group(0))

    for raw in candidates:
        try:
            obj = json.loads(raw)
        except json.JSONDecodeError:
            continue
        raw_rooms = obj.get("rooms")
        if not isinstance(raw_rooms, list):
            continue
        rooms: list[RoomMeasurement] = []
        for idx, item in enumerate(raw_rooms, start=1):
            if not isinstance(item, dict):
                continue
            name = str(item.get("name") or f"Phòng {idx}").strip()
            length_mm = _to_mm(item.get("length_mm"), 4000.0)
            width_mm = _to_mm(item.get("width_mm"), 3500.0)
            height_mm = _to_mm(item.get("height_mm"), 3000.0)
            try:
                wall_mm = float(item.get("wall_mm", 110.0))
            except (TypeError, ValueError):
                wall_mm = 110.0
            if wall_mm <= 0:
                wall_mm = 110.0
            attach = str(item.get("attach_dir", "RIGHT")).strip().upper()
            if attach not in ATTACH_DIRS:
                attach = "RIGHT"
            door_edge = str(item.get("door_edge", "BOTTOM")).strip().upper()
            if door_edge not in ATTACH_DIRS:
                door_edge = "BOTTOM"
            window_edge = str(item.get("window_edge", "TOP")).strip().upper()
            if window_edge not in ATTACH_DIRS:
                window_edge = "TOP"
            rooms.append(
                RoomMeasurement(
                    name=name,
                    length_mm=length_mm,
                    width_mm=width_mm,
                    height_mm=height_mm,
                    note=str(item.get("note", "")).strip(),
                    wall_mm=wall_mm,
                    attach_dir=attach,
                    door_edge=door_edge,
                    window_edge=window_edge,
                    anchor_room=str(item.get("anchor_room", "")).strip(),
                )
            )
        if rooms:
            return rooms
    return []


def build_land_title_prompt() -> str:
    """Build a crisp Vietnamese prompt to extract rectangular plot dimensions from a Sổ đỏ photo."""
    return (
        "Hãy đọc kỹ ảnh chụp SỔ ĐỎ / GIẤY CHỨNG NHẬN QSDĐ này (KHÔNG chạy tool CAD, để actions=[]). "
        "Trích xuất kích thước thửa đất (nếu ghi mét như 5.0m x 20.0m thì đổi sang mm hoặc giữ mét để app tự đổi), "
        "diện tích đất ghi trên sổ (area_m2), hướng/cạnh mặt tiền giáp đường (frontage_edge: BOTTOM / TOP / LEFT / RIGHT), "
        "và ghi chú quan trọng (hướng Bắc, ngõ/đường rộng mấy mét, số thửa/tờ bản đồ nếu thấy).\n"
        "Nếu không thấy đủ 2 cạnh nhưng biết diện tích, trả 0 cho cạnh thiếu để người dùng nhập lại.\n"
        "Trong trường 'reasoning', BẮT BUỘC trả về đúng 1 khối JSON:\n"
        "```json\n"
        "{\n"
        '  "plot": {\n'
        '    "length_mm": 20000,\n'
        '    "width_mm": 5000,\n'
        '    "target_build_m2": 0,\n'
        '    "floors": 1,\n'
        '    "front_setback_mm": 0,\n'
        '    "rear_setback_mm": 0,\n'
        '    "frontage_edge": "BOTTOM",\n'
        '    "note": "Thửa đất chữ nhật 100m2, mặt tiền giáp đường BT"\n'
        "  }\n"
        "}\n"
        "```"
    )


def parse_land_title(raw_text: str) -> PlotInfo | None:
    """Extract PlotInfo from Vision AI JSON output for a Vietnamese Sổ đỏ image."""
    candidates: list[str] = [
        m.group(1) for m in re.finditer(r"```(?:json)?\s*(\{.*?\})\s*```", raw_text, flags=re.DOTALL)
    ]
    bare = re.search(r'\{\s*"plot"\s*:\s*\{.*?\}\s*\}', raw_text, flags=re.DOTALL)
    if bare:
        candidates.append(bare.group(0))

    for raw in candidates:
        try:
            obj = json.loads(raw)
        except json.JSONDecodeError:
            continue
        item = obj.get("plot") if isinstance(obj.get("plot"), dict) else None
        if item is None:
            continue
        length_mm = _to_mm(item.get("length_mm"), 0.0) if item.get("length_mm") else 0.0
        width_mm = _to_mm(item.get("width_mm"), 0.0) if item.get("width_mm") else 0.0
        front_sb = _to_mm(item.get("front_setback_mm"), 0.0) if item.get("front_setback_mm") else 0.0
        rear_sb = _to_mm(item.get("rear_setback_mm"), 0.0) if item.get("rear_setback_mm") else 0.0
        try:
            target_build = max(0.0, float(item.get("target_build_m2", 0.0) or 0.0))
        except (TypeError, ValueError):
            target_build = 0.0
        try:
            floors = max(1, int(item.get("floors", 1) or 1))
        except (TypeError, ValueError):
            floors = 1
        edge = str(item.get("frontage_edge", "BOTTOM")).strip().upper()
        if edge not in ATTACH_DIRS:
            edge = "BOTTOM"
        note = str(item.get("note", "")).strip()
        if length_mm <= 0 and width_mm <= 0 and not note:
            continue
        return PlotInfo(
            length_mm=length_mm,
            width_mm=width_mm,
            target_build_m2=target_build,
            floors=floors,
            front_setback_mm=front_sb,
            rear_setback_mm=rear_sb,
            frontage_edge=edge,
            note=note,
        )
    return None
