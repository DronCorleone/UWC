"""Small HID queries limited to known receiver control interfaces."""

import struct
import time
from itertools import count

import hid

SONY = (0x054C, 0x0EC2)
BLACKSHARK = (0x1532, 0x0555)
KEYCHRON = (0x3434, 0xD030)
STEAM = (0x28DE, 0x1304)
_transactions = count(1)


def paths(product, page):
    return sorted({h["path"] for h in hid.enumerate(*product)
                   if h["usage_page"] == page})


def exchange(path, request, parse):
    device = hid.device()
    device.open_path(path)
    try:
        if device.write(request) != len(request):
            raise OSError("Incomplete HID write")
        deadline = time.monotonic() + 0.6
        while (remaining := deadline - time.monotonic()) > 0:
            report = bytes(device.read(64, max(1, int(remaining * 1000))))
            if not report:
                break
            result = parse(report)
            if result is not None:
                return result
        raise TimeoutError("No matching receiver reply")
    finally:
        device.close()


def keyboard_slots(data):
    if len(data) != 32 or data[0] != 0xB2:
        return None
    return [(f"{vid:04x}:{pid:04x}", status == 1)
            for vid, pid, status in struct.iter_unpack("<HHB", data[2:17])
            if vid and pid and status in (0, 1)]


def keyboard(path):
    return exchange(path, b"\x00\xb2" + bytes(31), keyboard_slots)


def bud_levels(data, transaction):
    # Sony INZONE event 04, RET. Other events can arrive unsolicited.
    prefix = bytes.fromhex("02 12 04 ff 0f 00 96 c3 14 04 10") + transaction
    if len(data) < 20 or not data.startswith(prefix) or sum(data[5:19]) % 256 != data[19]:
        return None
    return {key: value for key, value in zip(("left", "right", "case"), data[14:19:2])
            if value <= 100}


def buds(path):
    txn = (next(_transactions) % 65536).to_bytes(2, "little")
    packet = bytes.fromhex("02 0c 01 00 fc 08 96 c3 41 04 01") + txn
    request = packet + bytes([sum(packet[6:]) % 256]) + bytes(50)
    return exchange(path, request, lambda data: bud_levels(data, txn))
