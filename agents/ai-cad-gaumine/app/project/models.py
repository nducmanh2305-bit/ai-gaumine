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
    x_mm: float | None = None
    y_mm: float | None = None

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

        def _opt_float(key: str) -> float | None:
            raw = data.get(key)
            if raw is None or raw == "":
                return None
            try:
                return float(raw)
            except (TypeError, ValueError):
                return None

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
            x_mm=_opt_float("x_mm"),
            y_mm=_opt_float("y_mm"),
        )


def qcvn_max_coverage_pct(area_m2: float) -> float:
    """Max pure building coverage (%) for individual houses per QCVN 01:2021/BXD (Table 2.8)."""
    if area_m2 <= 0:
        return 0.0
    points: tuple[tuple[float, float], ...] = (
        (90.0, 100.0),
        (100.0, 90.0),
        (200.0, 70.0),
        (300.0, 60.0),
        (500.0, 50.0),
        (1000.0, 40.0),
    )
    if area_m2 <= points[0][0]:
        return points[0][1]
    if area_m2 >= points[-1][0]:
        return points[-1][1]
    for (a0, p0), (a1, p1) in zip(points, points[1:]):
        if a0 <= area_m2 <= a1:
            t = (area_m2 - a0) / (a1 - a0)
            return round(p0 + (p1 - p0) * t, 1)
    return 40.0


@dataclass
class PlotInfo:
    """Rectangular land plot / Sổ đỏ metadata for new-build residential projects."""

    length_mm: float = 0.0
    width_mm: float = 0.0
    target_build_m2: float = 0.0
    floors: int = 1
    front_setback_mm: float = 0.0
    rear_setback_mm: float = 0.0
    frontage_edge: str = "BOTTOM"
    note: str = ""

    @property
    def is_set(self) -> bool:
        return self.length_mm > 0 and self.width_mm > 0

    @property
    def area_m2(self) -> float:
        if not self.is_set:
            return 0.0
        return round((self.length_mm * self.width_mm) / 1_000_000.0, 2)

    @property
    def max_coverage_pct(self) -> float:
        return qcvn_max_coverage_pct(self.area_m2)

    @property
    def max_build_m2(self) -> float:
        if not self.is_set:
            return 0.0
        return round(self.area_m2 * self.max_coverage_pct / 100.0, 2)

    @property
    def coverage_pct(self) -> float:
        if self.area_m2 <= 0 or self.target_build_m2 <= 0:
            return 0.0
        return round((self.target_build_m2 / self.area_m2) * 100.0, 1)

    @property
    def is_coverage_valid(self) -> bool:
        if self.area_m2 <= 0 or self.target_build_m2 <= 0:
            return True
        return self.coverage_pct <= self.max_coverage_pct + 0.05

    @property
    def total_floor_m2(self) -> float:
        if self.target_build_m2 <= 0:
            return 0.0
        return round(self.target_build_m2 * max(1, self.floors), 2)

    @property
    def yard_m2(self) -> float:
        if self.area_m2 <= 0:
            return 0.0
        return round(max(0.0, self.area_m2 - max(0.0, self.target_build_m2)), 2)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> PlotInfo:
        def _num(key: str) -> float:
            try:
                v = float(data.get(key, 0.0))
            except (TypeError, ValueError):
                return 0.0
            return v if v > 0 else 0.0

        try:
            floors = max(1, int(data.get("floors", 1)))
        except (TypeError, ValueError):
            floors = 1

        edge = str(data.get("frontage_edge", "BOTTOM")).strip().upper()
        if edge not in ATTACH_DIRS:
            edge = "BOTTOM"

        return cls(
            length_mm=_num("length_mm"),
            width_mm=_num("width_mm"),
            target_build_m2=_num("target_build_m2"),
            floors=floors,
            front_setback_mm=_num("front_setback_mm"),
            rear_setback_mm=_num("rear_setback_mm"),
            frontage_edge=edge,
            note=str(data.get("note", "")).strip(),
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
    plot: PlotInfo = field(default_factory=PlotInfo)
    project_mode: str = "NEW"  # "NEW" (Xây mới) or "RENOVATE" (Cải tạo)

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
            "plot": self.plot.to_dict(),
            "project_mode": self.project_mode,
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
        raw_plot = data.get("plot")
        plot = PlotInfo.from_dict(raw_plot) if isinstance(raw_plot, dict) else PlotInfo()
        raw_mode = str(data.get("project_mode", "")).strip().upper()
        if raw_mode in ("NEW", "RENOVATE"):
            mode = raw_mode
        else:
            mode = "NEW" if plot.is_set else "RENOVATE"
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
            plot=plot,
            project_mode=mode,
        )


def build_concept_handoff_summary(project: ProjectData) -> str:
    """Build a concise Vietnamese summary from Tab 1 (Xây mới / Cải tạo) to seed Tab 2 Concept."""
    lines: list[str] = []
    header = f"Dự án: {project.project_name}"
    if project.client_name:
        header += f" | KH: {project.client_name}"
    lines.append(header)

    if project.project_mode == "NEW":
        p = project.plot
        lines.append("Hạng mục: Xây mới")
        if p.is_set:
            line = f"Khu đất: {p.length_mm / 1000.0:.2f}×{p.width_mm / 1000.0:.2f}m = {p.area_m2:.1f} m²"
            if p.target_build_m2 > 0:
                chk = "đạt QCVN" if p.is_coverage_valid else f"vượt QCVN {p.max_coverage_pct:.0f}%"
                line += f" | XD: {p.target_build_m2:.1f} m² ({p.coverage_pct:.1f}%, {chk}) | Sân: {p.yard_m2:.1f} m²"
            else:
                line += f" | Max QCVN: {p.max_build_m2:.1f} m² ({p.max_coverage_pct:.0f}%)"
            lines.append(line)
            if p.front_setback_mm > 0 or p.rear_setback_mm > 0:
                lines.append(
                    f"Mặt tiền: {p.frontage_edge} | Lùi trước: {p.front_setback_mm / 1000.0:g}m • Lùi sau: {p.rear_setback_mm / 1000.0:g}m"
                )
            if p.floors > 1:
                san = f" | Tổng sàn ≈ {p.total_floor_m2:.1f} m²" if p.total_floor_m2 > 0 else ""
                lines.append(f"Quy mô: {p.floors} tầng{san}")
            if p.note:
                lines.append(f"Ghi chú đất: {p.note}")
        if project.rooms:
            total = round(sum(r.area_m2 for r in project.rooms), 2)
            lines.append(f"MB gợi ý ({len(project.rooms)} phòng, tổng {total:.1f} m²):")
            for r in project.rooms[:8]:
                extra = f" — {r.note}" if r.note else ""
                lines.append(f"- {r.name}: {r.length_mm / 1000.0:.2f}×{r.width_mm / 1000.0:.2f}m ({r.area_m2:.1f} m²){extra}")
    else:
        total = round(sum(r.area_m2 for r in project.rooms), 2)
        lines.append(f"Hạng mục: Cải tạo ({len(project.rooms)} phòng, tổng {total:.1f} m²)")
        for r in project.rooms[:8]:
            extra = f" — {r.note}" if r.note else ""
            lines.append(f"- {r.name}: {r.length_mm / 1000.0:.2f}×{r.width_mm / 1000.0:.2f}m ({r.area_m2:.1f} m²){extra}")

    if project.site_photos:
        lines.append(f"File hiện trạng đính kèm: {len(project.site_photos)} file")
    lines.append("Yêu cầu công năng / phong cách / ngân sách: ...")
    return "\n".join(lines)
