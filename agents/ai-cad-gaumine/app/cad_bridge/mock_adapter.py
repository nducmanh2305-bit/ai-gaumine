"""In-memory mock AutoCAD adapter for cross-platform testing and offline simulation."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

from .base import (
    ActionResult,
    BlockCount,
    CadAdapter,
    DrawingState,
    LayerInfo,
    LengthSummary,
    Point2D,
    QaIssuesSummary,
)


@dataclass
class _MockEntity:
    kind: str
    layer: str
    payload: dict[str, Any] = field(default_factory=dict)
    selected: bool = False


class MockCadAdapter(CadAdapter):
    """Simulates AutoCAD ModelSpace, layers, blocks, and selection in memory."""

    def __init__(
        self, drawing_name: str = "NoiThat_CanHo_A1.dwg", unit_status: str = "KNOWN"
    ) -> None:
        self._connected = False
        self._drawing_name = drawing_name
        self._unit_status = unit_status
        self._active_layer = "0"
        self._layers: dict[str, LayerInfo] = {
            "0": LayerInfo(name="0", color_index=7),
            "A-WALL": LayerInfo(name="A-WALL", color_index=1),
            "A-FURN": LayerInfo(name="A-FURN", color_index=3),
            "A-DIM": LayerInfo(name="A-DIM", color_index=2),
        }
        self._entities: list[_MockEntity] = [
            _MockEntity(
                kind="BlockReference",
                layer="A-FURN",
                payload={"name": "CUA_GO_900"},
            ),
            _MockEntity(
                kind="BlockReference",
                layer="A-FURN",
                payload={"name": "CUA_GO_900"},
            ),
            _MockEntity(
                kind="BlockReference",
                layer="A-FURN",
                payload={"name": "TU_AO_2400"},
            ),
            _MockEntity(
                kind="Line",
                layer="A-WALL",
                payload={"start": (0.0, 0.0), "end": (4000.0, 0.0)},
                selected=True,
            ),
        ]
        self.command_history: list[str] = []
        self.undo_groups_opened: int = 0
        self.undo_groups_closed: int = 0
        self._undo_depth: int = 0

    def connect(self) -> ActionResult:
        self._connected = True
        return ActionResult(
            ok=True,
            message=f"Đã kết nối giả lập tới '{self._drawing_name}'.",
            data={"drawing_name": self._drawing_name},
        )

    def disconnect(self) -> ActionResult:
        self._connected = False
        return ActionResult(ok=True, message="Đã ngắt kết nối AutoCAD giả lập.")

    def is_connected(self) -> bool:
        return self._connected

    def get_drawing_state(self) -> DrawingState:
        if not self._connected:
            return DrawingState(connected=False)
        block_names = sorted(
            {
                e.payload["name"]
                for e in self._entities
                if e.kind == "BlockReference" and "name" in e.payload
            }
        )
        return DrawingState(
            connected=True,
            drawing_name=self._drawing_name,
            active_layer=self._active_layer,
            layers=list(self._layers.values()),
            block_names=block_names,
            modelspace_count=len(self._entities),
            selection_count=sum(1 for e in self._entities if e.selected),
            unit_status=self._unit_status,
        )

    def ensure_layer(
        self, name: str, color_index: int = 7, set_active: bool = True
    ) -> ActionResult:
        if not self._connected:
            return ActionResult(ok=False, message="Chưa kết nối AutoCAD.")
        clean_name = name.strip()
        if not clean_name:
            return ActionResult(ok=False, message="Tên layer không được để trống.")
        created = clean_name not in self._layers
        self._layers[clean_name] = LayerInfo(name=clean_name, color_index=color_index)
        if set_active:
            self._active_layer = clean_name
        return ActionResult(
            ok=True,
            message=f"{'Đã tạo' if created else 'Đã cập nhật'} layer '{clean_name}' (màu {color_index}).",
            data={"layer": clean_name, "created": created, "active": set_active},
        )

    def set_selection_layer(self, layer_name: str) -> ActionResult:
        if not self._connected:
            return ActionResult(ok=False, message="Chưa kết nối AutoCAD.")
        if layer_name not in self._layers:
            self.ensure_layer(layer_name, set_active=False)
        changed = 0
        for ent in self._entities:
            if ent.selected:
                ent.layer = layer_name
                changed += 1
        return ActionResult(
            ok=True,
            message=f"Đã chuyển {changed} đối tượng đang chọn sang layer '{layer_name}'.",
            data={"changed_count": changed, "layer": layer_name},
        )

    def _target_layer(self, layer: str | None) -> str:
        if layer:
            if layer not in self._layers:
                self.ensure_layer(layer, set_active=False)
            return layer
        return self._active_layer

    def add_line(
        self, start: Point2D, end: Point2D, layer: str | None = None
    ) -> ActionResult:
        if not self._connected:
            return ActionResult(ok=False, message="Chưa kết nối AutoCAD.")
        target = self._target_layer(layer)
        self._entities.append(
            _MockEntity(kind="Line", layer=target, payload={"start": start, "end": end})
        )
        return ActionResult(
            ok=True,
            message=f"Đã vẽ Line từ {start} đến {end} trên layer '{target}'.",
        )

    def add_polyline(
        self,
        points: list[Point2D],
        closed: bool = False,
        layer: str | None = None,
        constant_width: float | None = None,
        linetype: str | None = None,
    ) -> ActionResult:
        if not self._connected:
            return ActionResult(ok=False, message="Chưa kết nối AutoCAD.")
        if len(points) < 2:
            return ActionResult(ok=False, message="Polyline cần ít nhất 2 điểm.")
        target = self._target_layer(layer)
        self._entities.append(
            _MockEntity(
                kind="Polyline",
                layer=target,
                payload={
                    "points": list(points),
                    "closed": closed,
                    "constant_width": constant_width,
                    "linetype": linetype,
                },
            )
        )
        return ActionResult(
            ok=True,
            message=f"Đã vẽ Polyline ({len(points)} đỉnh, closed={closed}) trên layer '{target}'.",
        )

    def add_rectangle(
        self, corner1: Point2D, width: float, height: float, layer: str | None = None
    ) -> ActionResult:
        x, y = corner1
        pts = [(x, y), (x + width, y), (x + width, y + height), (x, y + height)]
        return self.add_polyline(pts, closed=True, layer=layer)

    def add_circle(
        self, center: Point2D, radius: float, layer: str | None = None
    ) -> ActionResult:
        if not self._connected:
            return ActionResult(ok=False, message="Chưa kết nối AutoCAD.")
        if radius <= 0:
            return ActionResult(ok=False, message="Bán kính phải > 0.")
        target = self._target_layer(layer)
        self._entities.append(
            _MockEntity(
                kind="Circle", layer=target, payload={"center": center, "radius": radius}
            )
        )
        return ActionResult(
            ok=True,
            message=f"Đã vẽ Circle tâm {center}, R={radius} trên layer '{target}'.",
        )

    def add_text(
        self,
        text: str,
        position: Point2D,
        height: float = 150.0,
        layer: str | None = None,
    ) -> ActionResult:
        if not self._connected:
            return ActionResult(ok=False, message="Chưa kết nối AutoCAD.")
        target = self._target_layer(layer)
        self._entities.append(
            _MockEntity(
                kind="Text",
                layer=target,
                payload={"text": text, "position": position, "height": height},
            )
        )
        return ActionResult(
            ok=True,
            message=f"Đã thêm Text '{text}' tại {position} trên layer '{target}'.",
        )

    def add_dim_aligned(
        self,
        p1: Point2D,
        p2: Point2D,
        text_position: Point2D,
        layer: str | None = None,
    ) -> ActionResult:
        if not self._connected:
            return ActionResult(ok=False, message="Chưa kết nối AutoCAD.")
        target = self._target_layer(layer)
        self._entities.append(
            _MockEntity(
                kind="DimAligned",
                layer=target,
                payload={"p1": p1, "p2": p2, "text_position": text_position},
            )
        )
        return ActionResult(
            ok=True,
            message=f"Đã ghi DimAligned từ {p1} đến {p2} trên layer '{target}'.",
        )

    def count_blocks(self, block_name_filter: str | None = None) -> list[BlockCount]:
        if not self._connected:
            return []
        counts: dict[str, int] = {}
        needle = block_name_filter.lower() if block_name_filter else None
        for ent in self._entities:
            if ent.kind == "BlockReference":
                name = str(ent.payload.get("name", ""))
                if needle and needle not in name.lower():
                    continue
                counts[name] = counts.get(name, 0) + 1
        return sorted(
            (BlockCount(name=k, count=v) for k, v in counts.items()),
            key=lambda b: (-b.count, b.name),
        )

    @staticmethod
    def _segment_len(a: Point2D, b: Point2D) -> float:
        return math.hypot(b[0] - a[0], b[1] - a[1])

    def sum_lengths_by_layer(
        self, layer_filter: str | None = None
    ) -> list[LengthSummary]:
        if not self._connected:
            return []
        grouped: dict[str, tuple[int, float]] = {}
        needle = layer_filter.lower() if layer_filter else None
        for ent in self._entities:
            if needle and needle not in ent.layer.lower():
                continue
            length = 0.0
            if ent.kind == "Line":
                length = self._segment_len(ent.payload["start"], ent.payload["end"])
            elif ent.kind == "Polyline":
                pts: list[Point2D] = ent.payload["points"]
                for i in range(len(pts) - 1):
                    length += self._segment_len(pts[i], pts[i + 1])
                if ent.payload.get("closed") and len(pts) > 2:
                    length += self._segment_len(pts[-1], pts[0])
            else:
                continue
            cnt, total = grouped.get(ent.layer, (0, 0.0))
            grouped[ent.layer] = (cnt + 1, total + length)
        return sorted(
            (
                LengthSummary(
                    layer=layer, entity_count=cnt, total_length=round(total, 2)
                )
                for layer, (cnt, total) in grouped.items()
            ),
            key=lambda s: (-s.total_length, s.layer),
        )

    def send_command(self, command: str) -> ActionResult:
        if not self._connected:
            return ActionResult(ok=False, message="Chưa kết nối AutoCAD.")
        self.command_history.append(command)
        return ActionResult(ok=True, message=f"Đã gửi lệnh CAD: {command.strip()}")

    def begin_undo_group(self, label: str = "AI_GAUMINE") -> ActionResult:
        if not self._connected:
            return ActionResult(ok=False, message="Chưa kết nối AutoCAD.")
        self._undo_depth += 1
        self.undo_groups_opened += 1
        return ActionResult(ok=True, message=f"Đã mở Undo Group '{label}' (Mock).")

    def end_undo_group(self) -> ActionResult:
        if not self._connected:
            return ActionResult(ok=False, message="Chưa kết nối AutoCAD.")
        if self._undo_depth > 0:
            self._undo_depth -= 1
        self.undo_groups_closed += 1
        return ActionResult(ok=True, message="Đã đóng Undo Group (Mock).")

    def pick_point(
        self, prompt: str, base_point: Point2D | None = None
    ) -> Point2D | None:
        if not self._connected:
            return None
        if base_point is not None:
            return (base_point[0], base_point[1] - 500.0)
        return (0.0, 0.0)

    def pick_polyline_points(
        self, prompt: str, start_point: Point2D
    ) -> list[Point2D]:
        if not self._connected:
            return [start_point]
        return [start_point, (start_point[0] + 1000.0, start_point[1])]

    def insert_named_box_block(
        self,
        block_name: str,
        position: Point2D,
        width: float,
        height: float,
        layer: str | None = None,
    ) -> ActionResult:
        if not self._connected:
            return ActionResult(ok=False, message="Chưa kết nối AutoCAD.")
        target = self._target_layer(layer)
        self._entities.append(
            _MockEntity(
                kind="BlockReference",
                layer=target,
                payload={
                    "name": block_name,
                    "position": position,
                    "width": width,
                    "height": height,
                },
            )
        )
        return ActionResult(
            ok=True,
            message=f"Đã chèn Block '{block_name}' ({width}x{height}) tại {position} trên layer '{target}'.",
            data={"block_name": block_name, "layer": target},
        )

    def insert_hvac_block(
        self,
        block_name: str,
        position: Point2D,
        width: float,
        height: float,
        kind: str = "indoor",
        rotation_deg: float = 0.0,
        layer: str | None = None,
    ) -> ActionResult:
        return self.insert_named_box_block(
            block_name=block_name,
            position=position,
            width=width,
            height=height,
            layer=layer,
        )

    def list_open_documents(self) -> list[str]:
        if not self._connected:
            return []
        return [self._drawing_name]

    def activate_document(self, drawing_name: str) -> ActionResult:
        if not self._connected:
            return ActionResult(ok=False, message="Chưa kết nối AutoCAD.")
        self._drawing_name = drawing_name
        return ActionResult(ok=True, message=f"Đã chuyển sang tab '{drawing_name}'.")

    def inspect_qa_issues(self) -> QaIssuesSummary:
        if not self._connected:
            return QaIssuesSummary()
        max_samples = 10
        dim_override_count = 0
        dim_override_samples: list[str] = []
        non_bylayer_count = 0
        non_bylayer_samples: list[str] = []
        block_locations: dict[tuple[str, float, float], int] = {}

        for ent in self._entities:
            if ent.kind.startswith("Dim"):
                override_text = str(ent.payload.get("dimension_text", "") or "").strip()
                if override_text and override_text != "<>":
                    dim_override_count += 1
                    if len(dim_override_samples) < max_samples:
                        dim_override_samples.append(f"{ent.layer}: '{override_text}'")

            color = ent.payload.get("color", ent.payload.get("color_index", 256))
            if color is not None and int(color) != 256:
                non_bylayer_count += 1
                if len(non_bylayer_samples) < max_samples:
                    non_bylayer_samples.append(f"{ent.kind}@{ent.layer} (ACI {int(color)})")

            if ent.kind == "BlockReference":
                name = str(ent.payload.get("name", ""))
                pos = ent.payload.get("position")
                if name and not name.startswith("*") and pos is not None:
                    key = (name, round(float(pos[0]), 1), round(float(pos[1]), 1))
                    block_locations[key] = block_locations.get(key, 0) + 1

        duplicate_block_count = 0
        duplicate_block_samples: list[str] = []
        for (name, rx, ry), cnt in sorted(block_locations.items()):
            if cnt > 1:
                duplicate_block_count += cnt - 1
                if len(duplicate_block_samples) < max_samples:
                    duplicate_block_samples.append(f"{name} @ ({rx:.1f}, {ry:.1f}) x{cnt}")

        return QaIssuesSummary(
            dim_override_count=dim_override_count,
            dim_override_samples=dim_override_samples,
            non_bylayer_count=non_bylayer_count,
            non_bylayer_samples=non_bylayer_samples,
            duplicate_block_count=duplicate_block_count,
            duplicate_block_samples=duplicate_block_samples,
        )
