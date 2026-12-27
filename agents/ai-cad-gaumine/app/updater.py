"""Self-updater that pulls the latest AI CAD Gaumine code from GitHub."""

from __future__ import annotations

import shutil
import tempfile
import zipfile
from dataclasses import dataclass
from pathlib import Path


GITHUB_ZIP_URL = (
    "https://github.com/nducmanh2305-bit/ai-gaumine/archive/refs/heads/"
    "agent/ai-cad-gaumine.zip"
)


@dataclass
class UpdateResult:
    ok: bool
    message: str
    updated_files: int = 0


def apply_zip_update(zip_path: Path, target_agent_dir: Path) -> UpdateResult:
    """Extract zip_path and copy agents/ai-cad-gaumine/* into target_agent_dir."""
    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        with zipfile.ZipFile(zip_path, "r") as zf:
            zf.extractall(tmp_dir)

        roots = [p for p in tmp_dir.iterdir() if p.is_dir()]
        if not roots:
            return UpdateResult(ok=False, message="File tải về từ GitHub bị rỗng.")

        src_agent_dir = roots[0] / "agents" / "ai-cad-gaumine"
        if not src_agent_dir.exists():
            return UpdateResult(
                ok=False,
                message="Không tìm thấy thư mục agents/ai-cad-gaumine trong bản tải về.",
            )

        updated = 0
        skip_names = {".venv", "exports", "__pycache__", ".pytest_cache"}
        for src_file in src_agent_dir.rglob("*"):
            if any(part in skip_names for part in src_file.parts):
                continue
            if src_file.is_file():
                rel = src_file.relative_to(src_agent_dir)
                dest = target_agent_dir / rel
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src_file, dest)
                updated += 1

        return UpdateResult(
            ok=True,
            message=f"Đã cập nhật thành công {updated} file từ GitHub!",
            updated_files=updated,
        )


def ensure_desktop_shortcut(
    target_agent_dir: Path | None = None,
    desktop_dir: Path | None = None,
) -> Path | None:
    """Create a Desktop .bat launcher if neither .lnk nor .bat exists yet."""
    agent_dir = (target_agent_dir or Path(__file__).resolve().parent.parent).resolve()
    desktop = desktop_dir or (Path.home() / "Desktop")
    if not desktop.exists():
        return None
    lnk_path = desktop / "AI CAD Gaumine.lnk"
    bat_path = desktop / "AI CAD Gaumine.bat"
    if lnk_path.exists() or bat_path.exists():
        return lnk_path if lnk_path.exists() else bat_path
    pyw = agent_dir / ".venv" / "Scripts" / "pythonw.exe"
    content = (
        "@echo off\r\n"
        f'cd /d "{agent_dir}"\r\n'
        f'if exist "{pyw}" (\r\n'
        f'    start "" "{pyw}" -m app.main\r\n'
        ") else (\r\n"
        '    start "" pythonw -m app.main\r\n'
        ")\r\n"
    )
    bat_path.write_text(content, encoding="utf-8")
    return bat_path


def update_from_github(
    target_agent_dir: Path | None = None,
    zip_url: str = GITHUB_ZIP_URL,
) -> UpdateResult:
    """Download latest branch archive from GitHub and apply it locally."""
    import sys

    import httpx  # type: ignore[import-untyped]

    agent_dir = target_agent_dir or Path(__file__).resolve().parent.parent
    try:
        with tempfile.TemporaryDirectory() as tmp:
            zip_path = Path(tmp) / "update.zip"
            with httpx.stream(
                "GET", zip_url, follow_redirects=True, timeout=60.0
            ) as resp:
                resp.raise_for_status()
                with zip_path.open("wb") as f:
                    for chunk in resp.iter_bytes(chunk_size=65536):
                        f.write(chunk)
            res = apply_zip_update(zip_path, agent_dir)
            if res.ok and sys.platform == "win32":
                shortcut = ensure_desktop_shortcut(agent_dir)
                if shortcut is not None:
                    res.message += f" (Đã đảm bảo lối tắt: {shortcut.name})"
            return res
    except Exception as exc:  # noqa: BLE001
        return UpdateResult(ok=False, message=f"Lỗi cập nhật từ GitHub: {exc}")
