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
        self.assertEqual(b.commands(self.snap, "brightness/15", 10), [(15, 4, b"\1\0\x0a", 255)])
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

    @patch("uwc.razer._open")
    @patch("uwc.basilisk.identify", return_value=1)
    @patch("uwc.basilisk.time.sleep")
    def test_stage_write_preserves_live_override(self, *_):
        self.snap.values["dpi"] = [900, 950]
        current = self.snap.values.copy()
        updated = [2, [[850, 850], [2400, 2400]]]

        def write(dev, group, cmd, args, route):
            if cmd == 6:
                current["stages"] = b.stages(args)
                current["dpi"] = [2400, 2400]
            else:
                current["dpi"] = list(b.struct.unpack_from(">HH", args, 1))

        with patch.object(b, "_setting", side_effect=lambda d, p, k: current[k]), \
                patch.object(b, "_set", side_effect=write):
            b.apply(b"path", self.snap, {"stages": updated})
        self.assertEqual(current, self.snap.values | {"stages": updated})

    @patch("uwc.razer._open")
    @patch("uwc.basilisk.identify", return_value=1)
    @patch("uwc.basilisk.time.sleep")
    def test_primary_click_survives_failed_rollback(self, *_):
        current = self.snap.values.copy()
        primary = current["button/1"]
        self.snap.values["button/9"] = b.block(1, 1, 9)
        with self.assertRaises(b.SettingsError):
            b.apply(b"path", self.snap, {"button/1": b.block(0), "button/9": primary})

        def write(dev, group, cmd, args, route):
            if args[1] == 1 and args[3:].hex() == primary:
                raise OSError()
            current[f"button/{args[1]}"] = args[3:].hex()
            self.assertIn(primary, (current["button/1"], current["button/4"]))
            if args[1] == 1:
                raise OSError()

        with patch.object(b, "_setting", side_effect=lambda d, p, k: current[k]), \
                patch.object(b, "_set", side_effect=write), self.assertRaisesRegex(b.SettingsError, "вручную"):
            b.apply(b"path", self.snap, {"button/1": b.block(0), "button/4": primary})
        self.assertEqual(current["button/4"], primary)

    def test_rate_checks_both_banks(self):
        with patch.object(b, "_get", side_effect=[b"\0\x08", b"\x01\x04"]):
            with self.assertRaises(b.SettingsError):
                b._setting(None, 1, "rate")

    @patch("uwc.razer._open")
    @patch("uwc.basilisk.identify", return_value=1)
    @patch("uwc.basilisk._set")
    def test_temporary_frame(self, send, *_):
        colors = [bytes((i, 1, 2)) for i in range(14)]
        for invalid in [[], colors[:-1], colors + [b"abc"], [b"ab"] * 14]:
            with self.assertRaises(b.SettingsError):
                b.send_frame(b"path", 1, invalid)
        send.assert_not_called()
        b.send_frame(b"path", 1, colors)
        self.assertEqual(send.call_args.args[1:], (15, 3, bytes([1, 0, 0, 13, 0]) + b"".join(colors), 31))

    @patch("uwc.basilisk._get", return_value=bytes([1, 15, 72]))
    def test_dock_reads_and_writes_different_leds(self, read):
        self.assertEqual(b._setting(None, 1, "brightness/15"), 72)
        self.assertEqual(read.call_args.args[-2:], (bytes([1, 15]), 255))
        self.snap.values["effect/15"] = "03000000"
        self.assertEqual(b.commands(self.snap, "effect/15", "00000000"),
                         [(15, 2, bytes([1, 0, 0, 0, 0, 0]), 255)])
