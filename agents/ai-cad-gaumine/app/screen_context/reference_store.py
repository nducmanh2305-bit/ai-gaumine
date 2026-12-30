"""Local reference repository for 3DNT PDF, SketchUp (.skp), and 3D render images."""

from __future__ import annotations

import json
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any


SUPPORTED_EXTENSIONS: frozenset[str] = frozenset(
    {".pdf", ".skp", ".dwg", ".png", ".jpg", ".jpeg", ".webp", ".txt", ".md"}
)


def default_reference_dir() -> Path:
    return Path(__file__).resolve().parent.parent.parent / "data" / "references"


def _manifest_path(store_dir: Path) -> Path:
    return store_dir / "manifest.json"


def _load_manifest(store_dir: Path) -> list[dict[str, Any]]:
    path = _manifest_path(store_dir)
    if not path.is_file():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except (OSError, json.JSONDecodeError):
        return []


def _save_manifest(store_dir: Path, items: list[dict[str, Any]]) -> None:
    store_dir.mkdir(parents=True, exist_ok=True)
    _manifest_path(store_dir).write_text(
        json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def _extract_pdf_text_snippet(pdf_path: Path, max_chars: int = 1200) -> str:
    """Best-effort PDF text extraction using pypdf when installed."""
    try:
        from pypdf import PdfReader  # type: ignore[import-untyped]

        reader = PdfReader(str(pdf_path))
        chunks: list[str] = []
        for page in reader.pages[:6]:
            txt = (page.extract_text() or "").strip()
            if txt:
                chunks.append(txt)
            if sum(len(c) for c in chunks) >= max_chars:
                break
        return "\n".join(chunks)[:max_chars].strip()
    except Exception:  # noqa: BLE001
        return ""


def _classify_kind(ext: str) -> str:
    if ext == ".pdf":
        return "PDF_3DNT"
    if ext == ".skp":
        return "SKETCHUP_3D"
    if ext == ".dwg":
        return "DWG_ISO"
    if ext in {".png", ".jpg", ".jpeg", ".webp"}:
        return "IMAGE_3D"
    return "NOTE"


def add_reference_files(
    paths: list[Path | str],
    note: str = "",
    store_dir: Path | None = None,
) -> list[dict[str, Any]]:
    """Copy supported 3DNT/SU reference files into the local store and index metadata."""
    base = store_dir or default_reference_dir()
    base.mkdir(parents=True, exist_ok=True)
    items = _load_manifest(base)
    added: list[dict[str, Any]] = []
    ts = datetime.now().strftime("%Y-%m-%d %H:%M")

    for raw in paths:
        src = Path(raw)
        if not src.is_file():
            continue
        ext = src.suffix.lower()
        if ext not in SUPPORTED_EXTENSIONS:
            continue
        dest = base / src.name
        if src.resolve() != dest.resolve():
            shutil.copy2(src, dest)
        excerpt = ""
        if ext == ".pdf":
            excerpt = _extract_pdf_text_snippet(dest)
        elif ext in {".txt", ".md"}:
            try:
                excerpt = dest.read_text(encoding="utf-8", errors="ignore")[:1200].strip()
            except OSError:
                excerpt = ""

        entry: dict[str, Any] = {
            "name": src.name,
            "kind": _classify_kind(ext),
            "size_kb": round(dest.stat().st_size / 1024.0, 1),
            "added_at": ts,
            "note": note.strip(),
            "excerpt": excerpt,
        }
        items = [x for x in items if x.get("name") != entry["name"]]
        items.append(entry)
        added.append(entry)

    _save_manifest(base, items)
    return added


def list_references(store_dir: Path | None = None) -> list[dict[str, Any]]:
    return _load_manifest(store_dir or default_reference_dir())


def clear_references(store_dir: Path | None = None) -> None:
    base = store_dir or default_reference_dir()
    if base.is_dir():
        for entry in base.iterdir():
            if entry.is_file():
                try:
                    entry.unlink()
                except OSError:
                    pass
    _save_manifest(base, [])


def build_reference_context(store_dir: Path | None = None, max_chars: int = 2000) -> str:
    """Format stored 3DNT PDF / SketchUp metadata & notes as concise prompt context."""
    items = list_references(store_dir)
    if not items:
        return ""
    lines = ["[KHO THAM CHIẾU 3DNT / 3D SKETCHUP LÀM CĂN CỨ THIẾT KẾ]:"]
    for item in items:
        kind = item.get("kind", "FILE")
        name = item.get("name", "")
        note = str(item.get("note", "")).strip()
        excerpt = str(item.get("excerpt", "")).strip()
        row = f"- ({kind}) {name}"
        if note:
            row += f" | Ghi chú: {note}"
        lines.append(row)
        if excerpt:
            short = " ".join(excerpt.split())[:350]
            lines.append(f"  Trích nội dung: {short}")
    return "\n".join(lines)[:max_chars].strip()


def _read_dwg_via_readonly_com(dwg_path: Path) -> tuple[list[tuple[str, int]], list[str], str] | None:
    """Open a .dwg read-only in AutoCAD COM, read layers/blocks/units, and close without saving."""
    import sys

    if sys.platform != "win32":
        return None
    try:
        import pythoncom  # type: ignore[import-untyped]
        import win32com.client  # type: ignore[import-untyped]

        pythoncom.CoInitialize()
        app = win32com.client.GetActiveObject("AutoCAD.Application")
        doc = app.Documents.Open(str(dwg_path.resolve()), True)
        try:
            layers: list[tuple[str, int]] = []
            for i in range(doc.Layers.Count):
                ly = doc.Layers.Item(i)
                layers.append((str(ly.Name), int(ly.Color)))
            blocks: list[str] = []
            for i in range(doc.Blocks.Count):
                blk = doc.Blocks.Item(i)
                bname = str(blk.Name)
                if not bname.startswith("*"):
                    blocks.append(bname)
            units = str(doc.GetVariable("INSUNITS"))
            return layers, blocks, units
        finally:
            try:
                doc.Close(False)
            except Exception:  # noqa: BLE001
                pass
    except Exception:  # noqa: BLE001
        return None


def import_iso_from_dwg(
    dwg_path: Path | str,
    cad: Any | None = None,
    iso_dir: Path | None = None,
) -> tuple[bool, str]:
    """Import a .dwg directly into the company ISO store and extract Layer/Block standards."""
    src = Path(dwg_path)
    if not src.is_file() or src.suffix.lower() != ".dwg":
        return False, f"File không hợp lệ hoặc không phải .dwg: {src}"

    base = iso_dir or default_reference_dir()
    add_reference_files([src], note="Bản vẽ ISO gốc (.dwg)", store_dir=base)

    layers: list[tuple[str, int]] = []
    blocks: list[str] = []
    units_note = ""

    # 1. Reuse active connected CAD adapter if the chosen file is already active
    if cad is not None and getattr(cad, "is_connected", lambda: False)():
        try:
            state = cad.get_drawing_state()
            if state.drawing_name.lower() == src.name.lower():
                layers = [(ly.name, int(ly.color_index)) for ly in state.layers]
                blocks = list(state.block_names)
                if not blocks:
                    blocks = [b.name for b in cad.count_blocks()]
        except Exception:  # noqa: BLE001
            pass

    # 2. Otherwise try opening read-only in AutoCAD COM on Windows
    if not layers:
        com_data = _read_dwg_via_readonly_com(src)
        if com_data is not None:
            layers, blocks, units_note = com_data

    if not layers and not blocks:
        return (
            True,
            f"Đã lưu '{src.name}' vào Kho ISO công ty.\n"
            "Chưa đọc được Layer/Block tự động vì AutoCAD chưa mở — "
            "bấm 'Mở AutoCAD' rồi chọn lại file .dwg này để trích xuất chuẩn Layer/Block.",
        )

    lines = [
        f"# QUY CHUẨN ISO TRÍCH TỪ {src.name}",
        f"- Tổng Layer: {len(layers)} | Tổng Block chuẩn: {len(blocks)}",
    ]
    if units_note:
        lines.append(f"- INSUNITS: {units_note}")
    lines.append("")
    lines.append("## Danh sách Layer & Màu (ACI)")
    for name, color_idx in layers[:120]:
        lines.append(f"- {name} (màu {color_idx})")
    if blocks:
        lines.append("")
        lines.append("## Danh sách Block chuẩn")
        for bname in blocks[:120]:
            lines.append(f"- {bname}")

    md_path = base / f"{src.stem}_iso.md"
    md_path.write_text("\n".join(lines).strip() + "\n", encoding="utf-8")
    add_reference_files([md_path], note=f"Trích Layer/Block từ {src.name}", store_dir=base)
    return (
        True,
        f"Đã nạp ISO từ '{src.name}'!\n"
        f"- Trích được {len(layers)} Layer và {len(blocks)} Block chuẩn.\n"
        f"- Đã lưu quy chuẩn tại: {md_path.name}",
    )


def get_reference_image_paths(store_dir: Path | None = None) -> list[Path]:
    """Return paths of all image files stored inside the given reference repository."""
    base = store_dir or default_reference_dir()
    if not base.is_dir():
        return []
    exts = {".png", ".jpg", ".jpeg", ".webp"}
    return sorted(p for p in base.iterdir() if p.is_file() and p.suffix.lower() in exts)


def extract_pdf_page_images(
    pdf_path: Path | str,
    store_dir: Path,
    max_pages: int = 8,
    dpi: int = 120,
) -> tuple[bool, list[Path], str]:
    """Extract rendered pages (via pdftoppm) or embedded images (via pypdf) from a 3DNT PDF."""
    import subprocess

    src = Path(pdf_path)
    if not src.is_file() or src.suffix.lower() != ".pdf":
        return False, [], f"File không phải PDF hợp lệ: {src.name}"

    store_dir.mkdir(parents=True, exist_ok=True)
    stem = src.stem[:24]
    extracted: list[Path] = []

    # 1. Prefer Poppler pdftoppm for crisp full-page renders
    pdftoppm = shutil.which("pdftoppm")
    if pdftoppm:
        prefix = store_dir / f"{stem}_p"
        try:
            subprocess.run(
                [
                    pdftoppm,
                    "-jpeg",
                    "-r",
                    str(dpi),
                    "-l",
                    str(max_pages),
                    str(src),
                    str(prefix),
                ],
                capture_output=True,
                text=True,
                timeout=90,
                check=False,
            )
            extracted = sorted(store_dir.glob(f"{stem}_p-*.jpg"))
        except Exception:  # noqa: BLE001
            extracted = []

    # 2. Fallback: extract embedded images using pypdf if available
    if not extracted:
        try:
            from pypdf import PdfReader  # type: ignore[import-untyped]

            reader = PdfReader(str(src))
            for p_idx, page in enumerate(reader.pages[:max_pages], start=1):
                for i_idx, img_file in enumerate(page.images, start=1):
                    ext = Path(img_file.name).suffix.lower() or ".png"
                    if ext not in {".png", ".jpg", ".jpeg", ".webp"}:
                        ext = ".png"
                    out_p = store_dir / f"{stem}_p{p_idx:02d}_{i_idx:02d}{ext}"
                    out_p.write_bytes(img_file.data)
                    extracted.append(out_p)
        except Exception:  # noqa: BLE001
            extracted = []

    if not extracted:
        return (
            False,
            [],
            f"Chưa tách được ảnh từ '{src.name}' (thiếu pdftoppm hoặc pypdf).\n"
            "Hãy cài pypdf (pip install pypdf) hoặc Poppler rồi thử lại.",
        )

    add_reference_files(extracted, note=f"Trang ảnh từ {src.name}", store_dir=store_dir)
    return (
        True,
        extracted,
        f"Đã tách {len(extracted)} ảnh trang từ PDF 3DNT '{src.name}'.",
    )


def remove_reference_file(name: str, store_dir: Path | None = None) -> bool:
    """Remove a single file and its manifest entry from a reference store."""
    base = store_dir or default_reference_dir()
    target_name = Path(name).name
    items = _load_manifest(base)
    kept = [x for x in items if x.get("name") != target_name]
    removed = len(kept) != len(items)
    fp = base / target_name
    if fp.is_file():
        try:
            fp.unlink()
            removed = True
        except OSError:
            pass
    _save_manifest(base, kept)
    return removed


def export_3dnt_brief(
    project_name: str,
    rooms: list[Any],
    store_dir: Path,
    concept_pkg: Any | None = None,
    client_note: str = "",
) -> Path:
    """Generate a concise Markdown handoff brief (3dnt_brief.md) for the 3D artist."""
    store_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().strftime("%Y-%m-%d %H:%M")
    lines = [
        f"# BRIEF BÀN GIAO VẼ 3DNT — {project_name}",
        f"- **Cập nhật:** {ts}",
    ]
    if client_note.strip():
        lines.append(f"- **Ghi chú chung:** {client_note.strip()}")

    lines.append("\n## 1. Diện tích & Hiện trạng (từ Tab 1)")
    if rooms:
        total_area = sum(float(getattr(r, "area_m2", 0.0)) for r in rooms)
        lines.append(f"- **Số phòng:** {len(rooms)} | **Tổng diện tích:** {total_area:.1f} m²")
        for r in rooms:
            r_name = getattr(r, "name", "Phòng")
            l_mm = float(getattr(r, "length_mm", 0.0))
            w_mm = float(getattr(r, "width_mm", 0.0))
            h_mm = float(getattr(r, "height_mm", 0.0))
            area = float(getattr(r, "area_m2", 0.0))
            note = str(getattr(r, "note", "")).strip()
            suffix = f" ({note})" if note else ""
            lines.append(f"  - **{r_name}:** {l_mm:.0f} × {w_mm:.0f} × {h_mm:.0f} mm ({area:.1f} m²){suffix}")
    else:
        lines.append("- *(Chưa có dữ liệu phòng từ Tab 1. Hiện trạng)*")

    lines.append("\n## 2. Concept Base đã chốt (từ Tab 2)")
    if concept_pkg is not None:
        base_code = getattr(concept_pkg, "selected_base", "PA1")
        version = getattr(concept_pkg, "version", "V1")
        status = getattr(concept_pkg, "status", "DRAFT")
        lines.append(f"- **Phiên bản:** {version} | **Phương án Base:** {base_code} | **Trạng thái:** {status}")
        opts = getattr(concept_pkg, "options", [])
        base_opt = next((o for o in opts if getattr(o, "code", "") == base_code), None)
        if base_opt is not None:
            lines.append(f"- **Tiêu đề:** {getattr(base_opt, 'title', '')}")
            lines.append(f"- **Mặt bằng công năng:** {getattr(base_opt, 'functional_layout', '')}")
            lines.append(f"- **Moodboard vật liệu:** {getattr(base_opt, 'moodboard_materials', '')}")
        swatches = list(getattr(concept_pkg, "swatch_files", []) or [])
        if swatches:
            lines.append("- **Ảnh vật liệu (Swatch):**")
            for sw in swatches:
                lines.append(f"  - `{sw}`")
        fb = str(getattr(concept_pkg, "client_feedback", "")).strip()
        if fb:
            lines.append(f"- **Lưu ý theo góp ý khách:** {fb}")
    else:
        lines.append("- *(Chưa chốt Concept Base ở Tab 2. Concept)*")

    refs = list_references(store_dir)
    lines.append(f"\n## 3. Checklist file tham chiếu 3DNT (`{store_dir.name}/`)")
    if refs:
        for it in refs:
            note_txt = f" — {it['note']}" if it.get("note") else ""
            lines.append(f"- [x] **[{it.get('kind')}]** `{it.get('name')}` ({it.get('size_kb')} KB){note_txt}")
    else:
        lines.append("- [ ] *(Chưa nạp file PDF 3DNT / SketchUp / Ảnh 3D nào)*")

    lines.append("\n## 4. Hạng mục kiểm tra trước khi chuyển sang 4. Hồ sơ CAD")
    lines.append("- [ ] Đã chốt cao độ trần & vị trí điều hòa (`DL`/`CS`/`OG`/`DN`)")
    lines.append("- [ ] Đã xuất ảnh góc nhìn chính hoặc PDF 3DNT gửi khách duyệt")
    lines.append("- [ ] Đã cập nhật ghi chú kỹ thuật vào `refs_3dnt/`")

    out_path = store_dir / "3dnt_brief.md"
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out_path


def build_3dnt_hvac_suggestion_prompt(
    project_name: str,
    rooms: list[Any],
    ref_context: str = "",
    extra_note: str = "",
) -> str:
    """Build a concise Vietnamese prompt for AI to propose AC units from 3DNT refs & rooms."""
    lines = [
        f"Bạn là kỹ sư HVAC & kiến trúc sư chủ trì cho dự án '{project_name}'.",
        "Dựa trên ảnh/PDF 3DNT (nếu có kèm) và danh sách phòng hiện trạng dưới đây, "
        "hãy ĐỀ XUẤT NGẮN GỌN danh sách điều hòa để triển khai sang bản vẽ CAD "
        "(KHÔNG chạy tool nào, để actions=[]).",
    ]
    if rooms:
        lines.append("\n[DANH SÁCH PHÒNG & DIỆN TÍCH (TAB 1)]:")
        for r in rooms:
            r_name = getattr(r, "name", "Phòng")
            area = float(getattr(r, "area_m2", 0.0))
            h_mm = float(getattr(r, "height_mm", 2800.0))
            note = str(getattr(r, "note", "")).strip()
            suffix = f" | {note}" if note else ""
            lines.append(f"- {r_name}: {area:.1f} m² (cao {h_mm:.0f}mm){suffix}")
    if ref_context.strip():
        lines.append(f"\n{ref_context.strip()}")
    if extra_note.strip():
        lines.append(f"\n[GHI CHÚ THÊM]: {extra_note.strip()}")
    lines.append(
        "\n[YÊU CẦU TRẢ LỜI — SÚC TÍCH, MỖI MÁY 1 DÒNG]:\n"
        "- Quy ước loại dàn lạnh: DL (treo tường), CS (cassette âm trần), OG (giấu trần nối ống gió), DN (dàn nóng).\n"
        "- Tính sơ bộ ~600–700 BTU/m² và làm tròn về 9000 / 12000 / 18000 / 24000 BTU.\n"
        "- Mẫu mỗi dòng: `AC01 | Phòng | Loại (DL/CS/OG) | BTU | Vị trí dàn lạnh & hướng gió | Vị trí DN | Điểm thoát nước ngưng`.\n"
        "- Cuối cùng thêm 1–2 lưu ý thi công quan trọng (nếu có)."
    )
    return "\n".join(lines)

