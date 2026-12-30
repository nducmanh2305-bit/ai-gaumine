"""Data models for 2-option Concept design (Base PA1 vs Secondary PA2)."""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from datetime import datetime
from typing import Any


def next_version_label(existing_versions: list[str]) -> str:
    """Return next sequential version label: V1, V2, V3..."""
    nums: list[int] = []
    for raw in existing_versions:
        m = re.search(r"v(\d+)", raw.strip().lower())
        if m:
            nums.append(int(m.group(1)))
    return f"V{(max(nums) + 1) if nums else 1}"


@dataclass
class ConceptOption:
    code: str  # "PA1" or "PA2"
    title: str
    role: str  # "Chính (Chủ trì đề xuất)" or "Phụ (Đối chiếu)"
    functional_layout: str = ""
    moodboard_materials: str = ""
    pros: list[str] = field(default_factory=list)
    cons: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any], default_code: str = "PA1") -> ConceptOption:
        code = str(data.get("code") or default_code).upper()
        default_role = "Chính (Chủ trì đề xuất)" if code == "PA1" else "Phụ (Đối chiếu)"
        pros_raw = data.get("pros", [])
        cons_raw = data.get("cons", [])
        return cls(
            code=code,
            title=str(data.get("title") or f"Phương án {code}").strip(),
            role=str(data.get("role") or default_role).strip(),
            functional_layout=str(data.get("functional_layout", "")).strip(),
            moodboard_materials=str(data.get("moodboard_materials", "")).strip(),
            pros=[str(x).strip() for x in pros_raw if str(x).strip()] if isinstance(pros_raw, list) else [],
            cons=[str(x).strip() for x in cons_raw if str(x).strip()] if isinstance(cons_raw, list) else [],
        )


@dataclass
class ConceptPackage:
    project_name: str
    project_type: str = "Đa công trình"
    version: str = "V1"
    status: str = "DRAFT"  # DRAFT | APPROVED
    created_at: str = field(default_factory=lambda: datetime.now().strftime("%Y-%m-%d %H:%M"))
    client_brief: str = ""
    iso_note: str = ""
    options: list[ConceptOption] = field(default_factory=list)
    selected_base: str = "PA1"
    persuasion_script: str = ""
    client_feedback: str = ""
    swatch_files: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "project_name": self.project_name,
            "project_type": self.project_type,
            "version": self.version,
            "status": self.status,
            "created_at": self.created_at,
            "client_brief": self.client_brief,
            "iso_note": self.iso_note,
            "options": [o.to_dict() for o in self.options],
            "selected_base": self.selected_base,
            "persuasion_script": self.persuasion_script,
            "client_feedback": self.client_feedback,
            "swatch_files": list(self.swatch_files),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ConceptPackage:
        raw_opts = data.get("options", [])
        options = [
            ConceptOption.from_dict(o, f"PA{i}")
            for i, o in enumerate(raw_opts, start=1)
            if isinstance(o, dict)
        ]
        raw_swatches = data.get("swatch_files", [])
        swatches = [str(x).strip() for x in raw_swatches if str(x).strip()] if isinstance(raw_swatches, list) else []
        return cls(
            project_name=str(data.get("project_name", "Du an moi")).strip(),
            project_type=str(data.get("project_type", "Đa công trình")).strip(),
            version=str(data.get("version", "V1")).strip().upper(),
            status=str(data.get("status", "DRAFT")).strip().upper(),
            created_at=str(data.get("created_at", "")),
            client_brief=str(data.get("client_brief", "")),
            iso_note=str(data.get("iso_note", "")),
            options=options,
            selected_base=str(data.get("selected_base", "PA1")).strip().upper(),
            persuasion_script=str(data.get("persuasion_script", "")).strip(),
            client_feedback=str(data.get("client_feedback", "")).strip(),
            swatch_files=swatches,
        )
