"""Local reference repository for 3DNT PDF, SketchUp (.skp), and 3D render images."""

from __future__ import annotations

import json
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any


SUPPORTED_EXTENSIONS: frozenset[str] = frozenset(
    {".pdf", ".skp", ".png", ".jpg", ".jpeg", ".webp", ".txt", ".md"}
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
