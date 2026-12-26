"""Configuration management for AI CAD Gaumine."""

from __future__ import annotations

import os
from dataclasses import dataclass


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
    export_dir: str = os.getenv("GAUMINE_EXPORT_DIR", "exports")
