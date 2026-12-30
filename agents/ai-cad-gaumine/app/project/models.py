"""Data models for the 4-stage Architecture & Interior project workflow."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import asdict, dataclass, field
from datetime import datetime
from typing import Any


STAGES: tuple[str, ...] = ("SURVEY", "CONCEPT", "3DNT", "DETAIL")
ATTACH_DIRS: tuple[str, ...] = ("RIGHT", "LEFT", "TOP", "BOTTOM")


def slugify_name(raw: str) -> str:
    """Turn a Vietnamese project name into a safe folder slug."""
    text = raw.strip().lower().replace("đ", "d")
    normalized = unicodedata.normalize("NFKD", text)
    ascii_only = "".join(ch for ch in normalized if not unicodedata.combining(ch))
    slug = re.sub(r"[^a-z0-9]+", "_", ascii_only).strip("_")
    return slug or "du_an_moi"


@dataclass
class RoomMeasurement:
    name: str
    length_mm: float
    width_mm: float
    height_mm: float = 3000.0
    note: str = ""
    wall_mm: float = 110.0
    attach_dir: str = "RIGHT"
    door_edge: str = "BOTTOM"
    window_edge: str = "TOP"
    anchor_room: str = ""

    @property
    def area_m2(self) -> float:
        return round((self.length_mm * self.width_mm) / 1_000_000.0, 2)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> RoomMeasurement:
        attach = str(data.get("attach_dir", "RIGHT")).strip().upper()
        if attach not in ATTACH_DIRS:
            attach = "RIGHT"
        door_edge = str(data.get("door_edge", "BOTTOM")).strip().upper()
        if door_edge not in ATTACH_DIRS:
            door_edge = "BOTTOM"
        window_edge = str(data.get("window_edge", "TOP")).strip().upper()
        if window_edge not in ATTACH_DIRS:
            window_edge = "TOP"
        try:
            wall = float(data.get("wall_mm", 110.0))
        except (TypeError, ValueError):
            wall = 110.0
        if wall <= 0:
            wall = 110.0
        return cls(
            name=str(data.get("name", "Phòng")).strip() or "Phòng",
            length_mm=float(data.get("length_mm", 4000.0)),
            width_mm=float(data.get("width_mm", 3500.0)),
            height_mm=float(data.get("height_mm", 3000.0)),
            note=str(data.get("note", "")).strip(),
            wall_mm=wall,
            attach_dir=attach,
            door_edge=door_edge,
            window_edge=window_edge,
            anchor_room=str(data.get("anchor_room", "")).strip(),
        )


@dataclass
class ProjectData:
    project_name: str = "Du an moi"
    client_name: str = ""
    created_at: str = field(default_factory=lambda: datetime.now().strftime("%Y-%m-%d %H:%M"))
    stage: str = "SURVEY"
    brief: str = ""
    rooms: list[RoomMeasurement] = field(default_factory=list)
    site_photos: list[str] = field(default_factory=list)
    concept_notes: str = ""
    refs_3dnt: list[str] = field(default_factory=list)

    @property
    def slug(self) -> str:
        return slugify_name(self.project_name)

    def to_dict(self) -> dict[str, Any]:
        return {
            "project_name": self.project_name,
            "client_name": self.client_name,
            "created_at": self.created_at,
            "stage": self.stage,
            "brief": self.brief,
            "rooms": [r.to_dict() for r in self.rooms],
            "site_photos": list(self.site_photos),
            "concept_notes": self.concept_notes,
            "refs_3dnt": list(self.refs_3dnt),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ProjectData:
        raw_rooms = data.get("rooms", [])
        rooms = [
            RoomMeasurement.from_dict(r)
            for r in raw_rooms
            if isinstance(r, dict)
        ]
        stage = str(data.get("stage", "SURVEY")).upper()
        if stage not in STAGES:
            stage = "SURVEY"
        return cls(
            project_name=str(data.get("project_name", "Du an moi")).strip() or "Du an moi",
            client_name=str(data.get("client_name", "")).strip(),
            created_at=str(data.get("created_at", "")),
            stage=stage,
            brief=str(data.get("brief", "")),
            rooms=rooms,
            site_photos=[str(p) for p in data.get("site_photos", [])],
            concept_notes=str(data.get("concept_notes", "")),
            refs_3dnt=[str(p) for p in data.get("refs_3dnt", [])],
        )
