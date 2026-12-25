import json
import unittest
from unittest.mock import patch

from uwc import hub, receivers as rx, system
from uwc.model import Device


class HubTests(unittest.TestCase):
    def test_handles_private(self):
        item = Device("Test", "mouse", "USB", "online", 0, False,
                      sink=1, bluez="/private", mouse=b"/dev/hidraw1")
        data = json.loads(json.dumps(item.public()))
        self.assertEqual(data["battery"], 0)
        self.assertIs(data["charging"], False)
        for key in ("sink", "mouse", "bluez"):
            self.assertNotIn(key, data)

    @patch("uwc.razer.paths", return_value=[b"hid"])
    @patch("uwc.razer.read", side_effect=hub.razer.NoReply)
    def test_dock_sleep(self, *_):
        item, = hub.mice()
        self.assertEqual(item.state, "sleep")
        self.assertIsNone(item.battery)
        self.assertIsNone(item.charging)

    @patch("uwc.receivers.paths", side_effect=[[b"a"], [b"b"]])
    @patch("uwc.receivers.buds", return_value={"case": 80})
    def test_case_only_is_not_online(self, *_):
        buds, headset = hub.audio({rx.SONY: [(22, 42, False)]})
        self.assertEqual(buds.state, "receiver")
        self.assertIsNone(buds.battery)
        self.assertEqual(buds.volume, 42)
        self.assertIsNone(headset.volume)

    @patch("uwc.receivers.paths", side_effect=[[], [b"a", b"b"]])
    def test_ambiguous_audio_target(self, *_):
        devices = hub.audio({rx.BLACKSHARK: [(2, 45, True)]})
        self.assertTrue(all(d.sink is None for d in devices))

    @patch("uwc.system.subprocess.run")
    def test_audio_command(self, run):
        system.audio_action(30, "volume", 45)
        self.assertEqual(run.call_args.args[0], ["pactl", "set-sink-volume", "30", "45%"])
        with self.assertRaises(ValueError):
            system.audio_action(30, "volume", 110)
        run.assert_called_once()

    @patch("uwc.system.bus")
    def test_merge_bluez_and_upower(self, bus):
        connection = bus.return_value
        obj = connection.get_object.return_value
        obj.GetManagedObjects.return_value = {
            "/known": {"org.bluez.Device1": {"Connected": True, "Alias": "Mouse"}},
            "/other": {"org.bluez.Device1": {"Connected": False}}}
        obj.EnumerateDevices.return_value = ["/battery"]
        obj.GetAll.return_value = {"NativePath": "/known", "IsPresent": True,
                                   "Percentage": 58, "State": 1}
        devices, warnings = [], []
        system.desktop(devices, warnings)
        self.assertFalse(warnings)
        item, = devices
        self.assertEqual((item.name, item.battery, item.charging), ("Mouse", 58, True))
        connection.close.assert_called_once()
