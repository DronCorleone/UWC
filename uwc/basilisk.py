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
        live = _get(dev, 0, 0xC0, 2, b"\x00")
        saved = _get(dev, 0, 0xC0, 2, b"\x01")
        code = live[1]
        _check(live[0] == 0 and saved == bytes([1, code]), "Частоты опроса различаются")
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
    macros: tuple | None = ()
    macro_names: dict | None = None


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
            from .mouse_macros import inventory as macro_ids, titles
            macros = macro_ids(dev)
        except (SettingsError, OSError):
            macros = None
        return Snapshot(profile, slots, version, values, macros, titles(dev, macros) if macros else {})


def block(*values):
    return bytes(values).ljust(7, b"\0").hex()


ACTIONS = {
    "Щелчок слева": block(1, 1, 1), "Щелчок справа": block(1, 1, 2),
    "Средняя кнопка": block(1, 1, 3), "Назад": block(1, 1, 4), "Вперёд": block(1, 1, 5),
    "Двойной щелчок": block(11, 1, 1), "Прокрутка вверх": block(1, 1, 9),
    "Прокрутка вниз": block(1, 1, 10), "Прокрутка влево": block(14, 1, 104, 0, 20),
    "Прокрутка вправо": block(14, 1, 105, 0, 20), "Режим колеса": block(18, 1, 1),
    "DPI по кругу": block(6, 1, 6), "DPI выше": block(6, 1, 1), "DPI ниже": block(6, 1, 2),
    **{f"Ступень DPI {i}": block(6, 2, 3, i) for i in range(1, 6)},
    "Смена профиля": block(7, 1, 4), "Профили в обратном порядке": block(7, 1, 5),
    "Следующий профиль": block(7, 1, 1), "Предыдущий профиль": block(7, 1, 2),
    "Звук вкл/выкл": block(10, 2, 0, 226), "Громче": block(10, 2, 0, 233),
    "Тише": block(10, 2, 0, 234), "Воспроизвести / пауза": block(10, 2, 0, 205),
    "Следующий трек": block(10, 2, 0, 181), "Предыдущий трек": block(10, 2, 0, 182),
    "Отключить": block(0),
}


MACRO_MODES = {3: "Повторить", 4: "Пока зажата", 5: "До второго нажатия", 15: "По шагам"}


def valid_button(value, macros):
    if value in ACTIONS.values():
        return True
    b = bytes.fromhex(value)
    if len(b) != 7:
        return False
    if b[:2] == b"\x02\x02":
        return (4 <= b[3] <= 115 or (b[3] == 0 and b[2] != 0)) and not any(b[4:])
    if b[:2] == bytes([13, 4]):
        return 4 <= b[3] <= 115 and 20 <= int.from_bytes(b[4:6], "big") <= 1000 and not b[6]
    if b[:3] in (b"\x06\x05\x05", b"\x06\x01\x05"):
        return all(100 <= v <= 30000 for v in struct.unpack(">HH", b[3:]))
    if b[0] in MACRO_MODES and b[0] != 3:
        return b[1] == 2 and int.from_bytes(b[2:4], "big") in (macros or ()) and not any(b[4:])
    if b[:2] == b"\x03\x03":
        return int.from_bytes(b[2:4], "big") in (macros or ()) and b[4] > 0 and not any(b[5:])
    if b[:2] == b"\x0e\x03":
        return 1 <= b[2] <= 5 and 20 <= int.from_bytes(b[3:5], "big") <= 1000 and not any(b[5:])
    return False


def effect_valid(data):
    if len(data) < 4:
        return False
    effect, variant, speed, count = data[:4]
    if len(data) != 4 + 3 * count:
        return False
    if effect in (0, 3):
        return variant == speed == count == 0
    if effect == 1:
        return variant == speed == 0 and count == 1
    if effect == 2:
        return variant == count <= 2 and speed == 0
    if effect == 4:
        return variant in (1, 2) and speed == 40 and count == 0
    return effect == 5 and variant == 0 and speed in (1, 2, 3, 4) and count == 1


def commands(snapshot, name, value):
    """Compile a setting to a bounded list of (class, command, args, route)."""
    profile = snapshot.profile
    _check(name in snapshot.values, "Параметр недоступен")
    if name == "dpi":
        return [(4, 5, b"\0" + _xy(*value) + bytes(2), MOUSE)]
    if name == "stages":
        return [(4, 6, stage_table(profile, *value), MOUSE)]
    if name == "rate":
        _check(value in RATES)
        return [(0, 0x40, bytes([p, 8000 // value]), MOUSE) for p in (0, 1)]
    if name == "idle":
        _check(60 <= value <= 900)
        return [(7, 3, value.to_bytes(2, "big"), MOUSE)]
    if name == "threshold":
        _check(12 <= value <= 255)
        return [(7, 1, bytes([value]), MOUSE)]
    if name in WHEEL:
        _check(value in (0, 1))
        return [(2, WHEEL[name], bytes([profile, value]), MOUSE)]
    if name == "tracking":
        if len(value) == 1:
            _check(1 <= value[0] <= 3)
            return [(11, 3, b"\0\4\0", MOUSE), (11, 11, bytes([0, 4, 1, value[0]-1]), MOUSE)]
        lift, land = value
        _check(1 <= land < lift <= 26, "Уровень посадки должен быть ниже отрыва")
        return [(11, 3, b"\0\4\1", MOUSE), (11, 11, b"\0\4\4\0", MOUSE),
                (11, 5, bytes([0, 4, lift-1, land-1]) + bytes(7), MOUSE)]
    kind, index = name.split("/")
    index = int(index)
    if kind in ("button", "shift"):
        _check(index in BUTTONS and valid_button(value, snapshot.macros), "Назначение недоступно")
        header = bytes([profile, index, int(kind == "shift")])
        return [(2, 12, header + bytes.fromhex(value), MOUSE)]
    _check(index in ZONES and kind in ("effect", "brightness"))
    target = DOCK if index == 15 else MOUSE
    # Dock reads expose 0x0f, but its write endpoint is ZERO_LED.
    prefix = b"\x01\x00" if target == DOCK else bytes([profile, index])
    if kind == "brightness":
        _check(0 <= value <= 255)
        return [(15, 4, prefix + bytes([value]), target)]
    data = bytes.fromhex(value)
    _check(effect_valid(data), "Неизвестный эффект")
    return [(15, 2, prefix + data, target)]


def send_frame(path, profile, colors):
    """Submit one volatile RGB frame. There is no per-cell readback."""
    _check(len(colors) == 14 and all(isinstance(c, bytes) and len(c) == 3 for c in colors))
    with razer._open(path) as dev:
        _check(identify(dev) == profile, "Изменился профиль. Обновите данные")
        payload = bytes([1, 0, 0, 13, 0]) + b"".join(colors)
        _set(dev, 15, 3, payload, MOUSE)
    return "Док принял кадр. Проверьте цвета на мыши, обратного чтения точек нет."


def _write(dev, snapshot, name, value, reports):
    for report in reports:
        _set(dev, *report)
    for delay in (0.03, 0.1, 0.2):
        time.sleep(delay)
        if _setting(dev, snapshot.profile, name) == value:
            return
    raise SettingsError(f"Мышь не подтвердила параметр «{name}»")


def apply(path, snapshot, changes):
    """Preflight every change. Stop on conflicts and verify rollback on failure."""
    original = snapshot.values
    proposed = original | changes
    primary = block(1, 1, 1)
    # Wheel pulses cannot hold a primary click for a drag.
    clicks = {f"button/{i}" for i in (1, 2, 3, 4, 5, 15, 96) if proposed.get(f"button/{i}") == primary}
    edit_buttons = any(k.startswith("button/") for k in changes)
    if edit_buttons:
        _check(clicks, "Сохраните левый щелчок на основной, боковой или DPI-кнопке")
    names = [name for name, value in changes.items() if original.get(name) != value]
    if not names:
        return
    # Install a replacement primary click before moving the original. DPI last:
    # selecting a stage can also change the live sensitivity.
    if "stages" in names:
        _check("dpi" in original, "Не удалось прочитать текущий DPI")
        if "dpi" not in names:
            names.append("dpi")
    names.sort(key=lambda k: 0 if k in clicks else 3 if k == "dpi" else 2 if k == "rate" else 1)
    plan = {key: commands(snapshot, key, proposed[key]) for key in names}
    undo = {key: commands(snapshot, key, original[key]) for key in names}
    preflight = set(undo)
    if edit_buttons:
        preflight.update(clicks)
    with razer._open(path) as dev:
        _check(identify(dev) == snapshot.profile, "Изменился профиль. Обновите данные")
        if any(key.startswith(("button/", "shift/")) and int(proposed[key][:2], 16) in MACRO_MODES
               for key in names):
            from .mouse_macros import inventory
            _check(snapshot.macros == inventory(dev), "Изменился список макросов")
        for key in preflight:
            _check(_setting(dev, snapshot.profile, key) == original[key],
                   f"Параметр «{key}» уже изменился. Обновите данные")
        attempted = []
        try:
            for key in names:
                if key == "dpi" and "stages" in plan and _setting(dev, snapshot.profile, key) == proposed[key]:
                    continue
                attempted.append(key)
                _write(dev, snapshot, key, proposed[key], plan[key])
            _check(identify(dev) == snapshot.profile)
            for key in preflight:
                _check(_setting(dev, snapshot.profile, key) == proposed[key])
        except (OSError, SettingsError) as error:
            failed = []
            rollback = list(reversed(attempted))
            if "stages" in rollback and "dpi" in undo:
                rollback = [k for k in rollback if k != "dpi"] + ["dpi"]
            for key in rollback:
                try:
                    _check(identify(dev) == snapshot.profile)
                    if key in clicks:
                        _check(not any(original[k] == primary for k in failed))
                    # An interrupted dual-bank update can leave the two rates unequal.
                    if key in ("rate", "tracking") or _setting(dev, snapshot.profile, key) != original[key]:
                        _write(dev, snapshot, key, original[key], undo[key])
                except (OSError, SettingsError):
                    failed.append(key)
            if failed:
                raise SettingsError("Проверьте настройки вручную. Не подтверждён возврат " +
                                    ", ".join(failed)) from error
            raise SettingsError(f"Не удалось применить «{attempted[-1]}». Исходные значения проверены.") from error
