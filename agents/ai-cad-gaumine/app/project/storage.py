"""Persistent storage for 4-stage studio projects and site survey photos."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

from app.config import AppConfig

from .models import ProjectData, slugify_name


PHOTO_EXTENSIONS: frozenset[str] = frozenset({".jpg", ".jpeg", ".png", ".webp", ".bmp", ".pdf"})


def resolve_projects_dir(config: AppConfig | None = None, base_dir: Path | None = None) -> Path:
    if base_dir is not None:
        return base_dir
    if config is not None:
        return config.resolve_export_dir() / "PROJECTS"
    return Path("exports") / "PROJECTS"


def project_dir(project_name: str, projects_dir: Path) -> Path:
    return projects_dir / slugify_name(project_name)


def save_project(project: ProjectData, projects_dir: Path) -> Path:
    target_dir = project_dir(project.project_name, projects_dir)
    target_dir.mkdir(parents=True, exist_ok=True)
    json_path = target_dir / "project.json"
    json_path.write_text(
        json.dumps(project.to_dict(), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return json_path


def load_project(path: Path) -> ProjectData:
    json_path = path / "project.json" if path.is_dir() else path
    data = json.loads(json_path.read_text(encoding="utf-8"))
    return ProjectData.from_dict(data)


def list_projects(projects_dir: Path) -> list[ProjectData]:
    if not projects_dir.is_dir():
        return []
    result: list[ProjectData] = []
    for sub in sorted(projects_dir.iterdir()):
        json_path = sub / "project.json"
        if sub.is_dir() and json_path.is_file():
            try:
                result.append(load_project(json_path))
            except Exception:  # noqa: BLE001
                continue
    return result


def import_site_photos(
    project: ProjectData,
    photo_paths: list[Path | str],
    projects_dir: Path,
) -> list[str]:
    """Copy site survey photos into the project's site_photos folder."""
    photos_dir = project_dir(project.project_name, projects_dir) / "site_photos"
    photos_dir.mkdir(parents=True, exist_ok=True)
    added: list[str] = []
    for raw in photo_paths:
        src = Path(raw)
        if not src.is_file() or src.suffix.lower() not in PHOTO_EXTENSIONS:
            continue
        dest = photos_dir / src.name
        if src.resolve() != dest.resolve():
            shutil.copy2(src, dest)
        if src.name not in project.site_photos:
            project.site_photos.append(src.name)
        added.append(src.name)
    save_project(project, projects_dir)
    return added


def export_survey_report(project: ProjectData, projects_dir: Path) -> tuple[Path, Path]:
    """Export a clean survey summary sheet as both Markdown (.md) and Excel-friendly CSV (.csv)."""
    import csv

    target_dir = project_dir(project.project_name, projects_dir)
    target_dir.mkdir(parents=True, exist_ok=True)
    md_path = target_dir / "survey_report.md"
    csv_path = target_dir / "survey_report.csv"

    total_area = round(sum(r.area_m2 for r in project.rooms), 2)

    # Markdown report
    lines = [
        f"# PHIẾU KHẢO SÁT HIỆN TRẠNG — {project.project_name}",
        f"- **Khách hàng:** {project.client_name or '(Chưa nhập)'}",
        f"- **Ngày tạo:** {project.created_at}",
        f"- **Số phòng:** {len(project.rooms)} | **Tổng diện tích:** {total_area:.2f} m²",
        f"- **Ảnh / Frame video hiện trạng:** {len(project.site_photos)} file",
        "",
        "| STT | Tên phòng | Dài (mm) | Rộng (mm) | Cao (mm) | DT (m²) | Tường (mm) | Ghép | Ghi chú |",
        "|---:|---|---:|---:|---:|---:|---:|---|---|",
    ]
    for idx, r in enumerate(project.rooms, start=1):
        note_cell = r.note.replace("|", "/") if r.note else ""
        attach_cell = r.attach_dir if idx > 1 else "Gốc"
        lines.append(
            f"| {idx} | {r.name} | {r.length_mm:.0f} | {r.width_mm:.0f} | {r.height_mm:.0f} "
            f"| {r.area_m2:.2f} | {r.wall_mm:.0f} | {attach_cell} | {note_cell} |"
        )
    if project.site_photos:
        lines.append("")
        lines.append("## Danh sách ảnh hiện trạng (`site_photos/`)")
        for photo in project.site_photos:
            lines.append(f"- {photo}")
    md_path.write_text("\n".join(lines).strip() + "\n", encoding="utf-8")

    # Excel-ready CSV (UTF-8 with BOM)
    with csv_path.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f)
        writer.writerow([
            "STT", "Ten phong", "Dai (mm)", "Rong (mm)", "Cao (mm)",
            "Dien tich (m2)", "Tuong (mm)", "Huong ghep", "Ghi chu",
        ])
        for idx, r in enumerate(project.rooms, start=1):
            writer.writerow([
                idx,
                r.name,
                round(r.length_mm),
                round(r.width_mm),
                round(r.height_mm),
                r.area_m2,
                round(r.wall_mm),
                r.attach_dir if idx > 1 else "START",
                r.note,
            ])
        writer.writerow(["", "TONG CONG", "", "", "", total_area, "", "", f"{len(project.site_photos)} anh hien trang"])

    return md_path, csv_path

