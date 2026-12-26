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


if __name__ == "__main__":
    unittest.main()
