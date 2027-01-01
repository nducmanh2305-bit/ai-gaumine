"""AutoCAD bridge package."""

from .base import (
    ActionResult,
    BlockCount,
    CadAdapter,
    DrawingState,
    LayerInfo,
    LengthSummary,
    Point2D,
)
from .ipc_doctor import run_ipc_doctor
from .mock_adapter import MockCadAdapter

__all__ = [
    "ActionResult",
    "BlockCount",
    "CadAdapter",
    "DrawingState",
    "LayerInfo",
    "LengthSummary",
    "MockCadAdapter",
    "Point2D",
    "run_ipc_doctor",
]
