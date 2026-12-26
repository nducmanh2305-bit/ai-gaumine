"""1-to-1 Split Air Conditioner construction layout & routing engine."""

from __future__ import annotations

import math
from dataclasses import dataclass

from app.cad_bridge.base import CadAdapter, Point2D


HVAC_LAYERS: tuple[tuple[str, int], ...] = (
    ("ME-AC-INDOOR", 4),
    ("ME-AC-OUTDOOR", 1),
    ("ME-AC-PIPE-GAS", 3),
    ("ME-AC-PIPE-DRAIN", 5),
    ("ME-AC-TEXT", 2),
    ("ME-AC-DIM", 8),
)


@dataclass(frozen=True)
class AcSpecPreset:
    btu: int
    indoor_size: tuple[float, float]
    outdoor_size: tuple[float, float]
    copper_pipe: str
    drain_pipe: str


AC_PRESETS: dict[int, AcSpecPreset] = {
    9000: AcSpecPreset(
        btu=9000,
        indoor_size=(800.0, 210.0),
        outdoor_size=(780.0, 300.0),
        copper_pipe="Ø6.35/Ø9.52",
        drain_pipe="PVC D21",
    ),
    12000: AcSpecPreset(
        btu=12000,
        indoor_size=(900.0, 220.0),
        outdoor_size=(800.0, 320.0),
        copper_pipe="Ø6.35/Ø12.7",
        drain_pipe="PVC D21",
    ),
    18000: AcSpecPreset(
        btu=18000,
        indoor_size=(1050.0, 240.0),
        outdoor_size=(850.0, 340.0),
        copper_pipe="Ø6.35/Ø12.7",
        drain_pipe="PVC D21",
    ),
    24000: AcSpecPreset(
        btu=24000,
        indoor_size=(1150.0, 250.0),
        outdoor_size=(900.0, 360.0),
        copper_pipe="Ø9.52/Ø15.88",
        drain_pipe="PVC D27",
    ),
}


@dataclass
class AcUnitSpec:
    unit_code: str
    model_name: str
    btu: int = 12000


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


def draw_split_ac_1_to_1(
    cad: CadAdapter,
    spec: AcUnitSpec,
    indoor_pos: Point2D,
    outdoor_pos: Point2D,
    drain_pos: Point2D,
) -> AcDrawResult:
    """Draw a complete construction-ready 1-to-1 split AC unit on AutoCAD."""
    if not cad.is_connected():
        return AcDrawResult(ok=False, message="Chưa kết nối AutoCAD.")

    preset = AC_PRESETS.get(spec.btu, AC_PRESETS[12000])
    unit_code = _sanitize_code(spec.unit_code)
    model_code = _sanitize_code(spec.model_name)

    indoor_block = f"DL_{model_code}_{preset.btu}BTU_{unit_code}"
    outdoor_block = f"DN_{model_code}_{preset.btu}BTU_{unit_code}"

    ensure_hvac_layers(cad)

    # 1. Insert searchable named blocks for Indoor and Outdoor units
    cad.insert_named_box_block(
        indoor_block,
        indoor_pos,
        width=preset.indoor_size[0],
        height=preset.indoor_size[1],
        layer="ME-AC-INDOOR",
    )
    cad.insert_named_box_block(
        outdoor_block,
        outdoor_pos,
        width=preset.outdoor_size[0],
        height=preset.outdoor_size[1],
        layer="ME-AC-OUTDOOR",
    )

    # 2. Route copper refrigerant pipe (Indoor -> Outdoor)
    gas_pts = route_orthogonal(indoor_pos, outdoor_pos, horizontal_first=True)
    cad.add_polyline(gas_pts, closed=False, layer="ME-AC-PIPE-GAS")
    gas_m = round(polyline_length(gas_pts) / 1000.0, 2)

    # 3. Route condensate drain pipe (Indoor -> Drain point)
    drain_pts = route_orthogonal(indoor_pos, drain_pos, horizontal_first=False)
    cad.add_polyline(drain_pts, closed=False, layer="ME-AC-PIPE-DRAIN")
    drain_m = round(polyline_length(drain_pts) / 1000.0, 2)

    # 4. Add construction tags & specifications
    cad.add_text(
        f"{unit_code} | DL {model_code} ({preset.btu} BTU)",
        (indoor_pos[0], indoor_pos[1] + preset.indoor_size[1] / 2.0 + 140.0),
        height=130.0,
        layer="ME-AC-TEXT",
    )
    cad.add_text(
        f"{unit_code} | DN {model_code} ({preset.btu} BTU)",
        (outdoor_pos[0], outdoor_pos[1] + preset.outdoor_size[1] / 2.0 + 140.0),
        height=130.0,
        layer="ME-AC-TEXT",
    )

    gas_mid = gas_pts[1] if len(gas_pts) == 3 else (
        (gas_pts[0][0] + gas_pts[1][0]) / 2.0,
        (gas_pts[0][1] + gas_pts[1][1]) / 2.0,
    )
    cad.add_text(
        f"Ong dong {preset.copper_pipe} + Bao on (L={gas_m}m)",
        (gas_mid[0], gas_mid[1] + 120.0),
        height=110.0,
        layer="ME-AC-TEXT",
    )

    drain_mid = drain_pts[1] if len(drain_pts) == 3 else (
        (drain_pts[0][0] + drain_pts[1][0]) / 2.0,
        (drain_pts[0][1] + drain_pts[1][1]) / 2.0,
    )
    cad.add_text(
        f"Thoat ngung {preset.drain_pipe} doc i>=1% (L={drain_m}m)",
        (drain_mid[0], drain_mid[1] - 180.0),
        height=110.0,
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
            f"Đã vẽ xong cụm điều hòa 1-1 '{unit_code}' ({model_code} - {preset.btu} BTU):\n"
            f"- Block dàn lạnh: {indoor_block}\n"
            f"- Block dàn nóng: {outdoor_block}\n"
            f"- Ống đồng {preset.copper_pipe}: {gas_m} m\n"
            f"- Ống thoát ngưng {preset.drain_pipe}: {drain_m} m"
        ),
        indoor_block=indoor_block,
        outdoor_block=outdoor_block,
        gas_pipe_length_m=gas_m,
        drain_pipe_length_m=drain_m,
    )
