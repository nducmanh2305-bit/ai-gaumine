"""Tool schemas and safety classification for AutoCAD actions."""

from __future__ import annotations

from typing import Any


MUTATING_BATCH_TOOLS = {"set_selection_layer", "send_command"}

TOOL_DEFINITIONS: list[dict[str, Any]] = [
    {
        "name": "ensure_layer",
        "description": "Tạo mới hoặc cập nhật Layer và đặt làm layer hiện hành nếu cần.",
        "parameters": {
            "name": "str",
            "color_index": "int (1-255, mặc định 7)",
            "set_active": "bool (mặc định true)",
        },
    },
    {
        "name": "set_selection_layer",
        "description": "Chuyển toàn bộ đối tượng đang chọn trong AutoCAD sang Layer chỉ định.",
        "parameters": {"layer_name": "str"},
    },
    {
        "name": "add_line",
        "description": "Vẽ đoạn thẳng 2D từ điểm start [x, y] đến end [x, y].",
        "parameters": {"start": "[x, y]", "end": "[x, y]", "layer": "str | null"},
    },
    {
        "name": "add_rectangle",
        "description": "Vẽ hình chữ nhật kín từ góc dưới trái [x, y] với chiều rộng và chiều cao.",
        "parameters": {
            "corner1": "[x, y]",
            "width": "float",
            "height": "float",
            "layer": "str | null",
        },
    },
    {
        "name": "add_circle",
        "description": "Vẽ đường tròn tại tâm [x, y] với bán kính radius.",
        "parameters": {"center": "[x, y]", "radius": "float", "layer": "str | null"},
    },
    {
        "name": "add_text",
        "description": "Chèn ghi chú chữ đơn tại vị trí [x, y].",
        "parameters": {
            "text": "str",
            "position": "[x, y]",
            "height": "float (mặc định 150)",
            "layer": "str | null",
        },
    },
    {
        "name": "add_dim_aligned",
        "description": "Ghi kích thước thẳng hàng giữa hai điểm p1 và p2.",
        "parameters": {
            "p1": "[x, y]",
            "p2": "[x, y]",
            "text_position": "[x, y]",
            "layer": "str | null",
        },
    },
    {
        "name": "count_blocks",
        "description": "Đếm số lượng Block trong ModelSpace (lọc theo tên nếu có).",
        "parameters": {"block_name_filter": "str | null"},
    },
    {
        "name": "sum_lengths_by_layer",
        "description": "Tính tổng chiều dài Line và Polyline theo từng Layer.",
        "parameters": {"layer_filter": "str | null"},
    },
    {
        "name": "export_takeoff_csv",
        "description": "Xuất bảng thống kê Block và tổng chiều dài Layer ra file CSV.",
        "parameters": {"filename": "str (mặc định takeoff_report.csv)"},
    },
    {
        "name": "design_split_ac_1_to_1",
        "description": "Vẽ cụm điều hòa cục bộ 1-1 (Dàn lạnh, Dàn nóng, ống đồng, ống thoát ngưng, tag & dim). Nếu không truyền tọa độ, app sẽ mời người dùng click 3 điểm trực tiếp trên AutoCAD.",
        "parameters": {
            "unit_code": "str (mã máy, vd AC01)",
            "model_name": "str (tên/mã hiệu máy, vd DAIKIN_FTKB25)",
            "btu": "int (9000 | 12000 | 18000 | 24000)",
        },
    },
    {
        "name": "send_command",
        "description": "Gửi lệnh AutoCAD nguyên bản khi các tool trên chưa hỗ trợ.",
        "parameters": {"command": "str"},
    },
]
