"""Optional Linux D-Bus providers and user-initiated audio actions."""

import json
import subprocess

from . import keychron
from .model import Device


def bus():
    import dbus
    return dbus.SystemBus(private=True)


def bluetooth_devices(connection):
    manager = connection.get_object("org.bluez", "/", introspect=False)
    objects = manager.GetManagedObjects(
        dbus_interface="org.freedesktop.DBus.ObjectManager", timeout=3)
    for path, interfaces in objects.items():
        info = interfaces.get("org.bluez.Device1")
        if not info or not (info.get("Paired") or info.get("Connected")):
            continue
        icon = info.get("Icon", "")
        kind = {"input-keyboard": "keyboard", "input-mouse": "mouse",
                "audio-headset": "headset", "audio-headphones": "headset",
                "input-gaming": "gamepad"}.get(icon, "bluetooth")
        online = bool(info.get("Connected"))
        percentage = interfaces.get("org.bluez.Battery1", {}).get("Percentage")
        name = info.get("Alias") or info.get("Name")
        if not name or name.replace("-", ":") == info.get("Address"):
            name = "Bluetooth"
        v6 = keychron.is_v6(info.get("Name", "")) or keychron.is_v6(name)
        if percentage is not None and not 0 <= percentage <= 100:
            percentage = None
        if v6 and online and percentage is None:
            percentage = keychron.bluetooth_level(connection, objects, path)
        yield Device(str(name), "keyboard" if v6 else kind, "Bluetooth",
                     "online" if online else "offline",
                     int(percentage) if online and percentage is not None else None,
                     bluez=str(path), v6_max=v6)


def connect(path, enable):
    connection = bus()
    try:
        device = connection.get_object("org.bluez", path, introspect=False)
        method = device.Connect if enable else device.Disconnect
        method(dbus_interface="org.bluez.Device1", timeout=20)
    finally:
        connection.close()


def power_devices(connection):
    service = "org.freedesktop.UPower"
    root = connection.get_object(service, "/org/freedesktop/UPower", introspect=False)
    for path in root.EnumerateDevices(dbus_interface=service, timeout=3):
        obj = connection.get_object(service, path, introspect=False)
        props = obj.GetAll(service + ".Device", dbus_interface="org.freedesktop.DBus.Properties",
                           signature="s", timeout=3)
        if props.get("PowerSupply") or not props.get("IsPresent") or props.get("Type") in (1, 3):
            continue
        kind = {5: "mouse", 6: "keyboard", 12: "gamepad", 17: "headset",
                19: "headset"}.get(props.get("Type"), "device")
        level = props.get("Percentage")
        if level is None or not 0 <= level <= 100 or props.get("BatteryLevel") == 1:
            level = None
        charging = {1: True, 2: False, 4: False}.get(props.get("State"))
        item = Device(str(props.get("Model") or "Периферия"), kind, "UPower", "online",
                      round(level) if level is not None else None, charging, panel_id="power:" + str(path))
        yield str(props.get("NativePath", "")), item


def desktop(devices, warnings):
    try:
        connection = bus()
    except Exception:
        warnings.append("Системная шина D-Bus недоступна")
        return
    try:
        if connection.name_has_owner("org.bluez"):
            try:
                devices.extend(bluetooth_devices(connection))
            except Exception:
                warnings.append("Не удалось получить устройства BlueZ")
        try:
            by_path = {d.bluez: d for d in devices if d.bluez}
            for path, power in power_devices(connection):
                if path in by_path:
                    device = by_path[path]
                    if device.state == "online":
                        if device.battery is None:
                            device.battery = power.battery
                        device.charging = power.charging
                else:
                    devices.append(power)
        except Exception:
            warnings.append("Не удалось получить показания UPower")
    finally:
        connection.close()


def audio_outputs():
    result = subprocess.run(["pactl", "-f", "json", "list", "sinks"],
                            capture_output=True, check=True, timeout=3)
    outputs = {}
    for sink in json.loads(result.stdout):
        props = sink["properties"]
        if props.get("device.bus") != "usb":
            continue
        try:
            product = tuple(int(props[k], 16) for k in ("device.vendor.id", "device.product.id"))
            volume = max(v["value"] for v in sink["volume"].values())
        except (KeyError, ValueError, TypeError):
            continue
        outputs.setdefault(product, []).append(
            (int(sink["index"]), round(100 * volume / 65536), bool(sink["mute"])))
    return outputs


def audio_action(index, action, value):
    if action == "mute":
        args = ["set-sink-mute", str(index), "1" if value else "0"]
    elif action == "volume" and 0 <= value <= 100:
        args = ["set-sink-volume", str(index), f"{value}%"]
    else:
        raise ValueError("Invalid audio action")
    subprocess.run(["pactl", *args], check=True, capture_output=True, timeout=3)
