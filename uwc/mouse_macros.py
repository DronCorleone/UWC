"""Small onboard macros. Only allocate free IDs, never replace an existing macro."""

import struct
import time
import uuid

from . import basilisk as b, razer


def compile_steps(steps):
    b._check(1 <= len(steps) <= 64, "Нужно от 1 до 64 шагов")
    data = bytearray()
    for kind, value in steps:
        if kind == "key" and 4 <= value <= 115:
            data.extend([1, value, 2, value])
        elif kind == "click" and 1 <= value <= 5:
            data.extend([8, 1 << (value-1), 8, 0])
        elif kind == "wheel" and value in (-1, 1):
            data.extend([10, value & 255])
        elif kind == "pause" and 1 <= value <= 60000:
            size = 1 if value < 256 else 2
            data.append(16 + size)
            data.extend(value.to_bytes(size, "big"))
        else:
            raise b.SettingsError("Недопустимый шаг макроса")
    return bytes(data)


def inventory(dev):
    count = int.from_bytes(b._get(dev, 6, 0x80, 2), "big")
    listing = b._get(dev, 6, 0x8B, 80)
    b._check(count <= 38 and int.from_bytes(listing[2:4], "big") == count)
    ids = struct.unpack_from(f">{count}H", listing, 4)
    b._check(listing[:2] == bytes(2) and len(set(ids)) == count and 0 not in ids)
    return ids


def titles(dev, ids):
    names = {}
    for number in ids:
        try:
            raw = bytearray()
            for offset in (0, 64):
                prefix = struct.pack(">HH", number, offset)
                chunk = b._get(dev, 6, 0x84, 80, prefix)
                b._check(chunk[:4] == prefix)
                raw.extend(chunk[6:70])
                if 0 in raw[20:]:
                    break
            name = raw[20:119].split(b"\0")[0].decode("utf-8").strip()
            if name and name.isprintable():
                names[number] = name
        except (b.SettingsError, OSError, UnicodeError):
            continue
    return names


def read_data(dev, number):
    size = b._get(dev, 6, 0x88, 6, struct.pack(">H", number))
    entry, length = struct.unpack(">HI", size)
    b._check(entry == number and 0 < length <= 4096)
    result = bytearray()
    while len(result) < length:
        header = struct.pack(">HIB", number, len(result), min(72, length - len(result)))
        chunk = b._get(dev, 6, 0x89, 80, header)
        b._check(chunk[:7] == header)
        result.extend(chunk[7:7+header[6]])
    return bytes(result)


def create(path, snapshot, name, steps):
    data = compile_steps(steps)
    title = name.strip().encode("utf-8")
    b._check(0 < len(title) <= 99, "Название макроса должно занимать до 99 байт")
    with razer._open(path) as dev:
        b._check(b.identify(dev) == snapshot.profile)
        used = inventory(dev)
        b._check(used == snapshot.macros and len(used) < 38, "Обновите список макросов")
        maximum, _, available, _ = struct.unpack(">HIII", b._get(dev, 6, 0x8E, 14))
        free = next((i for i in range(1, maximum+1) if i not in used), None)
        b._check(free and available >= ((len(data)+511)//256)*256, "Не хватает памяти макросов")
        meta = (uuid.uuid4().bytes_le + struct.pack("<I", len(data)) + title).ljust(250, b"\0")
        # No retry of allocation: a timeout can also mean that it succeeded.
        try:
            b._set(dev, 6, 8, struct.pack(">HI", free, len(data)))
            for offset in range(0, 250, 64):
                time.sleep(0.01)
                b._set(dev, 6, 4, struct.pack(">HHH", free, offset, 250) + meta[offset:offset+64])
            for offset in range(0, len(data), 72):
                time.sleep(0.01)
                chunk = data[offset:offset+72]
                b._set(dev, 6, 9, struct.pack(">HIB", free, offset, len(chunk)) + chunk)
            b._check(free in inventory(dev) and read_data(dev, free) == data)
        except (OSError, b.SettingsError) as exc:
            raise b.SettingsError(f"Проверьте макрос {free}. Запись могла завершиться частично.") from exc


def remove(path, snapshot, number):
    with razer._open(path) as dev:
        b._check(b.identify(dev) == snapshot.profile)
        b._check(snapshot.macros == inventory(dev) and number in snapshot.macros)
        for profile in b.assigned(dev):
            for slot in b.BUTTONS:
                for layer in (0, 1):
                    prefix = bytes([profile, slot, layer])
                    data = b._get(dev, 2, 0x8C, 10, prefix)
                    b._check(data[:3] == prefix, "Удаление отменено. Не удалось проверить оба слоя кнопок.")
                    if data[3] in (3, 4, 5, 15) and int.from_bytes(data[5:7], "big") == number:
                        raise b.SettingsError(f"Сначала снимите назначение в профиле {profile}")
        b._set(dev, 6, 3, number.to_bytes(2, "big"))
        b._check(number not in inventory(dev), "Удаление не подтверждено")
