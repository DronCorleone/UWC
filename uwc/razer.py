"""Read the mouse behind a Mouse Dock Pro using USB HID feature reports."""

import fcntl
import operator
import struct
import time
from contextlib import contextmanager
from dataclasses import dataclass
from functools import reduce

import hid

VID_PID = (0x1532, 0x00A4)
# (argument length, command class, query)
LEVEL = (2, 7, 0x80)
CHARGING = (2, 7, 0x84)
DPI = (7, 4, 0x85)
_SET_DPI = (7, 4, 0x05)


class NoReply(OSError):
    """The receiver did not get a reply from the mouse."""


@dataclass(frozen=True)
class Mouse:
    battery: int
    charging: bool | None
    dpi: tuple[int, int] | None
    product: int | None = None


def checksum(packet):
    return reduce(operator.xor, packet[2:88], 0)


def request(command, transaction):
    if command not in (LEVEL, CHARGING, DPI):
        raise ValueError("Unsupported query")
    packet = bytearray(90)
    packet[1] = transaction
    packet[5:8] = bytes(command)
    packet[88] = checksum(packet)
    return b"\0" + packet  # unnumbered HID report


def query(device, command, transaction):
    return _exchange(device, request(command, transaction))


def _exchange(device, report):
    if device.send_feature_report(report) != len(report):
        raise OSError("Incomplete HID write")
    for _ in range(12):
        time.sleep(0.01)
        raw = bytes(device.get_feature_report(0, 91))
        if len(raw) == 91 and raw[0] == 0:
            raw = raw[1:]
        if len(raw) != 90:
            raise OSError("Unexpected HID report size")
        if raw[0] in (0, 1):
            continue  # RF transaction still pending, do not resend
        if raw[1:8] != report[2:9] or checksum(raw) != raw[88]:
            raise OSError("Mismatched or corrupt HID reply")
        if raw[0] == 4:
            raise NoReply("No mouse response")
        if raw[0] != 2:
            raise OSError(f"Razer status 0x{raw[0]:02x}")
        return raw[8:8 + raw[5]]
    raise NoReply("Mouse timed out")


def _level(device):
    # Keep subsequent queries on the same route as the level reading.
    try:
        transaction = 0x1F
        level = query(device, LEVEL, transaction)[1]
    except NoReply:
        transaction = 0x2C
        level = query(device, LEVEL, transaction)[1]
    return transaction, round(level * 100 / 255)


def read_mouse(device):
    transaction, level = _level(device)
    try:
        status = query(device, CHARGING, transaction)[1]
        charging = bool(status) if status in (0, 1) else None
    except OSError:
        charging = None
    try:
        x, y = struct.unpack_from(">HH", query(device, DPI, transaction), 1)
        dpi = (x, y) if x and y else None
    except OSError:
        dpi = None
    return Mouse(level, charging, dpi)


def paths():
    return sorted({entry["path"] for entry in hid.enumerate(*VID_PID)
                   if entry["interface_number"] == 0})


@contextmanager
def _open(path):
    # Serialize UWC instances across the whole request/reply sequence.
    with open(path, "rb", buffering=0) as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if path not in paths():
            raise OSError("Dock disconnected")
        device = hid.device()
        device.open_path(path)
        try:
            yield device
        finally:
            device.close()


def read(path):
    from .basilisk import paired
    with _open(path) as device:
        mouse = read_mouse(device)
        try:
            products = paired(device)
        except OSError:
            return mouse
        return Mouse(mouse.battery, mouse.charging, mouse.dpi,
                     products[0] if len(products) == 1 else None)


def set_dpi(path, value):
    """Explicit live setting only. Do not write persistent DPI stages."""
    if type(value) is not int or not 100 <= value <= 16000:
        raise ValueError("Invalid DPI")
    with _open(path) as device:
        transaction, _ = _level(device)
        current = query(device, DPI, transaction)
        if not all(struct.unpack_from(">HH", current, 1)):
            raise OSError("No active DPI")
        packet = bytearray(request(DPI, transaction)[1:])
        packet[5:8] = bytes(_SET_DPI)
        struct.pack_into(">HH", packet, 9, value, value)
        packet[88] = checksum(packet)
        _exchange(device, b"\0" + packet)
        actual = struct.unpack_from(">HH", query(device, DPI, transaction), 1)
        if actual != (value, value):
            raise OSError("Mouse did not confirm the requested DPI")
