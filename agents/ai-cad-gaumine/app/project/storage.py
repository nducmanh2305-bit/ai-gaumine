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

    if project.plot.is_set or (project.project_mode == "NEW" and not project.rooms):
        p = project.plot
        qcvn_txt = (
            "Dat" if p.is_coverage_valid else f"VUOT QCVN {p.max_coverage_pct:.0f}%"
        ) if p.target_build_m2 > 0 else f"Max QCVN {p.max_coverage_pct:.0f}%"
        lines = [
            f"# PHIẾU KHẢO SÁT KHU ĐẤT — {project.project_name}",
            f"- **Hạng mục:** Xây mới",
            f"- **Khách hàng:** {project.client_name or '(Chưa nhập)'}",
            f"- **Ngày tạo:** {project.created_at}",
            f"- **File đính kèm hiện trạng:** {len(project.site_photos)} file",
            "",
            "| Hạng mục | Giá trị | Ghi chú |",
            "|---|---:|---|",
            f"| Chiều dài đất | {p.length_mm / 1000.0:.2f} m | {p.length_mm:.0f} mm |",
            f"| Chiều rộng đất | {p.width_mm / 1000.0:.2f} m | {p.width_mm:.0f} mm |",
            f"| Diện tích đất | {p.area_m2:.2f} m² | Chữ nhật |",
            f"| Diện tích XD | {p.target_build_m2:.2f} m² | {p.coverage_pct:.1f}% ({qcvn_txt}) |",
            f"| Tối đa theo QCVN 01:2021 | {p.max_build_m2:.2f} m² | {p.max_coverage_pct:.1f}% |",
            f"| Diện tích sân / còn lại | {p.yard_m2:.2f} m² | — |",
            f"| Số tầng | {p.floors} | Tổng sàn ≈ {p.total_floor_m2:.2f} m² |",
            f"| Mặt tiền | {p.frontage_edge} | Lùi trước {p.front_setback_mm / 1000.0:g}m • Lùi sau {p.rear_setback_mm / 1000.0:g}m |",
        ]
        if p.note:
            lines.append("")
            lines.append(f"**Ghi chú đất:** {p.note}")
        if project.rooms:
            total_rooms = round(sum(r.area_m2 for r in project.rooms), 2)
            lines.extend([
                "",
                f"## Mặt bằng gợi ý ({len(project.rooms)} phòng, tổng {total_rooms:.2f} m²)",
                "",
                "| STT | Tên phòng | Dài (mm) | Rộng (mm) | Cao (mm) | DT (m²) | X (mm) | Y (mm) | Ghi chú |",
                "|---:|---|---:|---:|---:|---:|---:|---:|---|",
            ])
            for idx, r in enumerate(project.rooms, start=1):
                note_cell = r.note.replace("|", "/") if r.note else ""
                x_cell = f"{r.x_mm:.0f}" if r.x_mm is not None else ""
                y_cell = f"{r.y_mm:.0f}" if r.y_mm is not None else ""
                lines.append(
                    f"| {idx} | {r.name} | {r.length_mm:.0f} | {r.width_mm:.0f} | {r.height_mm:.0f} "
                    f"| {r.area_m2:.2f} | {x_cell} | {y_cell} | {note_cell} |"
                )
        if project.site_photos:
            lines.append("")
            lines.append("## Danh sách file hiện trạng (`site_photos/`)")
            for photo in project.site_photos:
                lines.append(f"- {photo}")
        md_path.write_text("\n".join(lines).strip() + "\n", encoding="utf-8")

        with csv_path.open("w", newline="", encoding="utf-8-sig") as f:
            writer = csv.writer(f)
            writer.writerow(["Hang muc", "Gia tri", "Ghi chu"])
            writer.writerow(["Ten du an", project.project_name, "Xay moi"])
            writer.writerow(["Khach hang", project.client_name, project.created_at])
            writer.writerow(["Chieu dai dat (m)", round(p.length_mm / 1000.0, 2), f"{p.length_mm:.0f} mm"])
            writer.writerow(["Chieu rong dat (m)", round(p.width_mm / 1000.0, 2), f"{p.width_mm:.0f} mm"])
            writer.writerow(["Dien tich dat (m2)", p.area_m2, ""])
            writer.writerow(["Dien tich XD (m2)", p.target_build_m2, f"{p.coverage_pct:.1f}% ({qcvn_txt})"])
            writer.writerow(["Toi da QCVN 01:2021 (m2)", p.max_build_m2, f"{p.max_coverage_pct:.1f}%"])
            writer.writerow(["Dien tich san (m2)", p.yard_m2, ""])
            writer.writerow(["So tang", p.floors, f"Tong san ~ {p.total_floor_m2:.2f} m2"])
            writer.writerow(["Mat tien / Lui", p.frontage_edge, f"Truoc {p.front_setback_mm:.0f} mm | Sau {p.rear_setback_mm:.0f} mm"])
            if p.note:
                writer.writerow(["Ghi chu dat", p.note, ""])
            writer.writerow(["File dinh kem", len(project.site_photos), "; ".join(project.site_photos)])
            if project.rooms:
                writer.writerow([])
                writer.writerow(["STT", "Ten phong", "Dai (mm)", "Rong (mm)", "Cao (mm)", "Dien tich (m2)", "X (mm)", "Y (mm)", "Ghi chu"])
                for idx, r in enumerate(project.rooms, start=1):
                    writer.writerow([
                        idx,
                        r.name,
                        round(r.length_mm),
                        round(r.width_mm),
                        round(r.height_mm),
                        r.area_m2,
                        "" if r.x_mm is None else round(r.x_mm),
                        "" if r.y_mm is None else round(r.y_mm),
                        r.note,
                    ])
        return md_path, csv_path

    total_area = round(sum(r.area_m2 for r in project.rooms), 2)

    # Markdown report
    lines = [
        f"# PHIẾU KHẢO SÁT HIỆN TRẠNG — {project.project_name}",
        f"- **Khách hàng:** {project.client_name or '(Chưa nhập)'}",
        f"- **Ngày tạo:** {project.created_at}",
        f"- **Số phòng:** {len(project.rooms)} | **Tổng diện tích:** {total_area:.2f} m²",
        f"- **File hiện trạng:** {len(project.site_photos)} file",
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
        lines.append("## Danh sách file hiện trạng (`site_photos/`)")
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
        writer.writerow(["", "TONG CONG", "", "", "", total_area, "", "", f"{len(project.site_photos)} file hien trang"])

    return md_path, csv_path

