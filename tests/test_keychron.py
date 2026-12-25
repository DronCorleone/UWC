import os
import tempfile
import unittest
from unittest.mock import Mock, patch

from uwc import keychron as k, system
from uwc.model import Device


def link(state="online"):
    return Device("Keychron V6 Max", "keyboard", "Keychron Link", state, v6_max=True)


class KeychronTests(unittest.TestCase):
    def setUp(self):
        state = tempfile.TemporaryDirectory()
        self.addCleanup(state.cleanup)
        env = patch.dict(os.environ, XDG_STATE_HOME=state.name)
        env.start()
        self.addCleanup(env.stop)

    def test_indicator(self):
        for keys, bounds in [(1, (0, 10)), (5, (41, 50)), (10, (91, 100))]:
            k.save(keys)
            self.assertEqual(k.load().bounds, bounds)
        for invalid in [True, -1, 0, 11, 3.5]:
            with self.assertRaises(ValueError):
                k.save(invalid)
        k.save(None)
        self.assertIsNone(k.load())

    def test_manual_not_telemetry(self):
        k.save(4)
        board = link()
        k.reconcile([board])
        self.assertIsNone(board.battery)
        self.assertNotIn("battery", board.public())
        self.assertEqual(board.public()["manual"]["range"], (31, 40))
        k.location().write_text("{")
        self.assertIsNone(k.load())

    def test_live_bluetooth_priority(self):
        k.save(5)
        conn = Mock()
        conn.get_object.return_value.GetManagedObjects.return_value = {
            "/dev": {"org.bluez.Device1": {"Connected": True, "Name": "Keychron V6 Max",
                                           "Alias": "Desk"},
                     "org.bluez.Battery1": {"Percentage": 72}}}
        devices = [link("offline"), *system.bluetooth_devices(conn)]
        k.reconcile(devices)
        board, = devices
        self.assertEqual((board.source, board.kind, board.battery), ("Bluetooth", "keyboard", 72))
        self.assertIsNone(board.manual)

    def test_standard_gatt_fallback(self):
        conn = Mock()
        obj = conn.get_object.return_value
        char = {"org.bluez.GattCharacteristic1": {"UUID": k.BATTERY_LEVEL, "Flags": ["read"]}}
        obj.GetManagedObjects.return_value = {
            "/dev": {"org.bluez.Device1": {"Connected": True, "Name": "Keychron V6 Max"}},
            "/dev2/char": char, "/dev/char": char}
        obj.ReadValue.return_value = bytes([0])
        board, = system.bluetooth_devices(conn)
        self.assertEqual(board.battery, 0)
        self.assertEqual(conn.get_object.call_args.args[1], "/dev/char")
        obj.ReadValue.return_value = bytes([255])
        board, = system.bluetooth_devices(conn)
        self.assertIsNone(board.battery)

    def test_multiple_boards(self):
        k.save(7)
        devices = [link(), link()]
        k.reconcile(devices)
        self.assertFalse(any(d.manual_allowed for d in devices))
