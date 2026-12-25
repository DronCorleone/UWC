import unittest
from unittest.mock import patch, Mock

from uwc import basilisk as b


class ProtocolTests(unittest.TestCase):
    def setUp(self):
        self.snap = b.Snapshot(1, (1,), "2.1", {
            "rate": 1000, "button/1": b.block(1, 1, 1), "button/4": b.block(1, 1, 4),
            "free": 0, "dpi": [2400, 2400], "tracking": [2], "brightness/15": 191,
            "effect/1": "03000000", "threshold": 76, "idle": 300,
            "stages": [2, [[800, 800], [2400, 2400]]],
        })

    def test_scoped_commands(self):
        self.assertEqual(b.commands(self.snap, "free", 1), [(2, 20, b"\1\1", 31)])
        self.assertEqual(b.commands(self.snap, "dpi", [2450, 2400])[0][2],
                         bytes.fromhex("00 09 92 09 60 00 00"))
        self.assertEqual(b.commands(self.snap, "brightness/15", 10), [(15, 4, b"\1\x0f\x0a", 255)])
        self.assertEqual(b.commands(self.snap, "rate", 4000),
                         [(0, 64, b"\0\2", 31), (0, 64, b"\1\2", 31)])
        self.assertEqual(b.commands(self.snap, "tracking", [13, 12])[-1][2],
                         b"\0\4\x0c\x0b" + bytes(7))

    def test_stage_tokens(self):
        rows = [[800, 900], [2000, 2400], [30000, 30000]]
        payload = b.stage_table(1, 3, rows)
        self.assertEqual(len(payload), 38)
        self.assertEqual(b.stages(payload), [3, rows])
        with self.assertRaises(b.SettingsError):
            b.stage_table(1, 4, rows)

    def test_preflight(self):
        for key, value in [("button/1", b.block(0)), ("button/4", "ffffff"), ("rate", 200),
                           ("dpi", [0, 1000]), ("tracking", [12, 12]), ("effect/1", "ff00"),
                           ("threshold", 0), ("idle", 1000), ("unknown", 1)]:
            with self.subTest(key=key), self.assertRaises(b.SettingsError):
                b.apply(b"path", self.snap, {key: value})

    @patch("uwc.basilisk.time.sleep")
    @patch("uwc.razer._open")
    @patch("uwc.basilisk.identify", return_value=1)
    def test_partial_failure_restores_settings(self, *_):
        current = {"free": 0, "dpi": [2400, 2400]}

        def write(dev, group, cmd, args, route):
            if group == 2:
                current["free"] = args[1]
            else:
                raise OSError("no response")

        with patch.object(b, "_setting", side_effect=lambda d, p, k: current[k]), \
                patch.object(b, "_set", side_effect=write):
            with self.assertRaisesRegex(b.SettingsError, "Исходные значения"):
                b.apply(b"path", self.snap, {"free": 1, "dpi": [2000, 2000]})
            self.assertEqual(current["free"], 0)

    @patch("uwc.razer._open")
    @patch("uwc.basilisk.identify", return_value=3)
    @patch("uwc.basilisk._set")
    def test_changed_profile_prevents_write(self, send, *_):
        with self.assertRaises(b.SettingsError):
            b.apply(b"path", self.snap, {"free": 1})
        send.assert_not_called()

    @patch("uwc.basilisk._get", return_value=bytes.fromhex("020100ab00ffff")+bytes(73))
    def test_link(self, _):
        self.assertEqual(b.paired(Mock()), [b.PID])
