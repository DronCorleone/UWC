"""Profile-aware Basilisk V3 Pro controls over Mouse Dock Pro.

Reads are isolated from writes. Settings use typed values or the compact button
and lighting payloads. The GUI cannot supply command codes or target addresses.
"""

import struct
import time
from dataclasses import dataclass

from . import razer

MOUSE, DOCK = 0x1F, 0xFF
PID = 0x00AB
NAME = "Razer Basilisk V3 Pro"
RATES = (125, 500, 1000, 2000, 4000, 8000)
ZONES = {1: "Колесо", 4: "Логотип", 10: "Контур", 15: "Станция"}
BUTTONS = {
    1: "Левая кнопка", 2: "Правая кнопка", 3: "Нажатие колеса",
    4: "Боковая назад", 5: "Боковая вперёд", 15: "Боковая DPI",
    9: "Прокрутка вверх", 10: "Прокрутка вниз", 52: "Наклон влево",
    53: "Наклон вправо", 96: "Кнопка DPI", 106: "Режим колеса", 14: "Профиль снизу",
}


class SettingsError(Exception):
    pass


def _check(ok, message="Недопустимое значение"):
    if not ok:
        raise SettingsError(message)


def _report(dev, group, cmd, size, args=b"", target=MOUSE):
    _check(len(args) <= size <= 80)
    packet = bytearray(90)
    packet[1] = target
    packet[5:8] = bytes([size, group, cmd])
    packet[8:8+len(args)] = args
    packet[88] = razer.checksum(packet)
    return razer._exchange(dev, b"\0" + packet)


def _get(dev, group, cmd, size, args=b"", target=MOUSE):
    _check(cmd >= 128)
    for attempt in range(2):
        try:
            return _report(dev, group, cmd, size, args, target)
        except OSError:
            if attempt:
                raise
            time.sleep(0.02)


def _set(dev, group, cmd, args, target=MOUSE):
    _check(cmd < 128)
    return _report(dev, group, cmd, len(args), args, target)


def paired(dev):
    data = _get(dev, 0, 0xBF, 80, target=DOCK)
    return [int.from_bytes(data[i+1:i+3], "big") for i in range(1, min(79, 1+3*data[0]), 3)
            if data[i] == 1]


def identify(dev):
    _check(paired(dev) == [PID], "Проверьте подключение Basilisk V3 Pro к доку")
    active = _get(dev, 5, 0x84, 1)[0]
    _check(1 <= active <= 5, "Неизвестный профиль")
    return active


def assigned(dev):
    count = _get(dev, 5, 0x80, 1)[0]
    _check(1 <= count <= 5)
    result = _get(dev, 5, 0x81, count + 1)
    _check(result[0] == 5 and all(1 <= v <= 5 for v in result[1:]))
    return tuple(result[1:])


def select_profile(path, expected, slot):
    with razer._open(path) as dev:
        _check(identify(dev) == expected and slot in assigned(dev), "Профиль недоступен")
        if expected != slot:
            _set(dev, 5, 4, bytes([slot]))
            time.sleep(0.1)
            _check(identify(dev) == slot, "Профиль не переключился")


def _xy(x, y):
    _check(all(type(z) is int and 100 <= z <= 30000 for z in (x, y)), "DPI от 100 до 30 000")
    return struct.pack(">HH", x, y)


def stage_table(profile, active, rows):
    _check(1 <= active <= len(rows) <= 5, "Выберите активную ступень")
    data = bytes([profile, active, len(rows)])
    for index, pair in enumerate(rows, 1):
        data += bytes([index]) + _xy(*pair) + bytes(2)
    return data.ljust(38, b"\0")


def stages(data):
    count = data[2]
    _check(1 <= data[1] <= count <= 5)
    rows = []
    for i in range(count):
        token, x, y = struct.unpack_from(">BHH", data, 3 + i * 7)
        _check(token == i + 1)
        _xy(x, y)
        rows.append([x, y])
    return [data[1], rows]


def tracking(dev):
    state = _get(dev, 11, 0x83, 3, b"\0\4")
    lift = _get(dev, 11, 0x8B, 4, b"\0\4")
    levels = _get(dev, 11, 0x85, 11, b"\0\4")
    _check(state[:2] == lift[:2] == levels[:2] == b"\0\4")
    if state[2] == 0 and lift[2] == 1 and lift[3] < 3:
        return [lift[3]+1]
    _check(state[2] == 1 and lift[2] == 4 and levels[3] < levels[2] <= 25)
    return [levels[2]+1, levels[3]+1]


def _setting(dev, profile, name):
    bank = bytes([profile])
    if name == "dpi":
        return list(struct.unpack_from(">HH", _get(dev, 4, 0x85, 7), 1))
    if name == "stages":
        return stages(_get(dev, 4, 0x86, 38, bank))
    if name == "rate":
        code = _get(dev, 0, 0xC0, 2, b"\x00")[1]
        _check(code in [8000 // n for n in RATES])
        return 8000 // code
    if name == "idle":
        return int.from_bytes(_get(dev, 7, 0x83, 2), "big")
    if name == "threshold":
        return _get(dev, 7, 0x81, 1)[0]
    if name == "tracking":
        return tracking(dev)
    if name in WHEEL:
        data = _get(dev, 2, WHEEL[name] | 128, 2, bank)
        _check(data[0] == profile and data[1] <= 1)
        return data[1]
    kind, index = name.split("/")
    index = int(index)
    if kind in ("button", "shift"):
        header = bytes([profile, index, int(kind == "shift")])
        data = _get(dev, 2, 0x8C, 10, header)
        _check(data[:3] == header)
        return data[3:].hex()
    target = DOCK if index == 15 else MOUSE
    args = bytes([1 if target == DOCK else profile, index])
    if kind == "brightness":
        data = _get(dev, 15, 0x84, 3, args, target)
        _check(data[:2] == args)
        return data[2]
    _check(kind == "effect")
    data = _get(dev, 15, 0x82, 12, args, target)
    _check(data[1] == index and data[5] <= 2)
    return data[2:6 + data[5]*3].hex()


WHEEL = {"free": 0x14, "accel": 0x16, "smart": 0x17}


@dataclass
class Snapshot:
    profile: int
    assigned: tuple
    firmware: str
    values: dict
    macros: tuple = ()


def inspect(path):
    with razer._open(path) as dev:
        profile = identify(dev)
        slots = assigned(dev)
        _check(profile in slots, "Обновите список профилей")
        version = ".".join(map(str, _get(dev, 0, 0x81, 2)))
        names = ["rate", "tracking", "idle", "threshold", *WHEEL, "stages", "dpi"]
        for zone in ZONES:
            names.extend([f"brightness/{zone}", f"effect/{zone}"])
        try:
            inventory = _get(dev, 2, 0x84, 32)
            for slot in inventory[1:1+inventory[0]]:
                if slot in BUTTONS:
                    names.append(f"button/{slot}")
                    names.append(f"shift/{slot}")
        except OSError:
            pass
        values = {}
        for name in names:
            try:
                values[name] = _setting(dev, profile, name)
            except (OSError, SettingsError):
                continue
        _check(profile == identify(dev), "Профиль изменился во время чтения")
        try:
            count = int.from_bytes(_get(dev, 6, 0x80, 2), "big")
            listing = _get(dev, 6, 0x8B, 80)
            _check(count <= 38 and int.from_bytes(listing[2:4], "big") == count)
            macros = tuple(struct.unpack_from(f">{count}H", listing, 4))
        except (SettingsError, OSError):
            macros = None
        return Snapshot(profile, slots, version, values, macros)
