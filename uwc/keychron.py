"""Stock Keychron V6 Max. Live Bluetooth levels and explicit Fn+B observations."""

import json
import os
import re
import tempfile
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path

V6_MAX = "3434:0960"
BATTERY_LEVEL = "00002a19-0000-1000-8000-00805f9b34fb"


def is_v6(name):
    return bool(re.search(r"\bkeychron[ _-]*v6[ _-]*max\b", name, re.I))


@dataclass(frozen=True)
class Observation:
    keys: int
    measured_at: str

    def __post_init__(self):
        if type(self.keys) is not int or not 1 <= self.keys <= 10:
            raise ValueError("Expected 1–10 illuminated keys")
        if datetime.fromisoformat(self.measured_at).tzinfo is None:
            raise ValueError("Missing timezone")

    @property
    def bounds(self):
        # The indicator rounds UP to a full segment, showing at least one.
        return (0 if self.keys == 1 else self.keys * 10 - 9, self.keys * 10)

    @property
    def level(self):
        low, high = self.bounds
        return f"{low}–{high}%"

    @property
    def stamp(self):
        return datetime.fromisoformat(self.measured_at).astimezone().strftime("%d.%m.%Y %H:%M")


def location():
    base = os.getenv("XDG_STATE_HOME") or Path.home() / ".local/state"
    return Path(base) / "uwc" / "v6-max.json"


def save(keys, measured_at=None):
    path = location()
    if keys is None:
        path.unlink(missing_ok=True)
        return
    reading = Observation(keys, measured_at or datetime.now().astimezone().isoformat(timespec="seconds"))
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as file:
        json.dump(asdict(reading), file)
    os.replace(file.name, path)


def load():
    try:
        return Observation(**json.loads(location().read_text()))
    except (OSError, ValueError, TypeError):
        return None


def bluetooth_level(connection, objects, device_path):
    """Use only the standard Battery Level characteristic on this connected board."""
    for path, interfaces in objects.items():
        char = interfaces.get("org.bluez.GattCharacteristic1", {})
        if (not path.startswith(device_path + "/") or char.get("UUID") != BATTERY_LEVEL
                or "read" not in char.get("Flags", ())):
            continue
        try:
            proxy = connection.get_object("org.bluez", path, introspect=False)
            raw = bytes(proxy.ReadValue({}, dbus_interface="org.bluez.GattCharacteristic1",
                                        signature="a{sv}", timeout=2))
        except Exception:
            continue
        if len(raw) == 1 and raw[0] <= 100:
            return raw[0]
    return None


def reconcile(devices):
    """Prefer a live radio link. Avoid assigning observations across ambiguous boards."""
    links = [d for d in devices if d.v6_max and d.source == "Keychron Link"]
    bluetooth = [d for d in devices if d.v6_max and d.source == "Bluetooth"]
    if len(links) > 1 or len(bluetooth) > 1:
        return
    if links and bluetooth and bluetooth[0].state == "online" and links[0].state == "offline":
        index = devices.index(links[0])
        devices.remove(bluetooth[0])
        devices[index] = bluetooth[0]
    active = [d for d in devices if d.v6_max and d.state == "online"]
    if len(active) == 1 and active[0].battery is None:
        active[0].manual_allowed = True
        active[0].manual = load()
