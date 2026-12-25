"""One session-bus feed for all Plasma panels, using the existing hub scan."""

import hashlib
import json

from PySide6.QtCore import ClassInfo, QObject, Signal, Slot
from PySide6.QtDBus import QDBusConnection, QDBusMessage

from .model import STATES

SERVICE = "io.github.DronCorleone.UWC"
INTERFACE = SERVICE + ".Panel"
PATH = "/Panel"


def key(device):
    # Neither a Bluetooth address nor a USB path needs to leave the application.
    if device.v6_max:
        identity = "keychron-v6-max"
    elif device.source == "Mouse Dock Pro":
        identity = "dock:" + device.panel_id
    else:
        identity = device.bluez or device.panel_id or f"{device.source}:{device.name}"
    return hashlib.sha256(identity.encode()).hexdigest()


def keys(devices):
    ids = [key(d) for d in devices]
    # Keep multiple boards separate if both transports are present at once.
    return [key_for_link(d) if d.v6_max and ids.count(k) > 1 else k
            for d, k in zip(devices, ids)]


def key_for_link(device):
    return hashlib.sha256((device.bluez or device.panel_id or device.source).encode()).hexdigest()


def entry(device, threshold):
    level = device.battery
    text = "—" if level is None else f"{level}%"
    detail = [STATES[device.state]]
    if device.manual and level is None:
        text = device.manual.level
        detail.append(f"Вручную · Fn+B · {device.manual.stamp}")
    elif level is None:
        detail.append("Нет данных о заряде")
    if device.charging:
        detail.append("Заряжается")
    if device.parts:
        detail.append(device.note)
    return dict(name=device.name, kind=device.kind, text=text,
                detail=" · ".join(detail), charging=bool(device.charging),
                low=bool(threshold and level is not None and level <= threshold and not device.charging),
                unknown=text == "—", manual=bool(device.manual and level is None))


@ClassInfo(**{"D-Bus Interface": INTERFACE})
class Panel(QObject):
    DevicesChanged = Signal(str)
    selected = Signal(int)

    def __init__(self, settings, parent=None):
        super().__init__(parent)
        self.settings = settings
        self.pins = set(settings.value("panel/pins", [], type=list) or [])
        self.indices = []
        self.payload = "[]"
        self.bus = None

    def serve(self):
        bus = QDBusConnection.sessionBus()
        flags = QDBusConnection.ExportAllSlots
        if bus.registerObject(PATH, self, flags):
            if bus.registerService(SERVICE):
                self.bus = bus
                return True
            bus.unregisterObject(PATH)
        return False

    def close(self):
        if self.bus:
            self.bus.unregisterService(SERVICE)
            self.bus.unregisterObject(PATH)
            self.bus = None

    @Slot(result=str)
    def Devices(self):
        return self.payload

    @Slot(int)
    def Show(self, index):
        if 0 <= index < len(self.indices):
            self.selected.emit(self.indices[index])

    def toggle(self, identity, checked):
        if checked:
            self.pins.add(identity)
        else:
            self.pins.discard(identity)
        self.settings.setValue("panel/pins", sorted(self.pins))
        self.settings.sync()

    def update(self, devices, threshold):
        self.indices = [i for i, k in enumerate(keys(devices)) if k in self.pins]
        payload = json.dumps([entry(devices[i], threshold) for i in self.indices], ensure_ascii=False)
        if payload == self.payload:
            return
        self.payload = payload
        self.DevicesChanged.emit(payload)
        if self.bus:
            message = QDBusMessage.createSignal(PATH, INTERFACE, "DevicesChanged")
            message.setArguments([payload])
            self.bus.send(message)
