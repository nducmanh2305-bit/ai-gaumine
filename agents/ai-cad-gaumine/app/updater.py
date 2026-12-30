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


def _resolve_desktop_dir(desktop_dir: Path | None = None) -> Path | None:
    if desktop_dir is not None:
        return desktop_dir if desktop_dir.exists() else None
    for candidate in (Path.home() / "OneDrive" / "Desktop", Path.home() / "Desktop"):
        if candidate.exists():
            return candidate
    return None


def ensure_desktop_shortcut(
    target_agent_dir: Path | None = None,
    desktop_dir: Path | None = None,
) -> Path | None:
    """Create a Desktop .bat launcher if neither .lnk nor .bat exists yet."""
    agent_dir = (target_agent_dir or Path(__file__).resolve().parent.parent).resolve()
    desktop = _resolve_desktop_dir(desktop_dir)
    if desktop is None:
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


def _ensure_pdf_dependencies() -> str:
    """Install pymupdf and pypdf into the active interpreter if missing."""
    import importlib.util
    import subprocess
    import sys

    has_mupdf = (
        importlib.util.find_spec("pymupdf") is not None
        or importlib.util.find_spec("fitz") is not None
    )
    has_pypdf = importlib.util.find_spec("pypdf") is not None
    missing: list[str] = []
    if not has_mupdf:
        missing.append("pymupdf>=1.24.0")
    if not has_pypdf:
        missing.append("pypdf>=4.0.0")
    if not missing:
        return ""
    try:
        proc = subprocess.run(
            [sys.executable, "-m", "pip", "install", "-q", *missing],
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )
        if proc.returncode == 0:
            return f" (Đã tự cài hỗ trợ PDF: {', '.join(missing)})"
        err = (proc.stderr or proc.stdout or "").strip().splitlines()
        hint = err[-1][:140] if err else f"exit {proc.returncode}"
        return f" (Chưa tự cài được PDF: {hint})"
    except Exception as exc:  # noqa: BLE001
        return f" (Lỗi tự cài PDF: {exc})"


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
                res.message += _ensure_pdf_dependencies()
                shortcut = ensure_desktop_shortcut(agent_dir)
                if shortcut is not None:
                    res.message += f" (Đã đảm bảo lối tắt: {shortcut.name})"
            return res
    except Exception as exc:  # noqa: BLE001
        return UpdateResult(ok=False, message=f"Lỗi cập nhật từ GitHub: {exc}")


def install_autocad_bundle(
    target_agent_dir: Path | None = None,
    autocad_dir: str = r"C:\Program Files\Autodesk\AutoCAD 2027",
    bundle_dir: Path | None = None,
) -> UpdateResult:
    """Build Gaumine.CadBridge.Plugin (Release) and install .bundle without CMD."""
    import os
    import subprocess
    import sys

    if sys.platform != "win32":
        return UpdateResult(
            ok=False, message="Chức năng cài Plugin AutoCAD chỉ chạy trên Windows."
        )

    agent_dir = target_agent_dir or Path(__file__).resolve().parent.parent
    plugin_dir = agent_dir / "cad_plugin"
    proj_path = plugin_dir / "src" / "Gaumine.CadBridge.Plugin" / "Gaumine.CadBridge.Plugin.csproj"
    manifest_path = plugin_dir / "bundle" / "PackageContents.xml"
    bin_dir = plugin_dir / "src" / "Gaumine.CadBridge.Plugin" / "bin" / "Release" / "net10.0-windows"

    if not proj_path.is_file() or not manifest_path.is_file():
        return UpdateResult(
            ok=False,
            message="Chưa thấy mã nguồn cad_plugin. Hãy bấm 'Cập nhật' trước rồi thử lại.",
        )

    # Ensure AutoCAD is closed so DLL files are not locked
    try:
        proc = subprocess.run(
            ["tasklist", "/fi", "IMAGENAME eq acad.exe"],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        if "acad.exe" in (proc.stdout or "").lower():
            return UpdateResult(
                ok=False,
                message="AutoCAD 2027 đang mở. Hãy đóng hẳn AutoCAD rồi bấm 'Cài Plugin' lại.",
            )
    except OSError:
        pass

    try:
        build = subprocess.run(
            [
                "dotnet",
                "build",
                str(proj_path),
                "-c",
                "Release",
                f"-p:AutoCadDir={autocad_dir}",
            ],
            capture_output=True,
            text=True,
            timeout=180,
            check=False,
        )
    except FileNotFoundError:
        return UpdateResult(
            ok=False,
            message="Không tìm thấy lệnh 'dotnet'. Hãy cài .NET 10 SDK rồi thử lại.",
        )
    except subprocess.TimeoutExpired:
        return UpdateResult(ok=False, message="Build plugin quá thời gian (180s).")

    if build.returncode != 0:
        detail = (build.stderr or build.stdout or "").strip().splitlines()
        tail = "\n".join(detail[-6:]) if detail else f"exit code {build.returncode}"
        return UpdateResult(
            ok=False,
            message=f"Build plugin thất bại:\n{tail}",
        )

    if bundle_dir is None:
        appdata = os.environ.get("APPDATA", "").strip()
        if not appdata:
            return UpdateResult(ok=False, message="Không xác định được thư mục APPDATA.")
        target_bundle = Path(appdata) / "Autodesk" / "ApplicationPlugins" / "GaumineCadBridge.bundle"
    else:
        target_bundle = bundle_dir

    try:
        if target_bundle.exists():
            shutil.rmtree(target_bundle)
        contents_dir = target_bundle / "Contents"
        contents_dir.mkdir(parents=True, exist_ok=True)
        shutil.copy2(manifest_path, target_bundle / "PackageContents.xml")
        for dll_name in ("Gaumine.CadBridge.Plugin.dll", "Gaumine.CadBridge.Core.dll"):
            src_dll = bin_dir / dll_name
            if not src_dll.is_file():
                return UpdateResult(ok=False, message=f"Thiếu file sau build: {src_dll}")
            shutil.copy2(src_dll, contents_dir / dll_name)
    except OSError as exc:
        return UpdateResult(ok=False, message=f"Lỗi sao chép .bundle: {exc}")

    return UpdateResult(
        ok=True,
        message=(
            "Đã cài xong Plugin AutoCAD 2027 (V4 L1)!\n"
            f"Vị trí: {target_bundle}\n\n"
            "Bây giờ bạn mở lại AutoCAD 2027 là tự động nạp."
        ),
        updated_files=3,
    )


def launch_autocad(autocad_exe: Path | None = None) -> UpdateResult:
    """Launch AutoCAD 2027 directly (skipping duplicate launch if already running)."""
    import subprocess
    import sys

    if sys.platform != "win32":
        return UpdateResult(ok=False, message="Chức năng mở AutoCAD chỉ chạy trên Windows.")

    try:
        proc = subprocess.run(
            ["tasklist", "/fi", "IMAGENAME eq acad.exe"],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        if "acad.exe" in (proc.stdout or "").lower():
            return UpdateResult(
                ok=True,
                message="AutoCAD đang mở sẵn rồi — bạn chuyển sang cửa sổ AutoCAD để làm việc nhé.",
            )
    except OSError:
        pass

    exe_path = autocad_exe
    if exe_path is None:
        default_2027 = Path(r"C:\Program Files\Autodesk\AutoCAD 2027\acad.exe")
        if default_2027.is_file():
            exe_path = default_2027
        else:
            autodesk_root = Path(r"C:\Program Files\Autodesk")
            if autodesk_root.is_dir():
                candidates = sorted(autodesk_root.glob("AutoCAD */acad.exe"), reverse=True)
                if candidates:
                    exe_path = candidates[0]

    if exe_path is None or not exe_path.is_file():
        return UpdateResult(
            ok=False,
            message=(
                "Không tìm thấy AutoCAD (acad.exe) trong C:\\Program Files\\Autodesk. "
                "Hãy kiểm tra lại đường dẫn cài đặt AutoCAD 2027."
            ),
        )

    try:
        subprocess.Popen([str(exe_path)], close_fds=True)
    except OSError as exc:
        return UpdateResult(ok=False, message=f"Không mở được AutoCAD: {exc}")

    return UpdateResult(
        ok=True,
        message=f"Đang mở AutoCAD ({exe_path.parent.name})... Chờ vài giây để plugin tự nạp.",
    )


