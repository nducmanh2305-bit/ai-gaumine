"""Extract lightweight JPEG keyframes from site-survey videos for AI analysis."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

from .models import ProjectData, slugify_name
from .storage import project_dir, save_project


VIDEO_EXTENSIONS: frozenset[str] = frozenset({".mp4", ".mov", ".avi", ".mkv", ".webm", ".m4v"})


def _extract_with_cv2(video_path: Path, out_dir: Path, stem: str, max_frames: int, max_width: int) -> list[str]:
    import cv2  # type: ignore[import-untyped]

    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        return []
    try:
        total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) or 0
        if total <= 0:
            return []
        count = min(max_frames, total)
        step = max(1, total // count)
        saved: list[str] = []
        for idx in range(count):
            frame_pos = min(idx * step, total - 1)
            cap.set(cv2.CAP_PROP_POS_FRAMES, frame_pos)
            ok, frame = cap.read()
            if not ok or frame is None:
                continue
            h, w = frame.shape[:2]
            if w > max_width:
                scale = max_width / float(w)
                frame = cv2.resize(frame, (max_width, max(1, int(h * scale))))
            out_name = f"{stem}_f{idx + 1:02d}.jpg"
            out_path = out_dir / out_name
            if cv2.imwrite(str(out_path), frame, [int(cv2.IMWRITE_JPEG_QUALITY), 82]):
                saved.append(out_name)
        return saved
    finally:
        cap.release()


def _extract_with_ffmpeg(
    video_path: Path, out_dir: Path, stem: str, max_frames: int, max_width: int
) -> list[str]:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        return []

    duration = 0.0
    ffprobe = shutil.which("ffprobe")
    if ffprobe:
        probe = subprocess.run(
            [
                ffprobe,
                "-v",
                "error",
                "-show_entries",
                "format=duration",
                "-of",
                "default=noprint_wrappers=1:nokey=1",
                str(video_path),
            ],
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
        try:
            duration = float((probe.stdout or "").strip())
        except ValueError:
            duration = 0.0

    fps_expr = f"{max_frames / max(duration, 1.0):.4f}" if duration > 0 else "0.5"
    pattern = str(out_dir / f"{stem}_f%02d.jpg")
    subprocess.run(
        [
            ffmpeg,
            "-y",
            "-i",
            str(video_path),
            "-vf",
            f"fps={fps_expr},scale='min({max_width},iw)':-1",
            "-frames:v",
            str(max_frames),
            "-q:v",
            "5",
            pattern,
        ],
        capture_output=True,
        text=True,
        timeout=90,
        check=False,
    )
    return sorted(p.name for p in out_dir.glob(f"{stem}_f*.jpg"))


def import_site_video(
    project: ProjectData,
    video_path: Path | str,
    projects_dir: Path,
    max_frames: int = 8,
    max_width: int = 1280,
) -> tuple[bool, list[str], str]:
    """Extract evenly spaced keyframes from a site-survey video into site_photos/."""
    src = Path(video_path)
    if not src.is_file() or src.suffix.lower() not in VIDEO_EXTENSIONS:
        return False, [], f"File video không hợp lệ hoặc không hỗ trợ: {src.name}"

    photos_dir = project_dir(project.project_name, projects_dir) / "site_photos"
    photos_dir.mkdir(parents=True, exist_ok=True)
    stem = slugify_name(src.stem)[:24] or "video"

    frames: list[str] = []
    try:
        frames = _extract_with_cv2(src, photos_dir, stem, max_frames, max_width)
    except Exception:  # noqa: BLE001
        frames = []

    if not frames:
        try:
            frames = _extract_with_ffmpeg(src, photos_dir, stem, max_frames, max_width)
        except Exception:  # noqa: BLE001
            frames = []

    if not frames:
        return (
            False,
            [],
            "Chưa tách được khung hình từ video (thiếu ffmpeg hoặc opencv-python).\n"
            "Hãy cài ffmpeg hoặc chạy: pip install opencv-python, sau đó chọn lại video.",
        )

    for name in frames:
        if name not in project.site_photos:
            project.site_photos.append(name)
    save_project(project, projects_dir)
    return (
        True,
        frames,
        f"Đã tách {len(frames)} ảnh khung hình (≤{max_width}px) từ video '{src.name}' vào site_photos/.",
    )
