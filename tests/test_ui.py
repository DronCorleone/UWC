import os
import unittest
from unittest.mock import patch

os.environ["QT_QPA_PLATFORM"] = "offscreen"
try:
    from uwc import gui
except ModuleNotFoundError as e:
    if e.name != "PySide6":
        raise
    gui = None

from uwc.model import Device


@unittest.skipIf(gui is None, "Install PySide6 to run the desktop tests")
class DesktopTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = gui.QApplication.instance() or gui.QApplication([])
        cls.app.setStyleSheet(gui.STYLE)

    def setUp(self):
        with patch.object(gui.Window, "refresh"):
            self.window = gui.Window()
        self.window.timer.stop()
        self.window.show()
        self.addCleanup(self.window.shutdown)
        self.addCleanup(self.window.hide)

    def update(self, devices):
        self.window.pending = 1
        self.window.updated(devices, [], "")
        self.app.processEvents()
        return [label.text() for label in self.window.findChildren(gui.QLabel)
                if label.isVisible()]

    def test_disconnect_and_recovery(self):
        mouse = Device("Mouse", "mouse", "Mouse Dock Pro", "online", 100, False,
                       (2400, 2400), mouse=b"mock")
        self.assertIn("2400 DPI", self.update([mouse]))
        asleep = Device("Mouse", "mouse", "Mouse Dock Pro", "sleep")
        labels = self.update([asleep])
        self.assertNotIn("2400 DPI", labels)
        self.assertNotIn("100%", labels)
        self.assertIn("Нет ответа", labels)
        self.assertIn("Поддерживаемые устройства не найдены", self.update([]))
        mouse.charging = True
        self.assertIn("  Заряжается", self.update([mouse]))

    def test_selection_and_mute(self):
        self.update([Device("Keyboard", "keyboard", "USB", "online"),
                     Device("Buds", "buds", "USB", "online", 90, volume=80,
                            muted=False, sink=27)])
        self.window.rows.itemAt(1).widget().click()
        self.assertEqual(self.window.selected, 1)
        with patch.object(self.window, "submit") as submit, patch.object(gui.system, "audio_action") as mute:
            next(b for b in self.window.findChildren(gui.QPushButton)
                 if b.text() == "Выключить").click()
            submit.call_args.args[0]()
            mute.assert_called_once_with(27, "mute", True)

    def test_low_battery_once_until_recovery(self):
        self.window.threshold = 20
        with patch.object(self.window.tray, "showMessage") as notify:
            for level in [20, 19, 18, None, 17, 25, 16]:
                self.window.check_levels([Device("Mouse", "mouse", "USB", "online", level)])
            self.assertEqual(notify.call_count, 2)

    def test_record_and_clear_fn_b(self):
        import tempfile
        with tempfile.TemporaryDirectory() as state, patch.dict(os.environ, XDG_STATE_HOME=state):
            board = Device("Keychron V6 Max", "keyboard", "Keychron Link", "online",
                           manual_allowed=True, v6_max=True)
            self.update([board])
            def click(text):
                next(b for b in self.window.findChildren(gui.QPushButton)
                     if b.isVisible() and b.text() == text).click()
                self.app.processEvents()
            click("8")
            self.assertEqual(board.manual.level, "71–80%")
            self.assertIn("71–80% · Fn+B", self.window.tray.toolTip())
            click("Сбросить")
            self.assertIsNone(board.manual)
            self.assertIsNone(gui.keychron.load())

    def test_panel_flag_tracks_selection_and_updates_immediately(self):
        import json
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            self.window.panel = gui.panel.Panel(gui.QSettings(tmp + "/ui.ini", gui.QSettings.IniFormat))
            self.update([Device("Mouse", "mouse", "USB", "online", 70),
                         Device("Headset", "headset", "USB", "online", 98)])

            def pin():
                self.app.processEvents()
                return next(w for w in self.window.findChildren(gui.QCheckBox, "panelPin")
                            if w.isVisible())

            self.assertFalse(pin().isChecked())
            pin().click()
            self.assertEqual(json.loads(self.window.panel.Devices())[0]["text"], "70%")
            self.window.select(1)
            self.assertFalse(pin().isChecked())
            self.window.select(0)
            self.assertTrue(pin().isChecked())
            pin().click()
            self.assertEqual(self.window.panel.Devices(), "[]")

    def test_autostart_controls_share_the_login_entry(self):
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, HOME=tmp, XDG_CONFIG_HOME=tmp):
            launcher = Path(tmp) / ".local/bin/uwc"
            launcher.parent.mkdir(parents=True)
            launcher.touch(mode=0o755)
            self.window.sync_autostart()
            self.assertFalse(self.window.login.isChecked())
            self.window.login.click()
            self.assertTrue(gui.autostart.enabled())
            self.assertTrue(self.window.login_action.isChecked())
            self.window.login_action.trigger()
            self.assertFalse(gui.autostart.enabled())
            self.assertFalse(self.window.login.isChecked())
            launcher.unlink()
            with patch.object(gui.QMessageBox, "warning") as warn:
                self.window.login.click()
                warn.assert_called_once()
            self.assertFalse(self.window.login.isChecked())
            self.assertFalse(self.window.login_action.isChecked())
