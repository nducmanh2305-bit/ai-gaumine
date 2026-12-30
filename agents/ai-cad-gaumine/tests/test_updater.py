"""Unit tests for the GitHub zip self-updater."""

from __future__ import annotations

import tempfile
import unittest
import zipfile
from pathlib import Path

from app.updater import apply_zip_update


class TestUpdater(unittest.TestCase):
    def test_apply_zip_update_copies_files_and_preserves_venv(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            zip_path = tmp_path / "update.zip"
            target_dir = tmp_path / "installed_agent"
            (target_dir / ".venv").mkdir(parents=True)
            (target_dir / ".venv" / "keep.txt").write_text("keep", encoding="utf-8")

            with zipfile.ZipFile(zip_path, "w") as zf:
                zf.writestr(
                    "ai-gaumine-agent-ai-cad-gaumine/agents/ai-cad-gaumine/app/main.py",
                    "# updated main\n",
                )
                zf.writestr(
                    "ai-gaumine-agent-ai-cad-gaumine/agents/ai-cad-gaumine/README.md",
                    "# updated readme\n",
                )

            res = apply_zip_update(zip_path, target_dir)
            self.assertTrue(res.ok)
            self.assertEqual(res.updated_files, 2)
            self.assertEqual(
                (target_dir / "app" / "main.py").read_text(encoding="utf-8"),
                "# updated main\n",
            )
            self.assertTrue((target_dir / ".venv" / "keep.txt").exists())

    def test_ensure_desktop_shortcut_creates_bat_once(self) -> None:
        from app.updater import ensure_desktop_shortcut

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            agent_dir = tmp_path / "agent"
            desktop_dir = tmp_path / "Desktop"
            agent_dir.mkdir()
            desktop_dir.mkdir()

            created = ensure_desktop_shortcut(agent_dir, desktop_dir)
            self.assertIsNotNone(created)
            assert created is not None
            self.assertTrue(created.exists())
            text = created.read_text(encoding="utf-8")
            self.assertIn("app.main", text)
            self.assertIn(str(agent_dir.resolve()), text)

            # Should not overwrite existing shortcut
            created.write_text("custom", encoding="utf-8")
            again = ensure_desktop_shortcut(agent_dir, desktop_dir)
            self.assertEqual(again, created)
            self.assertEqual(created.read_text(encoding="utf-8"), "custom")

    def test_ensure_desktop_shortcut_onedrive_fallback(self) -> None:
        from unittest.mock import patch

        from app.updater import ensure_desktop_shortcut

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            agent_dir = tmp_path / "agent"
            fake_home = tmp_path / "home"
            onedrive_desktop = fake_home / "OneDrive" / "Desktop"
            agent_dir.mkdir()
            onedrive_desktop.mkdir(parents=True)

            with patch("pathlib.Path.home", return_value=fake_home):
                created = ensure_desktop_shortcut(agent_dir)
            self.assertEqual(created, onedrive_desktop / "AI CAD Gaumine.bat")
            assert created is not None
            self.assertTrue(created.exists())


if __name__ == "__main__":
    unittest.main()
