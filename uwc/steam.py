"""Steam Controller Puck. Listen to the slot interfaces without issuing commands."""

import os
import selectors
import time
from contextlib import ExitStack
from pathlib import Path

import hid

from .model import Device
from .receivers import STEAM


def power(data):
    if (len(data) == 15 and data[0] == 0x43 and data[1] in (1, 2, 4)
            and data[2] <= 100):
        return data[2], data[1] == 2
    return None


def listen(slots):
    readings = {}
    active = set()
    with ExitStack() as stack:
        events = stack.enter_context(selectors.DefaultSelector())
        for slot, path in slots.items():
            try:
                fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
                stack.callback(os.close, fd)
                events.register(fd, selectors.EVENT_READ, slot)
            except OSError:
                continue
        if not events.get_map():
            raise OSError("No accessible Steam slot")
        # A live slot normally emits 0x42 at ~270 Hz, but 0x43 only every ~3s.
        start = time.monotonic()
        while events.get_map():
            elapsed = time.monotonic() - start
            if elapsed >= 4 or (elapsed >= 0.3 and not active.difference(readings)):
                break
            for key, _ in events.select(0.1):
                slot = key.data
                try:
                    data = os.read(key.fd, 64)
                except BlockingIOError:
                    continue
                except OSError:
                    data = b""
                if not data:
                    events.unregister(key.fd)
                    active.discard(slot)
                elif data[0] == 0x42:
                    active.add(slot)
                elif (value := power(data)) is not None:
                    active.add(slot)
                    readings[slot] = value
                    events.unregister(key.fd)
    return {slot: readings.get(slot) for slot in sorted(active)}


def controllers():
    groups = {}
    for h in hid.enumerate(*STEAM):
        interface = h["interface_number"]
        if h["usage_page"] != 0xFF00 or interface not in range(2, 7):
            continue
        node = os.fsdecode(os.path.basename(h["path"]))
        # Group by USB port rather than by a serial number or hidraw index.
        port = (Path("/sys/class/hidraw") / node / "device").resolve().parents[1]
        slots = groups.setdefault(port, {})
        if h["usage"] == 1 and interface < 6:
            slots[interface - 1] = h["path"]
    for port, slots in groups.items():
        prefix = f"steam:{port.name}:"
        try:
            live = listen(slots)
        except OSError:
            yield Device("Steam Controller Puck", "gamepad", "USB", "error",
                         panel_id=prefix + "1", note="Нет доступа к интерфейсам контроллера")
            continue
        if not live:
            yield Device("Steam Controller Puck", "gamepad", "USB", "receiver",
                         panel_id=prefix + "1", note="Включите контроллер для чтения заряда")
        for slot, value in live.items():
            name = "Steam Controller" + (f" · {slot}" if len(live) > 1 else "")
            battery, charging = value if value is not None else (None, None)
            yield Device(name, "gamepad", f"Steam Puck · {slot}", "online",
                         battery, charging, panel_id=prefix + str(slot))
