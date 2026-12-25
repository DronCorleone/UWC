import os
import unittest
from unittest.mock import patch

from uwc import steam


class SteamTests(unittest.TestCase):
    def test_power(self):
        for state, level, charging in [(1, 0, False), (2, 68, True), (4, 100, False)]:
            data = bytes((0x43, state, level)) + bytes(12)
            self.assertEqual(steam.power(data), (level, charging))
        for bad in (b"", bytes(15), b"C\1\x10", b"C\3\x45" + bytes(12),
                    b"C\1\xff" + bytes(12), b"B\1\x55" + bytes(12)):
            self.assertIsNone(steam.power(bad))

    def test_multiple_controllers_and_closure(self):
        fds = []
        for state, level in ((1, 96), (2, 25)):
            reader, writer = os.pipe()
            os.write(writer, bytes([0x43, state, level]) + bytes(12))
            os.close(writer)
            fds.append(reader)
        with patch.object(steam.os, "open", side_effect=fds):
            self.assertEqual(steam.listen({1: "a", 3: "b"}), {1: (96, False), 3: (25, True)})
        for fd in fds:
            with self.assertRaises(OSError):
                os.fstat(fd)
