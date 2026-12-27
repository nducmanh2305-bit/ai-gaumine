"""Application entry point for AI CAD Gaumine."""

from __future__ import annotations

import sys

from app.cad_bridge import CadAdapter, MockCadAdapter
from app.config import AppConfig
from app.ui import launch_app


def create_cad_adapter(config: AppConfig) -> CadAdapter:
    if config.use_mock_cad or sys.platform != "win32":
        return MockCadAdapter()
    from app.cad_bridge.win32_com import Win32ComCadAdapter

    return Win32ComCadAdapter()


def main() -> None:
    if sys.platform == "win32":
        from app.updater import ensure_desktop_shortcut

        try:
            ensure_desktop_shortcut()
        except Exception:  # noqa: BLE001
            pass
    config = AppConfig()
    cad = create_cad_adapter(config)
    launch_app(cad=cad, config=config)


if __name__ == "__main__":
    main()
