import unittest
from unittest.mock import Mock, patch

from uwc import razer, receivers
from tests.test_razer import reply


class ReceiverTests(unittest.TestCase):
    @patch("uwc.razer.time.sleep", lambda _: None)
    def test_full_mouse_on_and_off_dock(self):
        device = Mock()
        device.send_feature_report.return_value = 91
        for flag in (0, 1, 0):
            device.get_feature_report.side_effect = [
                reply(razer.LEVEL, [0, 255]), reply(razer.CHARGING, [0, flag]),
                reply(razer.DPI, [0, 9, 96, 9, 96])]
            mouse = razer.read_mouse(device)
            self.assertEqual(mouse.battery, 100)
            self.assertIs(mouse.charging, bool(flag))

    def test_slots(self):
        data = bytes.fromhex("b2 01 34 34 60 09 01 34 34 61 09 00")
        self.assertEqual(receivers.keyboard_slots(data.ljust(32, b"\0")),
                         [("3434:0960", True), ("3434:0961", False)])
        self.assertIsNone(receivers.keyboard_slots(data))

    def test_sony(self):
        data = bytes.fromhex("02 12 04 ff 0f 00 96 c3 14 04 10 01 00 00 40 00 ff ff 22")
        data += bytes([sum(data[5:]) % 256])
        txn = bytes([1, 0])
        self.assertEqual(receivers.bud_levels(data, txn), {"left": 64, "case": 34})
        self.assertIsNone(receivers.bud_levels(data, bytes(2)))
        self.assertIsNone(receivers.bud_levels(data[:-1] + b"\0", txn))
