"""BlackShark V2 Pro 2023 (1532:0555), vendor interrupt reports on interface 3."""

import fcntl
import time

import hid

from .receivers import BLACKSHARK

REMOTE = bytes.fromhex("02 80 07 00 00 50 41 0e 00 02 e1")
GET = bytes.fromhex("02 80 08 00 00 50 41 08 00 03")
PERCENT = 0x21
CHARGE = 0x2A


def decode(data, command):
    if (len(data) >= 16 and data[:5] == b"\x02\x0ePI\x08"
            and data[12:15] == bytes((command, 1, 1))):
        value = data[15]
        if command == PERCENT and value <= 100:
            return value
        if command == CHARGE and value in (0, 1, 2):
            return value == 1
    return None


def send(device, payload):
    if device.write(payload.ljust(64, b"\0")) != 64:
        raise OSError("Incomplete BlackShark report")


def query(device, command):
    if command not in (PERCENT, CHARGE):
        raise ValueError("Invalid power query")
    try:
        # The first frame after idle may only wake the receiver.
        send(device, REMOTE + b"\x01")
        for _ in range(2):
            time.sleep(0.035)
            send(device, REMOTE + b"\x01")
            time.sleep(0.035)
            send(device, GET + bytes([command]))
            deadline = time.monotonic() + 0.35
            while time.monotonic() < deadline:
                value = decode(bytes(device.read(64, 50)), command)
                if value is not None:
                    return value
        return None
    finally:
        send(device, REMOTE + b"\x00")
        time.sleep(0.035)


def read(path):
    with open(path, "rb", buffering=0) as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if not any(h["path"] == path and h["interface_number"] == 3
                   and h["usage_page"] == 0xFF00 and h["usage"] == 1
                   for h in hid.enumerate(*BLACKSHARK)):
            raise OSError("Receiver disconnected")
        device = hid.device()
        device.open_path(path)
        try:
            battery = query(device, PERCENT)
            if battery is None:
                raise TimeoutError("Headset not responding")
            return battery, query(device, CHARGE)
        finally:
            device.close()
