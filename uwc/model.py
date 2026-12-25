"""One snapshot, independent of the transport used to obtain it."""

from dataclasses import dataclass, field


@dataclass
class Device:
    name: str
    kind: str
    source: str
    state: str
    battery: int | None = None
    charging: bool | None = None
    dpi: tuple[int, int] | None = None
    parts: dict[str, int] = field(default_factory=dict)
    note: str = ""
    volume: int | None = None
    muted: bool | None = None
    # Local handles never appear in JSON, logs or the UI.
    sink: int | None = field(default=None, repr=False)
    bluez: str | None = field(default=None, repr=False)
    mouse: bytes | None = field(default=None, repr=False)

    def public(self):
        return {key: value for key, value in vars(self).items()
                if key not in ("sink", "bluez", "mouse") and value is not None}

    @property
    def details(self):
        values = []
        if self.battery is not None:
            values.append(f"{self.battery}%")
        if self.charging is not None:
            values.append("Заряжается" if self.charging else "Не заряжается")
        if self.dpi:
            x, y = self.dpi
            values.append(f"{x} DPI" if x == y else f"{x} × {y} DPI")
        if self.volume is not None:
            values.append("Без звука" if self.muted else f"Громкость {self.volume}%")
        return "  ·  ".join(values)


STATES = {
    "online": "На связи", "offline": "Отключено", "receiver": "Только приёмник",
    "sleep": "Нет ответа", "error": "Ошибка чтения",
}
