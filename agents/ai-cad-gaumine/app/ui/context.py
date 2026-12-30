"""Shared UI context passed across the 4 modular workflow tab builders."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from app.agent_core import AgentExecutor
from app.cad_bridge.base import CadAdapter
from app.concept import ConceptPackage
from app.config import AppConfig
from app.project import ProjectData


@dataclass
class UiContext:
    """Centralized state and cross-tab callbacks for the floating control panel."""

    root: Any
    ctk: Any
    cad: CadAdapter
    config: AppConfig
    executor: AgentExecutor
    status_var: Any
    workflow_tabs: Any
    current_project: ProjectData
    projects_dir: Path
    company_iso_dir: Path
    status_dot: Any = None
    latest_screenshot_b64: dict[str, str | None] = field(default_factory=lambda: {"data": None})
    latest_hvac_overlay: dict[str, list[dict]] = field(default_factory=lambda: {"units": []})
    latest_concept_pkg: dict[str, ConceptPackage | None] = field(default_factory=lambda: {"pkg": None})

    # Shell-provided callbacks
    append_log: Callable[[str], None] = lambda _msg: None
    on_generate_suggestion_image: Callable[[], None] = lambda: None

    # Tab 1 hooks
    sync_project_fields: Callable[[], None] = lambda: None
    on_save_project: Callable[[], None] = lambda: None

    # Tab 2 hooks
    concept_note_box: Any = None
    refresh_concept_history: Callable[[], None] = lambda: None
    restore_concept_state: Callable[[], int] = lambda: 0
    history_map: dict[str, Path] = field(default_factory=dict)
    history_var: Any = None

    # Tab 3 hooks
    approved_banner_var: Any = None
    current_3dnt_dir: Callable[[], Path] = lambda: Path(".")
    refresh_3dnt_tab: Callable[[], None] = lambda: None

    # Tab 4 hooks
    refresh_state: Callable[[], None] = lambda: None
    prompt_box: Any = None
