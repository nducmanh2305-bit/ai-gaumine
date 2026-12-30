"""Shift-left smoke tests: verify UI tab builders, UiContext wiring, and installer files."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app.cad_bridge import MockCadAdapter
from app.config import AppConfig
from app.project import ProjectData
from app.ui.context import UiContext
from app.ui.tab_3dnt import build_3dnt_tab
from app.ui.tab_concept import build_concept_tab
from app.ui.tab_detail import build_detail_tab
from app.ui.tab_survey import build_survey_tab


class _FakeVar:
    def __init__(self, value: object = "") -> None:
        self._value = value

    def get(self) -> object:
        return self._value

    def set(self, value: object) -> None:
        self._value = value


class _FakeWidget:
    def __init__(self, *args: object, **kwargs: object) -> None:
        self._text = ""
        self._config: dict[str, object] = dict(kwargs)

    def pack(self, *args: object, **kwargs: object) -> None:
        pass

    def pack_forget(self) -> None:
        pass

    def grid(self, *args: object, **kwargs: object) -> None:
        pass

    def place(self, *args: object, **kwargs: object) -> None:
        pass

    def configure(self, **kwargs: object) -> None:
        self._config.update(kwargs)

    def cget(self, key: str) -> object:
        return self._config.get(key, "")

    def insert(self, index: object, text: str) -> None:
        self._text += text

    def delete(self, start: object, end: object = None) -> None:
        self._text = ""

    def get(self, *args: object) -> str:
        return self._text

    def set(self, value: object) -> None:
        self._text = str(value)

    def bind(self, *args: object, **kwargs: object) -> None:
        pass


class _FakeCtk:
    CTkFrame = _FakeWidget
    CTkScrollableFrame = _FakeWidget
    CTkLabel = _FakeWidget
    CTkButton = _FakeWidget
    CTkEntry = _FakeWidget
    CTkTextbox = _FakeWidget
    CTkOptionMenu = _FakeWidget
    CTkSegmentedButton = _FakeWidget
    CTkComboBox = _FakeWidget
    CTkCheckBox = _FakeWidget
    CTkSlider = _FakeWidget
    CTkToplevel = _FakeWidget
    CTkFont = staticmethod(lambda *a, **kw: ("Arial", 12))


class _FakeExecutor:
    def plan(self, *args: object, **kwargs: object) -> object:
        raise NotImplementedError


class TestUiStartupSmoke(unittest.TestCase):
    def test_all_four_tabs_wire_context_without_none_errors(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root_tmp = Path(tmp)
            cfg = AppConfig(export_dir=str(root_tmp / "exports"))
            ctx = UiContext(
                root=_FakeWidget(),
                ctk=_FakeCtk(),
                cad=MockCadAdapter(),
                config=cfg,
                executor=_FakeExecutor(),  # type: ignore[arg-type]
                status_var=_FakeVar("Ready"),
                workflow_tabs=_FakeWidget(),
                current_project=ProjectData(project_name="Smoke Test"),
                projects_dir=root_tmp / "projects",
                company_iso_dir=root_tmp / "iso",
            )
            ctx.prompt_box = _FakeWidget()

            with patch("tkinter.StringVar", side_effect=lambda value="": _FakeVar(value)):
                build_survey_tab(_FakeWidget(), ctx)
                build_concept_tab(_FakeWidget(), ctx)
                build_3dnt_tab(_FakeWidget(), ctx)
                build_detail_tab(_FakeWidget(), ctx)

            # Verify every cross-tab hook is wired and callable without AttributeError
            self.assertIsNotNone(ctx.history_var)
            self.assertIsNotNone(ctx.approved_banner_var)
            self.assertIsNotNone(ctx.concept_note_box)
            ctx.sync_project_fields()
            ctx.refresh_concept_history()
            ctx.restore_concept_state()
            ctx.refresh_3dnt_tab()
            ctx.refresh_state()

    def test_installer_and_shortcut_files_present_and_consistent(self) -> None:
        agent_root = Path(__file__).resolve().parent.parent
        bat = agent_root / "CAI_DAT_VA_TAO_ICON.bat"
        ps1 = agent_root / "create_desktop_shortcut.ps1"
        bundle_bat = agent_root / "cad_plugin" / "INSTALL_BUNDLE.bat"
        reqs = agent_root / "requirements.txt"

        for p in (bat, ps1, bundle_bat, reqs):
            self.assertTrue(p.is_file(), f"Missing installer file: {p}")

        bat_txt = bat.read_text(encoding="utf-8")
        self.assertIn("create_desktop_shortcut.ps1", bat_txt)
        self.assertIn("C:\\AI_CAD_Gaumine", bat_txt)
        self.assertIn("OneDrive\\Desktop", bat_txt)
        self.assertIn("-m app.main", bat_txt)
        self.assertIn("\r\n", bat.read_bytes().decode("ascii"))
        ps1.read_bytes().decode("ascii")


if __name__ == "__main__":
    unittest.main()
