import struct
import unittest
from unittest.mock import patch

from uwc import basilisk as b, mouse_macros as m


class MacroTests(unittest.TestCase):
    def setUp(self):
        self.snap = b.Snapshot(1, (1,), "2.1", {}, (1, 3))
        self.entries = {1: b"old", 3: b"other"}
        self.meta = bytearray(250)
        for obj, key, options in [
            (m.razer, "_open", {}), (b, "identify", {"return_value": 1}),
            (b, "assigned", {"return_value": (1,)}), (m.time, "sleep", {}),
            (b, "_get", {"side_effect": self.read}), (b, "_set", {"side_effect": self.write}),
        ]:
            mock = patch.object(obj, key, **options)
            self.addCleanup(mock.stop)
            mock.start()

    def read(self, dev, group, cmd, size, args=b""):
        if group == 2:
            return args + bytes(7)
        self.assertEqual(group, 6)
        count = len(self.entries)
        if cmd == 0x80:
            return struct.pack(">H", count)
        if cmd == 0x8B:
            return struct.pack(f">HH{count}H", 0, count, *self.entries).ljust(size, b"\0")
        if cmd == 0x8E:
            return struct.pack(">HIII", 32, 8192, 1024, 0)
        data = self.entries[int.from_bytes(args[:2], "big")]
        if cmd == 0x84:
            offset = int.from_bytes(args[2:], "big")
            return args + b"\0\xfa" + self.meta[offset:offset+74]
        if cmd == 0x88:
            return args + struct.pack(">I", len(data))
        self.assertEqual(cmd, 0x89)
        number, offset, length = struct.unpack(">HIB", args)
        return (args + data[offset:offset+length]).ljust(size, b"\0")

    def write(self, dev, group, cmd, args):
        self.assertEqual(group, 6)
        self.assertLessEqual(len(args), 80)
        if cmd == 8:
            number, size = struct.unpack(">HI", args)
            self.assertNotIn(number, self.entries)
            self.entries[number] = bytearray(size)
        elif cmd == 4:
            number, offset, size = struct.unpack_from(">HHH", args)
            self.assertEqual(size, 250)
            self.meta[offset:offset+len(args)-6] = args[6:]
        elif cmd == 3:
            del self.entries[int.from_bytes(args, "big")]
        else:
            self.assertEqual(cmd, 9)
            number, offset, length = struct.unpack_from(">HIB", args)
            self.assertEqual(length, len(args)-7)
            self.entries[number][offset:offset+length] = args[7:]

    def test_multi_chunk_roundtrip(self):
        steps = [("key", 4), ("pause", 500), ("click", 2), ("wheel", -1)] * 16
        title = "Пример" * 6
        m.create(b"path", self.snap, title, steps)
        self.assertEqual(self.entries[2], bytes.fromhex("010402041201f4080208000aff") * 16)
        self.assertEqual(m.titles(None, [2]), {2: title})
        self.assertEqual(self.entries[1], b"old")
        self.assertEqual(self.entries[3], b"other")

    def test_invalid_steps_and_stale_list(self):
        for steps in [[], [("key", 1)], [("pause", -1)], [("wheel", 1)] * 65]:
            with self.assertRaises(b.SettingsError):
                m.create(b"path", self.snap, "Demo", steps)
        self.entries[2] = b"new"
        with self.assertRaises(b.SettingsError):
            m.create(b"path", self.snap, "Demo", [("key", 4)])
        b._set.assert_not_called()

    def test_partial_write_never_retries_or_deletes(self):
        b._set.side_effect = OSError()
        with self.assertRaisesRegex(b.SettingsError, "частично"):
            m.create(b"path", self.snap, "Demo", [("click", 1)])
        self.assertEqual(b._set.call_count, 1)

    def test_corrupt_readback(self):
        with patch.object(m, "read_data", return_value=b"wrong"):
            with self.assertRaisesRegex(b.SettingsError, "частично"):
                m.create(b"path", self.snap, "Demo", [("key", 4)])

    def test_reject_delete_on_uncertain_layer_or_binding(self):
        for layer, action in [(0, b.block(0)), (1, b.block(4, 2, 0, 3))]:
            def reply(dev, group, cmd, size, args=b""):
                if group == 2 and args[2]:
                    return args[:2] + bytes([layer]) + bytes.fromhex(action)
                return self.read(dev, group, cmd, size, args)
            b._get.side_effect = reply
            with self.assertRaises(b.SettingsError):
                m.remove(b"path", self.snap, 3)
        b._set.assert_not_called()

    def test_delete_unused(self):
        m.remove(b"path", self.snap, 3)
        self.assertEqual(self.entries, {1: b"old"})
