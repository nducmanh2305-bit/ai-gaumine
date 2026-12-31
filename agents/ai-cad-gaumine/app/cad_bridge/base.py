"""Abstract AutoCAD adapter interface and shared domain models."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any


Point2D = tuple[float, float]


@dataclass
class LayerInfo:
    name: str
    color_index: int = 7
    is_on: bool = True
    is_frozen: bool = False


@dataclass
class DrawingState:
    connected: bool
    drawing_name: str = ""
    active_layer: str = "0"
    layers: list[LayerInfo] = field(default_factory=list)
    block_names: list[str] = field(default_factory=list)
    modelspace_count: int = 0
    selection_count: int = 0
    unit_status: str = ""


@dataclass
class BlockCount:
    name: str
    count: int


@dataclass
class LengthSummary:
    layer: str
    entity_count: int
    total_length: float


@dataclass
class ActionResult:
    ok: bool
    message: str
    data: dict[str, Any] = field(default_factory=dict)


@dataclass
class QaIssuesSummary:
    dim_override_count: int = 0
    dim_override_samples: list[str] = field(default_factory=list)
    non_bylayer_count: int = 0
    non_bylayer_samples: list[str] = field(default_factory=list)
    duplicate_block_count: int = 0
    duplicate_block_samples: list[str] = field(default_factory=list)


class CadAdapter(ABC):
    """Platform-independent contract for controlling AutoCAD."""

    @abstractmethod
    def connect(self) -> ActionResult:
        """Attach to a running AutoCAD instance."""

    @abstractmethod
    def disconnect(self) -> ActionResult:
        """Detach from the current AutoCAD instance."""

    @abstractmethod
    def is_connected(self) -> bool:
        """Return True if an active AutoCAD document is available."""

    @abstractmethod
    def get_drawing_state(self) -> DrawingState:
        """Read active drawing metadata, layers, blocks, and selection count."""

    @abstractmethod
    def ensure_layer(self, name: str, color_index: int = 7, set_active: bool = True) -> ActionResult:
        """Create a layer if missing, optionally set color and active layer."""

    @abstractmethod
    def set_selection_layer(self, layer_name: str) -> ActionResult:
        """Move currently selected entities to the given layer."""

    @abstractmethod
    def add_line(self, start: Point2D, end: Point2D, layer: str | None = None) -> ActionResult:
        """Draw a 2D line in ModelSpace."""

    @abstractmethod
    def add_polyline(
        self,
        points: list[Point2D],
        closed: bool = False,
        layer: str | None = None,
        constant_width: float | None = None,
        linetype: str | None = None,
    ) -> ActionResult:
        """Draw a 2D lightweight polyline in ModelSpace."""

    @abstractmethod
    def add_rectangle(
        self, corner1: Point2D, width: float, height: float, layer: str | None = None
    ) -> ActionResult:
        """Draw a closed rectangular polyline from bottom-left corner, width, height."""

    @abstractmethod
    def add_circle(self, center: Point2D, radius: float, layer: str | None = None) -> ActionResult:
        """Draw a circle in ModelSpace."""

    @abstractmethod
    def add_text(
        self,
        text: str,
        position: Point2D,
        height: float = 150.0,
        layer: str | None = None,
    ) -> ActionResult:
        """Insert a single-line text annotation in ModelSpace."""

    @abstractmethod
    def add_dim_aligned(
        self,
        p1: Point2D,
        p2: Point2D,
        text_position: Point2D,
        layer: str | None = None,
    ) -> ActionResult:
        """Create an aligned dimension between two 2D points."""

    @abstractmethod
    def count_blocks(self, block_name_filter: str | None = None) -> list[BlockCount]:
        """Count block references in ModelSpace, optionally filtered by substring."""

    @abstractmethod
    def sum_lengths_by_layer(self, layer_filter: str | None = None) -> list[LengthSummary]:
        """Sum lengths of Line and Polyline entities grouped by layer."""

    @abstractmethod
    def send_command(self, command: str) -> ActionResult:
        """Send a raw AutoCAD command string to the active document."""

    @abstractmethod
    def pick_point(
        self, prompt: str, base_point: Point2D | None = None
    ) -> Point2D | None:
        """Prompt user to pick a 2D point interactively in AutoCAD (with optional rubber-band base)."""

    @abstractmethod
    def pick_polyline_points(
        self, prompt: str, start_point: Point2D
    ) -> list[Point2D]:
        """Prompt user to pick multiple points from start_point until Enter/Right-click."""

    @abstractmethod
    def insert_named_box_block(
        self,
        block_name: str,
        position: Point2D,
        width: float,
        height: float,
        layer: str | None = None,
    ) -> ActionResult:
        """Insert a named rectangular block (creating its definition if missing)."""

    @abstractmethod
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
        """Insert a distinct indoor (airflow arrows) or outdoor (fan) HVAC block."""

    @abstractmethod
    def list_open_documents(self) -> list[str]:
        """Return names of all currently open drawings in AutoCAD."""

    @abstractmethod
    def activate_document(self, drawing_name: str) -> ActionResult:
        """Switch AutoCAD's active tab to the specified drawing name."""

    def begin_undo_group(self, label: str = "AI_GAUMINE") -> ActionResult:
        """Start an atomic Undo group for multi-step write batches."""
        return ActionResult(ok=True, message=f"Undo group '{label}' started.")

    def end_undo_group(self) -> ActionResult:
        """Close the active Undo group."""
        return ActionResult(ok=True, message="Undo group ended.")

    def inspect_qa_issues(self) -> QaIssuesSummary:
        """Read-only ModelSpace scan for dim overrides, non-ByLayer colors, and duplicate blocks."""
        return QaIssuesSummary()
