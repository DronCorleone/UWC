import unittest
from unittest.mock import Mock, patch

from uwc import razer as r


def reply(command, args, status=2, transaction=0x1F):
    data = bytearray(r.request(command, transaction)[1:])
    data[0] = status
    data[8:8 + len(args)] = args
    data[88] = r.checksum(data)
    return bytes(data)


@patch("uwc.razer.time.sleep", lambda _: None)
class DockTests(unittest.TestCase):
    def setUp(self):
        self.dev = Mock()
        self.dev.send_feature_report.return_value = 91

    def test_wire_format(self):
        req = r.request(r.LEVEL, 0x1F)
        self.assertEqual(req, bytes.fromhex("00 00 1f 00 00 00 02 07 80") +
                         bytes(80) + bytes.fromhex("85 00"))

    def test_busy_then_success(self):
        self.dev.get_feature_report.side_effect = [
            bytes(91), reply(r.LEVEL, [], 1), b"\0" + reply(r.LEVEL, [0, 128]),
            reply(r.CHARGING, [0, 1]), reply(r.DPI, [0, 9, 96, 9, 96])]
        self.assertEqual(r.read_mouse(self.dev), r.Mouse(50, True, (2400, 2400)))
        self.assertEqual(self.dev.send_feature_report.call_count, 3)

    def test_sleep_is_not_empty(self):
        self.dev.get_feature_report.return_value = bytes(90)
        with self.assertRaises(r.NoReply):
            r.read_mouse(self.dev)

    def test_alternate_route_and_partial_data(self):
        self.dev.get_feature_report.side_effect = [
            reply(r.LEVEL, [], 4), reply(r.LEVEL, [0, 255], 2, 0x2C),
            reply(r.CHARGING, [], 5, 0x2C), OSError()]
        self.assertEqual(r.read_mouse(self.dev), r.Mouse(100, None, None))

    def test_invalid_replies(self):
        good = reply(r.LEVEL, [0, 0])
        for bad in (good[:-1], good[:-2] + bytes(2), reply(r.CHARGING, [0, 0]),
                    reply(r.LEVEL, [0, 0], transaction=0xFF), reply(r.LEVEL, [], 3)):
            self.dev.get_feature_report.return_value = bad
            with self.assertRaises(OSError):
                r.query(self.dev, r.LEVEL, 0x1F)

    def test_filter_interfaces(self):
        with patch.object(r.hid, "enumerate", return_value=[
            dict(path=b"a", interface_number=0), dict(path=b"a", interface_number=0),
            dict(path=b"b", interface_number=2)]):
            self.assertEqual(r.paths(), [b"a"])

    def test_explicit_dpi_ram_only_and_verify(self):
        with patch.object(r, "_open") as handle:
            device = handle.return_value.__enter__.return_value
            device.send_feature_report.return_value = 91
            answer = bytearray(reply(r.DPI, []))
            answer[7] = 5
            answer[88] = r.checksum(answer)
            device.get_feature_report.side_effect = [
                reply(r.LEVEL, [0, 100]), reply(r.DPI, [0, 9, 96, 9, 96]),
                bytes(answer), reply(r.DPI, [0, 3, 32, 3, 32])]
            r.set_dpi(b"test", 800)
            report = device.send_feature_report.call_args_list[2].args[0]
            self.assertEqual(report[6:16], bytes.fromhex("07 04 05 00 03 20 03 20 00 00"))
            self.assertEqual(report[89], r.checksum(report[1:]))
            with self.assertRaises(ValueError):
                r.set_dpi(b"test", 0)
