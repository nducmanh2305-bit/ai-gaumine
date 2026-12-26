"""Configuration management for AI CAD Gaumine."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path


def find_ai_gaumine_drive_dir() -> Path | None:
    """Locate the local Google Drive 'AI_GAUMINE' folder if mounted on Windows."""
    env_dir = os.getenv("GAUMINE_DRIVE_DIR", "").strip()
    if env_dir:
        p = Path(env_dir)
        if p.exists():
            return p

    candidates: list[Path] = []
    for drive_letter in ("G", "H", "F", "E", "D", "C"):
        for sub in ("My Drive/AI_GAUMINE", "Drive của tôi/AI_GAUMINE", "AI_GAUMINE"):
            candidates.append(Path(f"{drive_letter}:/{sub}"))

    home = Path.home()
    for sub in (
        "Google Drive/AI_GAUMINE",
        "Google Drive/My Drive/AI_GAUMINE",
        "My Drive/AI_GAUMINE",
    ):
        candidates.append(home / sub)

    for path in candidates:
        if path.exists() and path.is_dir():
            return path
    return None


@dataclass
class AppConfig:
    """Runtime configuration loaded from environment variables or defaults."""

    app_name: str = "AI CAD Gaumine"
    version: str = "0.1.0-mvp"
    llm_provider: str = os.getenv("GAUMINE_LLM_PROVIDER", "openai_compatible")
    llm_api_key: str = os.getenv("GAUMINE_LLM_API_KEY", "")
    llm_base_url: str = os.getenv(
        "GAUMINE_LLM_BASE_URL", "https://api.openai.com/v1"
    )
    llm_model: str = os.getenv("GAUMINE_LLM_MODEL", "gpt-4o-mini")
    use_mock_cad: bool = os.getenv("GAUMINE_MOCK_CAD", "0") == "1"
    always_on_top: bool = True
    drive_root: Path | None = field(default_factory=find_ai_gaumine_drive_dir)
    export_dir: str = os.getenv("GAUMINE_EXPORT_DIR", "")

    def resolve_export_dir(self) -> Path:
        if self.export_dir.strip():
            return Path(self.export_dir)
        if self.drive_root is not None:
            return self.drive_root / "03_RESULTS"
        return Path("exports")
