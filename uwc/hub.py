"""Discovery. A connected USB receiver alone does not mean its peer is online."""

import os
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import basilisk, blackshark, keychron, razer, receivers as rx, system
from .model import Device
from .steam import controllers


def read_error(item, path):
    item.state = "error"
    item.note = ("Нет доступа к HID" if not os.access(path, os.R_OK | os.W_OK)
                 else "Не удалось прочитать ответ")


def usb_port(path):
    node = Path("/sys/class/hidraw") / os.path.basename(os.fsdecode(path)) / "device"
    return node.resolve().parents[1].name if node.exists() else node.parent.name


def mice():
    for path in razer.paths():
        item = Device("Мышь Razer", "mouse", "Mouse Dock Pro", "online", panel_id=usb_port(path))
        try:
            mouse = razer.read(path)
            item.battery, item.charging, item.dpi = mouse.battery, mouse.charging, mouse.dpi
            if mouse.product == basilisk.PID:
                item.name = basilisk.NAME
                item.mouse = path
            if mouse.dpi:
                item.mouse = path
        except razer.NoReply:
            item.state = "sleep"
            item.note = "Подвигайте мышью и обновите"
        except OSError:
            read_error(item, path)
        yield item


def keyboards():
    for path in rx.paths(rx.KEYCHRON, 0xFF60):
        item = Device("Keychron Link", "keyboard", "USB", "receiver", panel_id=f"keyboard:{usb_port(path)}:0")
        try:
            slots = rx.keyboard(path)
        except TimeoutError:
            slots = []
        except OSError:
            read_error(item, path)
            slots = []
        if not slots:
            yield item
        for slot, (model, online) in enumerate(slots):
            name = "Keychron V6 Max" if model == keychron.V6_MAX else "Клавиатура Keychron"
            yield Device(name, "keyboard", "Keychron Link", "online" if online else "offline",
                         v6_max=model == keychron.V6_MAX, panel_id=f"keyboard:{usb_port(path)}:{slot}",
                         note="" if model == keychron.V6_MAX else model.upper())


def audio(outputs):
    for product, page, name in [(rx.SONY, 0xFF04, "Sony INZONE Buds"),
                                (rx.BLACKSHARK, 0xFF00, "Razer BlackShark V2 Pro")]:
        paths = rx.paths(product, page)
        for path in paths:
            item = Device(name, "buds" if product == rx.SONY else "headset", "USB", "receiver", panel_id=f"{product}:{usb_port(path)}")
            if product == rx.SONY:
                try:
                    item.parts = rx.buds(path)
                    live = [v for k, v in item.parts.items() if k != "case"]
                    if live:
                        item.battery = min(live)
                        item.state = "online"
                    labels = {"left": "Л", "right": "П", "case": "Кейс*"}
                    item.note = "   ".join(f"{labels[k]} {v}%" for k, v in item.parts.items())
                except TimeoutError:
                    pass
                except OSError:
                    read_error(item, path)
            else:
                try:
                    item.battery, item.charging = blackshark.read(path)
                    item.state = "online"
                except TimeoutError:
                    item.note = "Нет ответа от гарнитуры"
                except PermissionError:
                    item.note = "Нет доступа к HID · установите правило 70-uwc-blackshark.rules"
                except OSError:
                    read_error(item, path)
            candidates = outputs.get(product, [])
            if len(paths) == len(candidates) == 1:
                item.sink, item.volume, item.muted = candidates[0]
            yield item


def scan():
    devices, warnings = [], []
    try:
        outputs = system.audio_outputs()
    except (OSError, ValueError, subprocess.SubprocessError):
        outputs = {}
        warnings.append("Управление звуком недоступно (pactl)")
    # Listen for periodic Puck reports while the other receivers are queried.
    providers = [("Mouse Dock Pro", mice), ("Keychron", keyboards),
                 ("Аудио", lambda: audio(outputs)), ("Steam", controllers)]
    with ThreadPoolExecutor(max_workers=len(providers)) as pool:
        pending = [(name, pool.submit(list, provider())) for name, provider in providers]
        for name, task in pending:
            try:
                devices.extend(task.result())
            except OSError:
                warnings.append(f"{name} · ошибка доступа к HID")
    system.desktop(devices, warnings)
    keychron.reconcile(devices)
    return devices, warnings
