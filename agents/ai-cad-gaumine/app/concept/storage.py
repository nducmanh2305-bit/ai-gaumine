"""Prompt builder, safe parser, and JSON/Markdown persistence for Concept packages."""

from __future__ import annotations

import json
import re
from pathlib import Path

from app.project.models import slugify_name

from .models import ConceptOption, ConceptPackage


def build_concept_prompt(
    project_name: str,
    project_type: str,
    brief: str,
    rooms_summary: str,
    iso_context: str = "",
    client_feedback: str = "",
) -> str:
    """Build a crisp Vietnamese prompt asking AI for 2 options (PA1 primary + PA2 secondary)."""
    parts = [
        "Bạn là Chủ trì Thiết kế Kiến trúc – Nội thất. Dựa vào ảnh hiện trạng/phác thảo (nếu có) và dữ liệu sau, "
        "hãy lập ĐÚNG 2 PHƯƠNG ÁN CONCEPT (KHÔNG chạy tool CAD, để actions=[]):",
        f"- Dự án: {project_name} ({project_type})",
    ]
    if brief.strip():
        parts.append(f"- Đề bài khách hàng: {brief.strip()}")
    if rooms_summary.strip():
        parts.append(f"- Số đo phòng:\n{rooms_summary.strip()}")
    if iso_context.strip():
        parts.append(f"- QUY CHUẨN ISO CÔNG TY (BẮT BUỘC TUÂN THỦ):\n{iso_context.strip()}")
    if client_feedback.strip():
        parts.append(
            f"- GÓP Ý / YÊU CẦU SỬA CỦA KHÁCH HÀNG:\n{client_feedback.strip()}\n"
            "  → Hãy phân tích thẳng thắn ưu/nhược điểm của yêu cầu sửa và xây dựng luận điểm thuyết phục khách."
        )
    parts.append(
        "Trong trường 'reasoning', BẮT BUỘC trả về 1 khối JSON thuần theo mẫu sau:\n"
        "```json\n"
        "{\n"
        '  "options": [\n'
        "    {\n"
        '      "code": "PA1",\n'
        '      "role": "Chính (Chủ trì đề xuất)",\n'
        '      "title": "Tên ngắn gọn PA1",\n'
        '      "functional_layout": "Tóm tắt bố trí công năng chính (1-2 câu ngắn)",\n'
        '      "moodboard_materials": "Tông màu + vật liệu chính (gỗ, đá, sơn, ánh sáng)",\n'
        '      "pros": ["Ưu điểm 1", "Ưu điểm 2"],\n'
        '      "cons": ["Nhược điểm 1"]\n'
        "    },\n"
        "    {\n"
        '      "code": "PA2",\n'
        '      "role": "Phụ (Đối chiếu)",\n'
        '      "title": "Tên ngắn gọn PA2",\n'
        '      "functional_layout": "Tóm tắt phương án đối chiếu (1-2 câu ngắn)",\n'
        '      "moodboard_materials": "Tông màu + vật liệu khác biệt",\n'
        '      "pros": ["Ưu điểm 1"],\n'
        '      "cons": ["Nhược điểm 1", "Nhược điểm 2"]\n'
        "    }\n"
        "  ],\n"
        '  "selected_base": "PA1",\n'
        '  "persuasion_script": "1-2 câu luận điểm thuyết phục khách chọn PA1 (tối ưu công năng/chi phí/độ bền)."\n'
        "}\n"
        "```"
    )
    return "\n".join(parts)


def parse_concept_reply(
    raw_text: str,
    project_name: str,
    project_type: str = "Đa công trình",
    version: str = "V1",
    brief: str = "",
    iso_note: str = "",
    client_feedback: str = "",
) -> ConceptPackage:
    """Parse AI reply into ConceptPackage with graceful fallback if JSON is absent."""
    parsed: dict | None = None
    # 1. Try fenced ```json ... ``` blocks first
    for m in re.finditer(r"```(?:json)?\s*(\{.*?\})\s*```", raw_text, flags=re.DOTALL):
        try:
            obj = json.loads(m.group(1))
            if isinstance(obj, dict) and isinstance(obj.get("options"), list):
                parsed = obj
                break
        except json.JSONDecodeError:
            continue

    # 2. Try bare unfenced JSON object containing "options"
    if parsed is None:
        decoder = json.JSONDecoder()
        for m in re.finditer(r"\{\s*\"options\"\s*:", raw_text):
            try:
                obj, _ = decoder.raw_decode(raw_text[m.start():])
                if isinstance(obj, dict) and isinstance(obj.get("options"), list):
                    parsed = obj
                    break
            except json.JSONDecodeError:
                continue

    if parsed is None:
        clean = raw_text.strip()
        # Never dump raw/truncated JSON into the Moodboard card
        if clean.startswith("{") or '"options"' in clean or '"functional_layout"' in clean:
            title_m = re.search(r'"title"\s*:\s*"([^"]+)', clean)
            layout_m = re.search(r'"functional_layout"\s*:\s*"([^"]+)', clean)
            mat_m = re.search(r'"moodboard_materials"\s*:\s*"([^"]+)', clean)
            pa1_title = title_m.group(1).strip() if title_m else "Phương án chính (Đề xuất)"
            pa1_layout = (
                layout_m.group(1).strip()
                if layout_m
                else "Phản hồi AI bị cắt ngắn chưa đúng định dạng — hãy bấm tạo lại."
            )
            pa1_mat = mat_m.group(1).strip() if mat_m else "Cập nhật vật liệu theo bộ ISO công ty."
        else:
            pa1_title = "Phương án chính (Đề xuất)"
            pa1_layout = clean[:240] or "Chưa có phản hồi từ AI — hãy kiểm tra kết nối AI hoặc nhập nội dung thủ công."
            pa1_mat = "Cập nhật vật liệu theo bộ ISO công ty."
        options = [
            ConceptOption(
                code="PA1",
                title=pa1_title,
                role="Chính (Chủ trì đề xuất)",
                functional_layout=pa1_layout,
                moodboard_materials=pa1_mat,
                pros=["Tối ưu công năng theo đề bài"],
                cons=["Cần rà soát kích thước thực tế trên CAD"],
            ),
            ConceptOption(
                code="PA2",
                title="Phương án phụ (Đối chiếu)",
                role="Phụ (Đối chiếu)",
                functional_layout="Phương án mở rộng để so sánh với PA1 khi trình bày khách.",
                moodboard_materials="Biến thể vật liệu / tông màu tương phản.",
                pros=["Tạo thêm lựa chọn cho khách"],
                cons=["Chi phí / thi công có thể cao hơn PA1"],
            ),
        ]
        return ConceptPackage(
            project_name=project_name,
            project_type=project_type,
            version=version,
            client_brief=brief,
            iso_note=iso_note,
            options=options,
            selected_base="PA1",
            persuasion_script="PA1 là phương án base cân bằng nhất giữa công năng, thẩm mỹ và chi phí thi công.",
            client_feedback=client_feedback,
        )

    options = [
        ConceptOption.from_dict(o, f"PA{i}")
        for i, o in enumerate(parsed.get("options", [])[:2], start=1)
        if isinstance(o, dict)
    ]
    if len(options) == 1:
        options.append(
            ConceptOption(
                code="PA2",
                title="Phương án phụ (Đối chiếu)",
                role="Phụ (Đối chiếu)",
                functional_layout="Biến thể đối chiếu với PA1.",
            )
        )
    selected = str(parsed.get("selected_base") or "PA1").upper()
    if selected not in {"PA1", "PA2"}:
        selected = "PA1"

    return ConceptPackage(
        project_name=project_name,
        project_type=project_type,
        version=version,
        client_brief=brief,
        iso_note=iso_note,
        options=options,
        selected_base=selected,
        persuasion_script=str(parsed.get("persuasion_script", "")).strip(),
        client_feedback=client_feedback,
    )


def format_concept_markdown(pkg: ConceptPackage) -> str:
    """Format a compact 1-page Lead Architect presentation sheet."""
    status_vi = "ĐÃ CHỐT BASE" if pkg.status == "APPROVED" else "CHỜ DUYỆT"
    lines = [
        f"# CONCEPT {pkg.version} — {pkg.project_name}",
        f"- **Loại công trình:** {pkg.project_type} | **Trạng thái:** {status_vi} | **Base:** `{pkg.selected_base}`",
        f"- **Ngày tạo:** {pkg.created_at}",
    ]
    if pkg.client_brief:
        lines.append(f"- **Đề bài:** {pkg.client_brief}")
    if pkg.iso_note:
        lines.append(f"- **Căn cứ ISO:** {pkg.iso_note}")
    if pkg.client_feedback:
        lines.append(f"- **Góp ý khách:** {pkg.client_feedback}")
    lines.append("")
    for opt in pkg.options:
        tag = " ⭐ BASE" if opt.code == pkg.selected_base else ""
        lines.append(f"## {opt.code} — {opt.title} ({opt.role}){tag}")
        lines.append(f"- **Mặt bằng công năng:** {opt.functional_layout}")
        lines.append(f"- **Moodboard vật liệu:** {opt.moodboard_materials}")
        if opt.pros:
            lines.append("- **Ưu điểm:** " + "; ".join(opt.pros))
        if opt.cons:
            lines.append("- **Nhược điểm:** " + "; ".join(opt.cons))
        lines.append("")
    if pkg.persuasion_script:
        lines.append("## Luận điểm thuyết phục khách hàng")
        lines.append(pkg.persuasion_script)
    return "\n".join(lines).strip() + "\n"


def save_concept_package(pkg: ConceptPackage, concepts_dir: Path) -> tuple[Path, Path]:
    """Save ConceptPackage JSON and Markdown summary side by side."""
    concepts_dir.mkdir(parents=True, exist_ok=True)
    stem = f"{slugify_name(pkg.project_name)}_concept_{pkg.version.lower()}"
    json_path = concepts_dir / f"{stem}.json"
    md_path = concepts_dir / f"{stem}.md"
    json_path.write_text(
        json.dumps(pkg.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8"
    )
    md_path.write_text(format_concept_markdown(pkg), encoding="utf-8")
    return json_path, md_path


def list_concept_packages(concepts_dir: Path) -> list[ConceptPackage]:
    if not concepts_dir.is_dir():
        return []
    items: list[ConceptPackage] = []
    for p in sorted(concepts_dir.glob("*_concept_v*.json")):
        try:
            items.append(ConceptPackage.from_dict(json.loads(p.read_text(encoding="utf-8"))))
        except Exception:  # noqa: BLE001
            continue
    return items


def copy_concept_swatches(
    swatch_paths: list[Path | str],
    concepts_dir: Path,
    project_name: str = "",
) -> list[str]:
    """Copy selected material swatch images into CONCEPTS/swatches/[<project_slug>/] and return stored paths."""
    import shutil

    sw_dir = concepts_dir / "swatches"
    if project_name.strip():
        sw_dir = sw_dir / slugify_name(project_name)
    sw_dir.mkdir(parents=True, exist_ok=True)
    saved: list[str] = []
    for raw in swatch_paths[:6]:
        src = Path(raw)
        if not src.is_file():
            continue
        dest = sw_dir / src.name
        if src.resolve() != dest.resolve():
            shutil.copy2(src, dest)
        saved.append(str(dest))
    return saved


def diff_concept_packages(old_pkg: ConceptPackage, new_pkg: ConceptPackage) -> str:
    """Summarize key changes between two Concept versions in concise Vietnamese."""
    lines = [f"SO SÁNH CONCEPT {old_pkg.version} → {new_pkg.version} ({new_pkg.project_name})"]
    changes = 0
    if old_pkg.status != new_pkg.status:
        lines.append(f"- Trạng thái: {old_pkg.status} → {new_pkg.status}")
        changes += 1
    if old_pkg.selected_base != new_pkg.selected_base:
        lines.append(f"- Phương án Base: {old_pkg.selected_base} → {new_pkg.selected_base}")
        changes += 1
    if old_pkg.client_feedback != new_pkg.client_feedback and new_pkg.client_feedback:
        lines.append(f"- Góp ý khách mới: {new_pkg.client_feedback}")
        changes += 1
    if len(old_pkg.swatch_files) != len(new_pkg.swatch_files):
        lines.append(f"- Ảnh vật liệu (swatch): {len(old_pkg.swatch_files)} → {len(new_pkg.swatch_files)} ảnh")
        changes += 1

    old_opts = {o.code: o for o in old_pkg.options}
    for new_o in new_pkg.options:
        old_o = old_opts.get(new_o.code)
        if old_o is None:
            lines.append(f"- Thêm mới {new_o.code}: {new_o.title}")
            changes += 1
            continue
        if old_o.title != new_o.title:
            lines.append(f"- {new_o.code} đổi tên: '{old_o.title}' → '{new_o.title}'")
            changes += 1
        if old_o.functional_layout != new_o.functional_layout:
            lines.append(f"- {new_o.code} cập nhật mặt bằng công năng.")
            changes += 1
        if old_o.moodboard_materials != new_o.moodboard_materials:
            lines.append(f"- {new_o.code} cập nhật moodboard vật liệu.")
            changes += 1

    if changes == 0:
        lines.append("→ Không có thay đổi nội dung đáng kể giữa 2 bản.")
    return "\n".join(lines)


def delete_concept_package(pkg: ConceptPackage, concepts_dir: Path) -> int:
    """Remove JSON, Markdown, PNG, and PDF files for a specific Concept version."""
    stem = f"{slugify_name(pkg.project_name)}_concept_{pkg.version.lower()}"
    removed = 0
    for ext in (".json", ".md", ".png", ".pdf"):
        p = concepts_dir / f"{stem}{ext}"
        if p.is_file():
            try:
                p.unlink()
                removed += 1
            except OSError:
                continue
    return removed
