"""Configuration management for AI CAD Gaumine."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path


SETTINGS_FILE = Path.home() / ".ai_cad_gaumine.json"

DEFAULT_GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta"
DEFAULT_GEMINI_MODEL = "gemini-3.5-flash-lite"
DEFAULT_OLLAMA_BASE_URL = "http://localhost:11434/v1"
DEFAULT_OLLAMA_MODEL = "qwen2.5vl:7b"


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

    # Fallback: locate mounted Google Drive root so AI_GAUMINE/03_RESULTS can be created
    for drive_letter in ("G", "H", "F", "E", "D"):
        for sub in ("My Drive", "Drive của tôi"):
            root_p = Path(f"{drive_letter}:/{sub}")
            if root_p.exists() and root_p.is_dir():
                return root_p / "AI_GAUMINE"
    return None


def load_local_settings() -> dict[str, str]:
    if SETTINGS_FILE.exists():
        try:
            data = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return {str(k): str(v) for k, v in data.items()}
        except Exception:  # noqa: BLE001
            pass
    return {}


def save_local_settings(api_key: str, base_url: str, model: str) -> Path:
    payload = {
        "llm_api_key": api_key.strip(),
        "llm_base_url": base_url.strip(),
        "llm_model": model.strip(),
    }
    SETTINGS_FILE.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return SETTINGS_FILE


@dataclass
class AppConfig:
    """Runtime configuration loaded from environment variables or local settings."""

    app_name: str = "AI CAD Gaumine"
    version: str = "0.1.0-mvp"
    llm_provider: str = os.getenv("GAUMINE_LLM_PROVIDER", "openai_compatible")
    llm_api_key: str = os.getenv("GAUMINE_LLM_API_KEY", "")
    llm_base_url: str = os.getenv("GAUMINE_LLM_BASE_URL", DEFAULT_GEMINI_BASE_URL)
    llm_model: str = os.getenv("GAUMINE_LLM_MODEL", DEFAULT_GEMINI_MODEL)
    use_mock_cad: bool = os.getenv("GAUMINE_MOCK_CAD", "0") == "1"
    always_on_top: bool = True
    drive_root: Path | None = field(default_factory=find_ai_gaumine_drive_dir)
    export_dir: str = os.getenv("GAUMINE_EXPORT_DIR", "")

    def __post_init__(self) -> None:
        saved = load_local_settings()
        if not self.llm_api_key and saved.get("llm_api_key"):
            self.llm_api_key = saved["llm_api_key"]
        if saved.get("llm_base_url") and not os.getenv("GAUMINE_LLM_BASE_URL"):
            self.llm_base_url = saved["llm_base_url"]
        if saved.get("llm_model") and not os.getenv("GAUMINE_LLM_MODEL"):
            self.llm_model = saved["llm_model"]

    def resolve_export_dir(self) -> Path:
        if self.export_dir.strip():
            return Path(self.export_dir)
        if self.drive_root is None or not self.drive_root.parent.exists():
            self.drive_root = find_ai_gaumine_drive_dir()
        if self.drive_root is not None:
            return self.drive_root / "03_RESULTS"
        return Path("exports")
