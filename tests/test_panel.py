import json
import tempfile
import unittest

from uwc.keychron import Observation
from uwc.model import Device

try:
    from PySide6.QtCore import QSettings
    from uwc import panel
except ModuleNotFoundError as e:
    if e.name != "PySide6":
        raise
    panel = None


@unittest.skipIf(panel is None, "Install PySide6 for panel tests")
class PanelTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = tmp.name + "/prefs.ini"
        self.feed = self.load()
        self.mouse = Device("Mouse", "mouse", "Mouse Dock Pro", "online", 0,
                            mouse=b"private", panel_id="private")
        self.pad = Device("Steam Controller Puck", "gamepad", "USB", "receiver",
                          panel_id="steam:port:1")

    def load(self):
        return panel.Panel(QSettings(self.path, QSettings.IniFormat))

    def test_pins_persist_and_only_share_visible_rows(self):
        devices = [self.pad, self.mouse]
        self.feed.update(devices, 20)
        self.assertEqual(self.feed.Devices(), "[]")
        self.feed.toggle(panel.key(self.mouse), True)
        feed = self.load()
        feed.update(devices, 20)
        self.assertNotIn("private", self.mouse.public().values())
        self.assertNotIn("private", feed.Devices())
        row, = json.loads(feed.Devices())
        self.assertEqual(row["text"], "0%")
        self.assertTrue(row["low"])
        selected = []
        feed.selected.connect(selected.append)
        for index in (-1, 0, 1):
            feed.Show(index)
        self.assertEqual(selected, [1])
        feed.toggle(panel.key(self.mouse), False)
        self.assertFalse(self.load().pins)

    def test_transitions(self):
        self.feed.toggle(panel.key(self.mouse), True)
        changes = []
        self.feed.DevicesChanged.connect(changes.append)
        self.feed.update([self.mouse], 20)
        self.feed.update([self.mouse], 20)
        self.assertEqual(len(changes), 1)
        self.mouse.charging = True
        self.feed.update([self.mouse], 20)
        self.assertFalse(json.loads(changes[-1])[0]["low"])
        self.feed.update([Device("Razer", "mouse", "Mouse Dock Pro", "sleep",
                                 panel_id="private")], 20)
        self.assertEqual(json.loads(changes[-1])[0]["text"], "—")
        self.feed.update([], 20)
        self.assertEqual(changes[-1], "[]")

    def test_keyboard_manual_and_bluetooth(self):
        board = Device("Keychron", "keyboard", "Keychron Link", "online", v6_max=True,
                       manual=Observation(6, "2026-01-01T10:00:00+02:00"))
        live = Device("V6", "keyboard", "Bluetooth", "online", 57, bluez="/secret", v6_max=True)
        self.assertEqual(panel.key(board), panel.key(live))
        self.assertEqual(len(set(panel.keys([board, live]))), 2)
        board.state = "offline"
        self.assertEqual(panel.keys([board, live])[1], panel.key(board))
        self.assertEqual(panel.entry(board, 20)["text"], "51–60%")
        self.assertIn("Fn+B", panel.entry(board, 20)["detail"])
        self.assertEqual(panel.entry(live, 20)["text"], "57%")

    def test_channels_and_identical_receivers(self):
        game = Device("Steam Controller", "gamepad", "Steam Puck · 1", "online",
                      panel_id="steam:port:1")
        self.assertEqual(panel.key(game), panel.key(self.pad))
        game.panel_id = "steam:port:2"
        self.assertNotEqual(panel.key(game), panel.key(self.pad))
        other = Device("Mouse", "mouse", "Mouse Dock Pro", "online", panel_id="elsewhere")
        self.assertNotEqual(panel.key(other), panel.key(self.mouse))
