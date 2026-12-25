import unittest
from unittest.mock import Mock, patch

from uwc import blackshark as b, hub


def reply(command, value):
    data = bytes.fromhex("02 0e 50 49 08 00 00 00 03 00 04 00")
    return (data + bytes([command, 1, 1, value])).ljust(64, b"\0")


class BlackSharkTests(unittest.TestCase):
    def test_validate_replies(self):
        self.assertEqual(b.decode(reply(b.PERCENT, 0), b.PERCENT), 0)
        self.assertIsNone(b.decode(reply(b.PERCENT, 101), b.PERCENT))
        self.assertIsNone(b.decode(reply(b.PERCENT, 10), b.CHARGE))
        self.assertIsNone(b.decode(reply(b.PERCENT, 10)[:15], b.PERCENT))
        self.assertIs(b.decode(reply(b.CHARGE, 1), b.CHARGE), True)
        self.assertIs(b.decode(reply(b.CHARGE, 0), b.CHARGE), False)
        self.assertIsNone(b.decode(reply(b.CHARGE, 255), b.CHARGE))

    @patch("uwc.blackshark.time.sleep")
    def test_cleanup_even_on_disconnect(self, _):
        device = Mock()
        device.write.return_value = 64
        device.read.side_effect = [bytes(64), reply(b.PERCENT, 97), OSError()]
        self.assertEqual(b.query(device, b.PERCENT), 97)
        with self.assertRaises(OSError):
            b.query(device, b.CHARGE)
        writes = [c.args[0] for c in device.write.call_args_list]
        self.assertEqual(writes[2][:11].hex(), "0280080000504108000321")
        self.assertEqual(writes[-1][:12].hex(), "028007000050410e0002e100")

    @patch("uwc.receivers.paths", side_effect=[[], [b"dev"]])
    @patch("uwc.blackshark.read", return_value=(87, False))
    def test_headset_and_volume_independent(self, *_):
        item, = hub.audio({hub.rx.BLACKSHARK: [(7, 40, True)]})
        self.assertEqual((item.state, item.battery, item.charging), ("online", 87, False))
        self.assertEqual(item.volume, 40)
