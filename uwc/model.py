"""One snapshot, independent of the transport used to obtain it."""

from dataclasses import asdict, dataclass, field

from .keychron import Observation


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
    manual: Observation | None = None
    v6_max: bool = False
    manual_allowed: bool = False
    # Local handles never appear in JSON, logs or the UI.
    panel_id: str = field(default="", repr=False)
    sink: int | None = field(default=None, repr=False)
    bluez: str | None = field(default=None, repr=False)
    mouse: bytes | None = field(default=None, repr=False)

    def public(self):
        hidden = {"panel_id", "sink", "bluez", "mouse", "manual", "v6_max", "manual_allowed"}
        data = {k: v for k, v in vars(self).items() if k not in hidden and v is not None}
        if self.manual:
            data["manual"] = {**asdict(self.manual), "source": "Fn+B", "range": self.manual.bounds}
        return data

    @property
    def details(self):
        values = []
        if self.battery is not None:
            values.append(f"{self.battery}%")
        if self.manual:
            values.append(f"{self.manual.level} · Fn+B · {self.manual.stamp}")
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
