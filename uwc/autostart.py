"""Manage this user's XDG login entry for the installed UWC launcher."""

import os
import tempfile
from pathlib import Path


MARKER = "X-UWC-Managed=true"


def location():
    base = os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config"
    return Path(base) / "autostart" / "uwc.desktop"


def _read(path):
    if path.is_symlink():
        raise FileExistsError("Ссылка uwc.desktop создана вне UWC")
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except FileNotFoundError:
        return None
    if MARKER not in lines:
        raise FileExistsError("Файл автозапуска uwc.desktop создан вне UWC")
    return dict(line.split("=", 1) for line in lines if "=" in line)


def enabled():
    entry = _read(location())
    return bool(entry and entry.get("Hidden", "false").lower() != "true" and entry.get("Exec"))


def _command(launcher):
    # Exec has two escaping layers, desktop entry strings and quoted arguments.
    value = str(launcher)
    if any(c in value for c in "\n\r\t="):
        raise ValueError("Недопустимый путь к UWC")
    value = "".join("\\" + c if c in '\\"$`' else c for c in value)
    value = value.replace("\\", "\\\\").replace("%", "%%")
    return f'"{value}" --tray'


def set_enabled(active):
    path = location()
    current = _read(path)
    if not active:
        if current is not None:
            path.unlink(missing_ok=True)
        return
    launcher = Path.home() / ".local/bin/uwc"
    if not launcher.is_file() or not os.access(launcher, os.X_OK):
        raise FileNotFoundError("Установите UWC командой ./install.sh")
    data = f"""[Desktop Entry]
Type=Application
Name=UWC
Comment=Start Universal Wireless Controller in the system tray
Comment[ru]=Запуск UWC в системном трее
Exec={_command(launcher)}
Terminal=false
StartupNotify=false
{MARKER}
"""
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, encoding="utf-8", mode="w", delete=False) as tmp:
        pending = Path(tmp.name)
        try:
            tmp.write(data)
            tmp.close()
            if current is None:
                # A concurrent login-settings edit must not be overwritten.
                os.link(pending, path)
            else:
                pending.replace(path)
        finally:
            pending.unlink(missing_ok=True)
