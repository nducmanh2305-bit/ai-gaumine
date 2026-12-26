"""1-to-1 Split Air Conditioner construction layout & routing engine."""

from __future__ import annotations

import math
from dataclasses import dataclass

from app.cad_bridge.base import ActionResult, CadAdapter, Point2D


HVAC_LAYERS: tuple[tuple[str, int], ...] = (
    ("ME-AC-INDOOR", 4),
    ("ME-AC-OUTDOOR", 1),
    ("ME-AC-PIPE-GAS", 3),
    ("ME-AC-PIPE-DRAIN", 5),
    ("ME-AC-TEXT", 2),
    ("ME-AC-DIM", 8),
)


@dataclass(frozen=True)
class AcModelSpec:
    model_name: str
    btu: int
    indoor_size: tuple[float, float]   # (Rộng, Sâu) mm trên mặt bằng
    outdoor_size: tuple[float, float]  # (Rộng, Sâu) mm trên mặt bằng
    copper_pipe: str
    drain_pipe: str


AC_CATALOG: tuple[AcModelSpec, ...] = (
    # 9.000 BTU (1.0 HP)
    AcModelSpec("DAIKIN_FTKB25YVMV", 9000, (770.0, 225.0), (675.0, 284.0), "Ø6.35/Ø9.52", "PVC D21"),
    AcModelSpec("PANASONIC_CS-PU9AKH-8", 9000, (779.0, 209.0), (650.0, 230.0), "Ø6.35/Ø9.52", "PVC D21"),
    AcModelSpec("LG_V10API1", 9000, (837.0, 189.0), (717.0, 230.0), "Ø6.35/Ø9.52", "PVC D21"),
    AcModelSpec("CASPER_GC-09IS35", 9000, (790.0, 200.0), (710.0, 240.0), "Ø6.35/Ø9.52", "PVC D21"),
    # 12.000 BTU (1.5 HP)
    AcModelSpec("DAIKIN_FTKB35YVMV", 12000, (770.0, 225.0), (675.0, 284.0), "Ø6.35/Ø12.7", "PVC D21"),
    AcModelSpec("PANASONIC_CS-PU12AKH-8", 12000, (870.0, 229.0), (650.0, 230.0), "Ø6.35/Ø12.7", "PVC D21"),
    AcModelSpec("LG_V13API1", 12000, (837.0, 189.0), (717.0, 230.0), "Ø6.35/Ø12.7", "PVC D21"),
    AcModelSpec("CASPER_GC-12IS35", 12000, (860.0, 205.0), (780.0, 250.0), "Ø6.35/Ø12.7", "PVC D21"),
    # 18.000 BTU (2.0 HP)
    AcModelSpec("DAIKIN_FTKB50YVMV", 18000, (990.0, 275.0), (845.0, 300.0), "Ø6.35/Ø12.7", "PVC D21"),
    AcModelSpec("PANASONIC_CS-PU18AKH-8", 18000, (1040.0, 244.0), (824.0, 299.0), "Ø6.35/Ø12.7", "PVC D21"),
    AcModelSpec("LG_V18API1", 18000, (998.0, 210.0), (770.0, 288.0), "Ø6.35/Ø12.7", "PVC D21"),
    # 24.000 BTU (2.5 HP)
    AcModelSpec("DAIKIN_FTKB60YVMV", 24000, (1090.0, 275.0), (845.0, 300.0), "Ø9.52/Ø15.88", "PVC D27"),
    AcModelSpec("PANASONIC_CS-PU24AKH-8", 24000, (1040.0, 244.0), (824.0, 299.0), "Ø9.52/Ø15.88", "PVC D27"),
)

AC_PRESETS: dict[int, AcModelSpec] = {
    9000: AC_CATALOG[0],
    12000: AC_CATALOG[4],
    18000: AC_CATALOG[8],
    24000: AC_CATALOG[11],
}


def get_models_for_btu(btu: int) -> list[AcModelSpec]:
    return [m for m in AC_CATALOG if m.btu == btu] or [AC_PRESETS.get(btu, AC_PRESETS[12000])]


def find_model_spec(model_name: str, btu: int = 12000) -> AcModelSpec:
    target = model_name.strip().upper()
    for m in AC_CATALOG:
        if m.model_name.upper() == target:
            return m
    return AC_PRESETS.get(btu, AC_PRESETS[12000])


@dataclass
class AcUnitSpec:
    unit_code: str
    model_name: str
    btu: int = 12000
    indoor_size: tuple[float, float] | None = None
    outdoor_size: tuple[float, float] | None = None
    indoor_rotation: float = 0.0
    outdoor_rotation: float = 0.0


@dataclass
class AcDrawResult:
    ok: bool
    message: str
    indoor_block: str = ""
    outdoor_block: str = ""
    gas_pipe_length_m: float = 0.0
    drain_pipe_length_m: float = 0.0


def _sanitize_code(raw: str) -> str:
    cleaned = "".join(ch if ch.isalnum() or ch in ("_", "-") else "_" for ch in raw.strip())
    return cleaned.upper() or "AC01"


def route_orthogonal(
    start: Point2D, end: Point2D, horizontal_first: bool = True
) -> list[Point2D]:
    """Generate a clean 90-degree orthogonal polyline between two 2D points."""
    if math.isclose(start[0], end[0], abs_tol=1.0) or math.isclose(
        start[1], end[1], abs_tol=1.0
    ):
        return [start, end]
    corner = (end[0], start[1]) if horizontal_first else (start[0], end[1])
    return [start, corner, end]


def polyline_length(points: list[Point2D]) -> float:
    return sum(
        math.hypot(points[i + 1][0] - points[i][0], points[i + 1][1] - points[i][1])
        for i in range(len(points) - 1)
    )


def ensure_hvac_layers(cad: CadAdapter) -> None:
    for name, color in HVAC_LAYERS:
        cad.ensure_layer(name, color_index=color, set_active=False)


def rotation_from_direction(center: Point2D, dir_point: Point2D) -> float:
    """Compute block rotation (degrees) so the -Y face points toward dir_point."""
    dx = dir_point[0] - center[0]
    dy = dir_point[1] - center[1]
    if math.hypot(dx, dy) < 1e-6:
        return 0.0
    return round(math.degrees(math.atan2(dy, dx)) + 90.0, 2)


def draw_split_ac_1_to_1(
    cad: CadAdapter,
    spec: AcUnitSpec,
    indoor_pos: Point2D,
    outdoor_pos: Point2D,
    drain_pos: Point2D,
    gas_path: list[Point2D] | None = None,
    drain_path: list[Point2D] | None = None,
) -> AcDrawResult:
    """Draw a complete construction-ready 1-to-1 split AC unit on AutoCAD."""
    if not cad.is_connected():
        return AcDrawResult(ok=False, message="Chưa kết nối AutoCAD.")

    preset = find_model_spec(spec.model_name, spec.btu)
    indoor_size = spec.indoor_size or preset.indoor_size
    outdoor_size = spec.outdoor_size or preset.outdoor_size
    unit_code = _sanitize_code(spec.unit_code)
    model_code = _sanitize_code(spec.model_name)

    indoor_block = f"DL_{model_code}_{spec.btu}BTU_{unit_code}"
    outdoor_block = f"DN_{model_code}_{spec.btu}BTU_{unit_code}"

    ensure_hvac_layers(cad)

    # 1. Insert distinct searchable named blocks (DL with airflow arrows, DN with fan)
    cad.insert_hvac_block(
        indoor_block,
        indoor_pos,
        width=indoor_size[0],
        height=indoor_size[1],
        kind="indoor",
        rotation_deg=spec.indoor_rotation,
        layer="ME-AC-INDOOR",
    )
    cad.insert_hvac_block(
        outdoor_block,
        outdoor_pos,
        width=outdoor_size[0],
        height=outdoor_size[1],
        kind="outdoor",
        rotation_deg=spec.outdoor_rotation,
        layer="ME-AC-OUTDOOR",
    )

    # 2. Route copper refrigerant pipe (thick green line for construction clarity)
    gas_pts = (
        gas_path
        if gas_path and len(gas_path) >= 2
        else route_orthogonal(indoor_pos, outdoor_pos, horizontal_first=True)
    )
    cad.add_polyline(
        gas_pts, closed=False, layer="ME-AC-PIPE-GAS", constant_width=25.0
    )
    gas_m = round(polyline_length(gas_pts) / 1000.0, 2)

    # 3. Route condensate drain pipe (dashed blue line + slope arrow + end marker)
    drain_pts = (
        drain_path
        if drain_path and len(drain_path) >= 2
        else route_orthogonal(indoor_pos, drain_pos, horizontal_first=False)
    )
    cad.add_polyline(
        drain_pts, closed=False, layer="ME-AC-PIPE-DRAIN", linetype="DASHED"
    )
    p_end = drain_pts[-1]
    p_prev = drain_pts[-2]
    dx, dy = p_end[0] - p_prev[0], p_end[1] - p_prev[1]
    seg_len = (dx * dx + dy * dy) ** 0.5
    if seg_len > 1e-6:
        ux, uy = dx / seg_len, dy / seg_len
        px, py = -uy, ux
        arr = 120.0
        wing = 55.0
        tip = p_end
        b1 = (tip[0] - ux * arr + px * wing, tip[1] - uy * arr + py * wing)
        b2 = (tip[0] - ux * arr - px * wing, tip[1] - uy * arr - py * wing)
        cad.add_line(tip, b1, layer="ME-AC-PIPE-DRAIN")
        cad.add_line(tip, b2, layer="ME-AC-PIPE-DRAIN")
    cad.add_circle(p_end, 60.0, layer="ME-AC-PIPE-DRAIN")
    drain_m = round(polyline_length(drain_pts) / 1000.0, 2)

    # 4. Add non-overlapping construction tags & specifications
    in_offset = max(indoor_size[0], indoor_size[1]) / 2.0 + 180.0
    out_offset = max(outdoor_size[0], outdoor_size[1]) / 2.0 + 180.0
    cad.add_text(
        f"{unit_code} | DL {model_code} ({spec.btu} BTU)",
        (indoor_pos[0], indoor_pos[1] + in_offset),
        height=120.0,
        layer="ME-AC-TEXT",
    )
    cad.add_text(
        f"{unit_code} | DN {model_code} ({spec.btu} BTU)",
        (outdoor_pos[0], outdoor_pos[1] + out_offset),
        height=120.0,
        layer="ME-AC-TEXT",
    )

    gas_mid = (
        (gas_pts[0][0] + gas_pts[-1][0]) / 2.0 + 120.0,
        (gas_pts[0][1] + gas_pts[-1][1]) / 2.0,
    )
    cad.add_text(
        f"Ong dong {preset.copper_pipe} + Bao on (L={gas_m}m)",
        gas_mid,
        height=105.0,
        layer="ME-AC-TEXT",
    )

    drain_mid = (
        (drain_pts[0][0] + drain_pts[-1][0]) / 2.0 - 120.0,
        (drain_pts[0][1] + drain_pts[-1][1]) / 2.0 - 220.0,
    )
    cad.add_text(
        f"Thoat ngung {preset.drain_pipe} doc i>=1% (L={drain_m}m)",
        drain_mid,
        height=105.0,
        layer="ME-AC-TEXT",
    )

    # 5. Add alignment dimension between indoor and outdoor units
    cad.add_dim_aligned(
        indoor_pos,
        outdoor_pos,
        ((indoor_pos[0] + outdoor_pos[0]) / 2.0, (indoor_pos[1] + outdoor_pos[1]) / 2.0 + 350.0),
        layer="ME-AC-DIM",
    )

    return AcDrawResult(
        ok=True,
        message=(
            f"Đã vẽ xong cụm điều hòa 1-1 '{unit_code}' ({model_code} - {spec.btu} BTU):\n"
            f"- Block dàn lạnh ({indoor_size[0]:.0f}x{indoor_size[1]:.0f}): {indoor_block}\n"
            f"- Block dàn nóng ({outdoor_size[0]:.0f}x{outdoor_size[1]:.0f}): {outdoor_block}\n"
            f"- Ống đồng {preset.copper_pipe}: {gas_m} m\n"
            f"- Ống thoát ngưng {preset.drain_pipe}: {drain_m} m"
        ),
        indoor_block=indoor_block,
        outdoor_block=outdoor_block,
        gas_pipe_length_m=gas_m,
        drain_pipe_length_m=drain_m,
    )


def export_hvac_takeoff(
    items: list[tuple[AcUnitSpec, AcDrawResult]], export_dir: object
) -> tuple[str, str]:
    """Export a clean HVAC-only CSV & JSON takeoff schedule for estimating."""
    import csv
    import json
    from datetime import datetime, timezone
    from pathlib import Path

    out_dir = Path(str(export_dir))
    out_dir.mkdir(parents=True, exist_ok=True)
    csv_path = out_dir / "hvac_takeoff.csv"
    json_path = out_dir / "AI_GAUMINE_HVAC_LATEST.json"

    with csv_path.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f)
        writer.writerow(
            [
                "Ma may",
                "Model",
                "Cong suat (BTU)",
                "Block Dan Lanh",
                "Block Dan Nong",
                "Co ong dong",
                "Dai ong dong (m)",
                "Co ong ngung",
                "Dai ong ngung (m)",
            ]
        )
        for spec, res in items:
            preset = find_model_spec(spec.model_name, spec.btu)
            writer.writerow(
                [
                    spec.unit_code,
                    spec.model_name,
                    spec.btu,
                    res.indoor_block,
                    res.outdoor_block,
                    preset.copper_pipe,
                    res.gas_pipe_length_m,
                    preset.drain_pipe,
                    res.drain_pipe_length_m,
                ]
            )

    payload = {
        "source": "AI_CAD_GAUMINE_HVAC",
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "units": [
            {
                "unit_code": spec.unit_code,
                "model_name": spec.model_name,
                "btu": spec.btu,
                "indoor_block": res.indoor_block,
                "outdoor_block": res.outdoor_block,
                "copper_pipe": find_model_spec(spec.model_name, spec.btu).copper_pipe,
                "gas_pipe_length_m": res.gas_pipe_length_m,
                "drain_pipe": find_model_spec(spec.model_name, spec.btu).drain_pipe,
                "drain_pipe_length_m": res.drain_pipe_length_m,
            }
            for spec, res in items
        ],
    }
    json_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return str(csv_path), str(json_path)


def draw_hvac_table(
    cad: CadAdapter,
    origin: Point2D,
    items: list[tuple[AcUnitSpec, AcDrawResult]],
) -> ActionResult:
    """Draw a clean construction-ready HVAC schedule table in AutoCAD ModelSpace."""
    if not cad.is_connected():
        return ActionResult(ok=False, message="Chưa kết nối AutoCAD.")
    if not items:
        return ActionResult(ok=False, message="Chưa có cụm điều hòa nào để lập bảng.")

    ensure_hvac_layers(cad)
    col_widths = [950.0, 1750.0, 900.0, 1100.0, 850.0, 950.0, 850.0]
    total_w = sum(col_widths)
    row_h = 360.0
    headers = ["Ma may", "Model", "BTU", "Ong dong", "Dai (m)", "Ngung", "Dai (m)"]

    rows: list[list[str]] = [headers]
    total_gas = 0.0
    total_drain = 0.0
    for spec, res in items:
        preset = find_model_spec(spec.model_name, spec.btu)
        total_gas += res.gas_pipe_length_m
        total_drain += res.drain_pipe_length_m
        rows.append(
            [
                spec.unit_code,
                spec.model_name,
                str(spec.btu),
                preset.copper_pipe,
                f"{res.gas_pipe_length_m:.2f}",
                preset.drain_pipe,
                f"{res.drain_pipe_length_m:.2f}",
            ]
        )
    rows.append(
        [
            "TONG",
            f"{len(items)} cum",
            "-",
            "-",
            f"{total_gas:.2f}",
            "-",
            f"{total_drain:.2f}",
        ]
    )

    x0, y0 = origin
    # Title banner above table
    title_h = 420.0
    cad.add_rectangle((x0, y0), total_w, title_h, layer="ME-AC-TEXT")
    cad.add_text(
        "BANG THONG KE DIEU HOA (AI CAD GAUMINE)",
        (x0 + 120.0, y0 + 140.0),
        height=140.0,
        layer="ME-AC-TEXT",
    )

    num_rows = len(rows)
    table_top = y0
    table_bottom = table_top - num_rows * row_h

    # Horizontal grid lines
    for r in range(num_rows + 1):
        ry = table_top - r * row_h
        cad.add_line((x0, ry), (x0 + total_w, ry), layer="ME-AC-TEXT")

    # Vertical grid lines
    cx = x0
    cad.add_line((cx, table_top), (cx, table_bottom), layer="ME-AC-TEXT")
    for w in col_widths:
        cx += w
        cad.add_line((cx, table_top), (cx, table_bottom), layer="ME-AC-TEXT")

    # Cell texts
    for r_idx, row in enumerate(rows):
        cy = table_top - (r_idx + 1) * row_h + 115.0
        cx = x0
        for c_idx, cell in enumerate(row):
            cad.add_text(
                cell,
                (cx + 60.0, cy),
                height=105.0,
                layer="ME-AC-TEXT",
            )
            cx += col_widths[c_idx]

    return ActionResult(
        ok=True,
        message=f"Đã chèn Bảng thống kê Điều Hòa ({len(items)} cụm) tại {origin}.",
    )

