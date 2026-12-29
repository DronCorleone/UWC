import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from uwc import autostart


class AutostartTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        home = Path(tmp.name) / "User Home"
        env = patch.dict(os.environ, HOME=str(home), XDG_CONFIG_HOME=str(home / "prefs"),
                         XDG_DATA_HOME=str(home / "data"))
        env.start()
        self.addCleanup(env.stop)
        self.path = home / "prefs/autostart/uwc.desktop"
        self.launcher = home / ".local/bin/uwc"
        self.launcher.parent.mkdir(parents=True)
        self.launcher.touch(mode=0o755)

    def test_enable_disable_and_external_edit(self):
        self.assertFalse(autostart.enabled())
        autostart.set_enabled(True)
        self.assertTrue(autostart.enabled())
        data = self.path.read_text()
        self.assertIn(f'Exec="{self.launcher}" --tray\n', data)
        self.path.write_text(data + "Hidden=true\n")
        self.assertFalse(autostart.enabled())
        autostart.set_enabled(True)
        self.assertTrue(autostart.enabled())
        autostart.set_enabled(False)
        autostart.set_enabled(False)
        self.assertFalse(self.path.exists())

    def test_missing_launcher(self):
        self.launcher.unlink()
        with self.assertRaises(FileNotFoundError):
            autostart.set_enabled(True)
        self.assertFalse(self.path.exists())

    def test_foreign_file_and_symlink_are_untouched(self):
        self.path.parent.mkdir(parents=True)
        self.path.write_text("custom")
        for enabled in (True, False):
            with self.assertRaises(FileExistsError):
                autostart.set_enabled(enabled)
        self.assertEqual(self.path.read_text(), "custom")
        self.path.unlink()
        self.path.symlink_to(self.launcher)
        with self.assertRaises(FileExistsError):
            autostart.set_enabled(False)
        self.assertTrue(self.path.is_symlink())

    def test_update_and_uninstall(self):
        script = Path(__file__).resolve().parents[1] / "install.sh"
        self.launcher.unlink()
        subprocess.run(["bash", script], check=True, capture_output=True)
        self.assertFalse(self.path.exists())
        autostart.set_enabled(True)
        subprocess.run(["bash", script], check=True, capture_output=True)
        self.assertTrue(autostart.enabled())
        subprocess.run(["bash", script, "--uninstall"], check=True, capture_output=True)
        self.assertFalse(self.path.exists())
        self.assertFalse(self.launcher.exists())
