"""Qt desktop window and tray. No hardware I/O on the UI thread."""

import sys
import time
from pathlib import Path

from PySide6.QtCore import QObject, QSettings, QStandardPaths, QThread, QTimer, Qt, Signal, Slot
from PySide6.QtGui import QColor, QIcon, QPainter
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QFrame, QHBoxLayout, QInputDialog, QLabel, QMenu, QMessageBox,
    QProgressBar, QPushButton, QScrollArea, QSystemTrayIcon, QVBoxLayout, QWidget,
)

from . import __version__, autostart, basilisk, hub, keychron, panel, razer, system
from .art import Artwork, icon
from .model import STATES

LOGO = str(Path(__file__).with_name("uwc.svg"))
GREEN = "#69efbd"
DIM = "#9caebd"
STYLE = """
QWidget { color: #eef4f7; font: 14px "Noto Sans"; }
QWidget#main, QDialog, QMessageBox { background: #12171e; }
QFrame#rail, QScrollArea, QScrollArea QWidget { background: #191f28; border: 0; }
QLabel { background: transparent; }
QFrame#card { background: #1c232d; border: 1px solid #2a3440; border-radius: 15px; }
QLineEdit { background: #262f3a; color: #eef4f7; }
QPushButton, QSpinBox { background: #262f3a; border: 1px solid #36414c;
    padding: 8px 13px; border-radius: 9px; font-weight: 600; }
QPushButton:hover { background: #35434e; }
QPushButton:pressed { background: #3a4e5e; }
QPushButton:disabled { color: #84949f; }
QPushButton#row { text-align: left; padding: 0; border: 1px solid transparent;
    border-radius: 12px; background: transparent; }
QPushButton#row:hover { background: #232c37; }
QPushButton#row:checked { background: #213b39; border: 1px solid #356156; }
QPushButton#row QWidget { background: transparent; }
QCheckBox[uwcSwitch="true"] { color: #bfced9; font-size: 13px; spacing: 8px; }
QCheckBox[uwcSwitch="true"]:checked { color: #69efbd; }
QCheckBox[uwcSwitch="true"]:hover { color: #eff8ff; }
QCheckBox[uwcSwitch="true"]::indicator { width: 32px; height: 18px; border: 0; background: transparent; }
QProgressBar { background: #36434e; border: 0; border-radius: 4px; }
QProgressBar::chunk { background: #69efbd; border-radius: 4px; }
QMenu { background: #212933; padding: 6px; border: 1px solid #3c4651; }
QMenu::item { padding: 7px 20px; }
QMenu::item:selected { background: #33434e; }
QToolTip { color: #eef4f7; background:#242c36; }
"""


def label(text, size=14, color=DIM, weight=400):
    widget = QLabel(text)
    widget.setTextFormat(Qt.PlainText)
    widget.setStyleSheet(f"font-size: {size}px; color: {color}; font-weight: {weight};"
                          "background: transparent;")
    return widget


def button(text, callback):
    widget = QPushButton(text)
    widget.setCursor(Qt.PointingHandCursor)
    widget.clicked.connect(callback)
    return widget


def layout(parent, horizontal=False, padding=0, spacing=8):
    result = QHBoxLayout(parent) if horizontal else QVBoxLayout(parent)
    result.setContentsMargins(padding, padding, padding, padding)
    result.setSpacing(spacing)
    return result


def clear(box):
    while box.count():
        item = box.takeAt(0)
        if item.widget():
            item.widget().hide()
            item.widget().deleteLater()
        elif item.layout():
            clear(item.layout())


def level_text(device):
    if device.manual:
        return f"{device.manual.level} · Fn+B"
    if device.battery is None:
        return ""
    return ("⚡ " if device.charging else "") + f"{device.battery}%"


def device_row(device, selected, callback):
    row = button("", callback)
    row.setObjectName("row")
    row.setCheckable(True)
    row.setChecked(selected)
    row.setAccessibleName(f"{device.name} {STATES[device.state]} {level_text(device)}")
    row.setFixedHeight(75)
    line = layout(row, True, 12, 12)
    symbol = QLabel()
    symbol.setPixmap(icon(device.kind, GREEN if selected else DIM))
    line.addWidget(symbol)
    info = layout(None, spacing=3)
    name = label("", 14, "#f0f5f9", 600)
    name.setText(name.fontMetrics().elidedText(device.name, Qt.ElideRight, 203))
    info.addWidget(name)
    status = layout(None, True)
    status.addWidget(label(STATES[device.state], 12, GREEN if device.state == "online" else DIM))
    status.addStretch()
    status.addWidget(label(level_text(device), 12, "#dce8ee", 600))
    info.addLayout(status)
    line.addLayout(info, 1)
    for child in row.findChildren(QLabel):
        child.setAttribute(Qt.WA_TransparentForMouseEvents)
    return row


class Switch(QCheckBox):
    """Keep the native checkbox semantics, paint a high-contrast switch."""

    def __init__(self, title, name, tooltip):
        super().__init__(title)
        self.setObjectName(name)
        self.setProperty("uwcSwitch", True)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip(tooltip)

    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(Qt.NoPen)
        enabled = self.isChecked()
        top = (self.height() - 18) // 2
        painter.setBrush(QColor(GREEN if enabled else "#4b5c6e"))
        painter.drawRoundedRect(0, top, 32, 18, 9, 9)
        painter.setBrush(QColor("#16372f" if enabled else "#e2e8ef"))
        painter.drawEllipse(17 if enabled else 3, top + 3, 12, 12)
        painter.end()


class Worker(QObject):
    finished = Signal(object, object, str)

    @Slot(object)
    def inspect(self, action):
        error = ""
        if action:
            try:
                action()
            except Exception:
                error = "Устройство не подтвердило изменение. Проверьте текущее состояние."
        try:
            devices, warnings = hub.scan()
        except Exception as exc:
            devices, warnings = [], [f"Ошибка опроса ({type(exc).__name__})"]
        self.finished.emit(devices, warnings, error)


class Window(QWidget):
    inspect = Signal(object)

    def __init__(self):
        super().__init__()
        self.setWindowTitle("UWC — Беспроводные устройства")
        self.setObjectName("main")
        self.setMinimumSize(840, 590)
        self.resize(930, 640)
        self.settings = QSettings("UWC", "UWC")
        self.panel = panel.Panel(self.settings, self)
        self.panel.selected.connect(self.show_device)
        self.devices = []
        self.selected = 0
        self.notified = set()
        self.pending = 0
        self.thread = QThread(self)
        self.worker = Worker()
        self.worker.moveToThread(self.thread)
        self.inspect.connect(self.worker.inspect)
        self.worker.finished.connect(self.updated)
        self.thread.finished.connect(self.worker.deleteLater)
        self.thread.start()
        self.timer = QTimer(self)
        self.timer.setInterval(10000)
        self.timer.timeout.connect(self.refresh)
        self.build()
        self.setup_tray()
        self.timer.start()
        self.refresh()

    def build(self):
        main = layout(self, True, spacing=0)
        rail = QFrame()
        rail.setObjectName("rail")
        rail.setFixedWidth(314)
        main.addWidget(rail)
        sidebar = layout(rail, padding=17, spacing=14)
        brand = layout(None, True, 6, 12)
        logo = QLabel()
        logo.setPixmap(QIcon(LOGO).pixmap(38, 38))
        brand.addWidget(logo)
        brand.addWidget(label("UWC", 24, "#f2f7fa", 750))
        brand.addWidget(label(__version__, 12))
        brand.addStretch()
        self.refresh_button = button("", self.refresh)
        self.refresh_button.setIcon(QIcon(icon("refresh", "#c5d4de")))
        self.refresh_button.setFixedSize(38, 38)
        self.refresh_button.setToolTip("Обновить")
        self.refresh_button.setAccessibleName("Обновить")
        brand.addWidget(self.refresh_button)
        sidebar.addLayout(brand)
        self.count = label("  УСТРОЙСТВА", 12, DIM, 650)
        sidebar.addWidget(self.count)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        inner = QWidget()
        self.rows = layout(inner, spacing=4)
        scroll.setWidget(inner)
        sidebar.addWidget(scroll, 1)
        self.alerts = button("", self.set_alert)
        self.show_threshold()
        sidebar.addWidget(self.alerts)
        self.login = Switch("Автозапуск при входе", "autostart",
                            "Запускать UWC в трее при входе в систему")
        self.login.clicked.connect(self.set_autostart)
        sidebar.addWidget(self.login, 0, Qt.AlignHCenter)
        self.stamp = label("Поиск устройств…", 12)
        self.stamp.setAlignment(Qt.AlignCenter)
        sidebar.addWidget(self.stamp)
        body = layout(None, padding=30, spacing=10)
        self.detail = layout(None, spacing=12)
        self.detail.addWidget(label("Поиск устройств…"))
        body.addLayout(self.detail, 1)
        self.warning = label("", 12, "#ffcb81")
        self.warning.setWordWrap(True)
        self.warning.hide()
        body.addWidget(self.warning)
        main.addLayout(body, 1)

    def setup_tray(self):
        self.tray = QSystemTrayIcon(QIcon(LOGO), self)
        self.menu = QMenu(self)
        self.menu.addAction("Открыть UWC", self.reveal)
        self.menu.addAction("Обновить", self.refresh)
        self.menu.addSeparator()
        self.login_action = self.menu.addAction("Автозапуск при входе")
        self.login_action.setCheckable(True)
        self.login_action.triggered.connect(self.set_autostart)
        self.menu.aboutToShow.connect(self.sync_autostart)
        self.sync_autostart()
        self.menu.addAction("Выход", QApplication.quit)
        self.tray.setContextMenu(self.menu)
        self.tray.activated.connect(self.tray_activated)
        self.tray.show()

    def sync_autostart(self):
        try:
            active = autostart.enabled()
        except OSError as exc:
            active = False
            self.login.setToolTip(str(exc))
        else:
            self.login.setToolTip("Запускать UWC в трее при входе в систему")
        self.login.setChecked(active)
        self.login_action.setChecked(active)

    def set_autostart(self, checked):
        try:
            autostart.set_enabled(checked)
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, "Автозапуск UWC", str(exc))
        self.sync_autostart()

    def tray_activated(self, reason):
        if reason == QSystemTrayIcon.Trigger:
            self.reveal()

    def show_device(self, index):
        self.select(index)
        self.reveal()

    def pin_device(self, identity, checked):
        self.panel.toggle(identity, checked)
        self.panel.update(self.devices, self.threshold)

    def reveal(self):
        self.sync_autostart()
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def closeEvent(self, event):
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.hide()
            event.ignore()
        else:
            QApplication.quit()

    def shutdown(self):
        self.timer.stop()
        self.panel.close()
        self.tray.hide()
        self.thread.quit()
        self.thread.wait()

    def refresh(self):
        if not self.pending:
            self.submit(None)

    def submit(self, action):
        self.pending += 1
        self.refresh_button.setEnabled(False)
        self.stamp.setText("Обновление…" if not action else "Применение…")
        self.inspect.emit(action)

    @Slot(object, object, str)
    def updated(self, devices, warnings, error):
        self.pending -= 1
        if not self.pending:
            self.refresh_button.setEnabled(True)
            self.stamp.setText(time.strftime("Обновлено в %H:%M:%S"))
        self.warning.setText("  ·  ".join(warnings))
        self.warning.setVisible(bool(warnings))
        self.panel.update(devices, self.threshold)
        self.update_tooltip(devices)
        self.check_levels(devices)
        if devices != self.devices or not devices:
            if self.devices:
                identity = panel.keys(self.devices)[self.selected]
                incoming = panel.keys(devices)
                if identity in incoming:
                    self.selected = incoming.index(identity)
                else:
                    self.selected = min(self.selected, max(len(devices)-1, 0))
            self.devices = devices
            self.select(self.selected)
        if error:
            QMessageBox.warning(self, "UWC", error)

    def update_tooltip(self, devices):
        self.tray.setToolTip("\n".join(
            f"{d.name}   {level_text(d) or STATES[d.state]}" for d in devices) or "UWC")

    def show_threshold(self):
        self.threshold = self.settings.value("threshold", 20, type=int)
        self.alerts.setText(f"Низкий заряд   ·   {self.threshold}%" if self.threshold
                            else "Уведомления отключены")

    def set_alert(self):
        value, ok = QInputDialog.getInt(self, "Уведомления",
                                        "Порог заряда в % (0 — отключить)", self.threshold, 0, 100)
        if ok:
            self.settings.setValue("threshold", value)
            self.show_threshold()
            self.notified.clear()
            self.check_levels(self.devices)
            self.panel.update(self.devices, self.threshold)

    def check_levels(self, devices):
        for d in devices:
            if d.battery is None or not self.threshold:
                continue
            key = (d.name, d.source, d.bluez)
            if d.charging or d.battery > self.threshold:
                self.notified.discard(key)
            elif key not in self.notified:
                self.tray.showMessage("Низкий заряд", f"{d.name} · {d.battery}%")
                self.notified.add(key)

    def select(self, index):
        if self.devices and index >= len(self.devices):
            return
        self.selected = index
        self.count.setText(f"  УСТРОЙСТВА    {len(self.devices)}")
        clear(self.rows)
        clear(self.detail)
        for i, device in enumerate(self.devices):
            self.rows.addWidget(device_row(device, i == index, lambda _, n=i: self.select(n)))
        self.rows.addStretch()
        if not self.devices:
            self.detail.addWidget(label("Поддерживаемые устройства не найдены", 17))
            return
        d = self.devices[index]
        title = label(d.name, 26, "#f2f6f9", 700)
        title.setWordWrap(True)
        self.detail.addWidget(title)
        line = layout(None, True)
        line.addWidget(label("●  " + STATES[d.state], 14, GREEN if d.state == "online" else DIM, 600))
        extra = "   ·   2,4 ГГц" if d.source in ("Mouse Dock Pro", "Keychron Link") else ""
        line.addWidget(label("  /   " + d.source + extra))
        line.addStretch()
        identity = panel.keys(self.devices)[index]
        pin = Switch("На панелях задач", "panelPin",
                     "Показывать значок устройства и заряд на всех панелях с виджетом UWC")
        pin.setChecked(identity in self.panel.pins)
        pin.toggled.connect(lambda checked: self.pin_device(identity, checked))
        line.addWidget(pin)
        self.detail.addLayout(line)
        self.detail.addWidget(Artwork(d.kind, d.manual.keys if d.manual else 0), 1)
        if d.battery is not None:
            self.battery_card(d)
        elif d.manual_allowed:
            self.manual_card(d)
        if d.dpi:
            x, y = d.dpi
            value = str(x) if x == y else f"{x} × {y}"
            if d.mouse and d.name == basilisk.NAME:
                self.action_card("Чувствительность", f"{value} DPI", "Настройки мыши",
                                 lambda: self.mouse_settings(d))
            else:
                self.action_card("Чувствительность", f"{value} DPI", "Изменить",
                                 lambda: self.change_dpi(d))
        elif d.mouse and d.name == basilisk.NAME:
            self.detail.addWidget(button("Настройки мыши", lambda: self.mouse_settings(d)))
        if d.sink is not None:
            self.action_card("Звук", "Выключен" if d.muted else f"{d.volume}%",
                             "Громкость", lambda: self.change_volume(d),
                             ("Включить" if d.muted else "Выключить",
                              lambda: self.submit(lambda: system.audio_action(d.sink, "mute", not d.muted))))
        if d.bluez:
            enable = d.state != "online"
            self.action_card("Bluetooth", STATES[d.state], "Подключить" if enable else "Отключить",
                             lambda: self.submit(lambda: system.connect(d.bluez, enable)))
        if d.battery is None and not d.manual_allowed:
            note = d.note or ("Статус устройства за приёмником неизвестен"
                              if d.state == "receiver" else "Уровень заряда недоступен")
            if "case" in d.parts:
                note = f"Последний заряд кейса · {d.parts['case']}%"
            if d.source == "Keychron Link" and d.state == "offline":
                note = "Для проверки заряда разбудите клавиатуру"
            message = label(note)
            message.setWordWrap(True)
            self.detail.addWidget(message)

    def card(self):
        frame = QFrame()
        frame.setObjectName("card")
        self.detail.addWidget(frame)
        return layout(frame, padding=18, spacing=12)

    def battery_card(self, d):
        box = self.card()
        line = layout(None, True)
        line.addWidget(label("Заряд", 16, "#ecf4f9", 600))
        if d.charging is not None:
            line.addWidget(label("  Заряжается" if d.charging else "  Не заряжается"))
        line.addStretch()
        line.addWidget(label(f"{d.battery}%", 20, GREEN, 700))
        box.addLayout(line)
        bar = QProgressBar()
        bar.setTextVisible(False)
        bar.setFixedHeight(8)
        bar.setValue(d.battery)
        box.addWidget(bar)
        if d.parts:
            info = label(d.note + ("   ·   *Последние данные" if "case" in d.parts else ""))
            info.setWordWrap(True)
            box.addWidget(info)

    def manual_card(self, device):
        box = self.card()
        line = layout(None, True)
        line.addWidget(label("Заряд по Fn+B", 16, "#ecf4f9", 600))
        line.addStretch()
        if device.manual:
            line.addWidget(label(device.manual.level, 20, GREEN, 700))
        box.addLayout(line)
        hint = label("Нажмите Fn+B без кабеля и выберите число подсвеченных клавиш после анимации.", 13)
        hint.setWordWrap(True)
        box.addWidget(hint)
        steps = layout(None, True, spacing=5)
        for count in range(1, 11):
            step = button(str(count), lambda _, n=count: self.record_keys(n))
            step.setAccessibleName(f"Подсвечено клавиш · {count}")
            step.setMinimumWidth(28)
            style = "padding: 7px 0;"
            if device.manual and count <= device.manual.keys:
                style += "background: #265148; color: #82f6c8; border-color: #3a7363;"
            step.setStyleSheet("QPushButton {" + style + "} QPushButton:hover {background: #38796b;}")
            steps.addWidget(step, 1)
        box.addLayout(steps)
        if device.manual:
            foot = layout(None, True)
            foot.addWidget(label("Вручную · " + device.manual.stamp, 12))
            foot.addStretch()
            clear_value = button("Сбросить", lambda: self.record_keys(None))
            clear_value.setStyleSheet("padding: 3px 8px; font-size: 12px;")
            foot.addWidget(clear_value)
            box.addLayout(foot)
        elif device.source == "Keychron Link":
            box.addWidget(label("Автоматическое чтение доступно по Bluetooth.", 12))

    def record_keys(self, count):
        try:
            keychron.save(count)
        except OSError:
            QMessageBox.warning(self, "UWC", "Не удалось сохранить показание Fn+B")
            return
        self.devices[self.selected].manual = keychron.load()
        self.select(self.selected)
        self.update_tooltip(self.devices)
        self.panel.update(self.devices, self.threshold)

    def action_card(self, title, value, text, callback, other=None):
        box = self.card()
        line = layout(None, True, spacing=12)
        info = layout(None, spacing=3)
        info.addWidget(label(title, 13))
        info.addWidget(label(value, 16, "#ecf4f9", 650))
        line.addLayout(info, 1)
        if other:
            line.addWidget(button(*other))
        line.addWidget(button(text, callback))
        box.addLayout(line)

    def mouse_settings(self, device):
        from .mouse_ui import MouseDialog
        editor = MouseDialog(self, device.mouse)
        editor.exec()
        editor.deleteLater()
        self.refresh()

    def change_dpi(self, d):
        value, ok = QInputDialog.getInt(self, "Чувствительность", "DPI по обеим осям",
                                        d.dpi[0], 100, 16000, 50)
        if ok:
            self.submit(lambda: razer.set_dpi(d.mouse, value))

    def change_volume(self, d):
        value, ok = QInputDialog.getInt(self, d.name, "Громкость выхода, %", d.volume, 0, 100)
        if ok:
            self.submit(lambda: system.audio_action(d.sink, "volume", value))


def run(tray_only):
    app = QApplication(sys.argv[:1])
    app.setApplicationName("UWC")
    app.setApplicationVersion(__version__)
    app.setDesktopFileName("uwc")
    app.setWindowIcon(QIcon(LOGO))
    app.setStyle("Fusion")
    app.setStyleSheet(STYLE)
    app.setQuitOnLastWindowClosed(False)
    name = str(Path(QStandardPaths.writableLocation(QStandardPaths.RuntimeLocation)) / "uwc.sock")
    client = QLocalSocket()
    client.connectToServer(name)
    if client.waitForConnected(500):
        if not tray_only:
            client.write(b"show")
            client.flush()
            client.disconnectFromServer()
            if client.bytesToWrite():
                client.waitForBytesWritten(500)
        return 0
    server = QLocalServer()
    QLocalServer.removeServer(name)
    if not server.listen(name):
        raise SystemExit(server.errorString())
    window = Window()
    if not window.panel.serve():
        print("UWC: panel D-Bus service unavailable", file=sys.stderr)

    def activate():
        connection = server.nextPendingConnection()

        def receive():
            if connection.readAll() == b"show":
                window.reveal()

        connection.readyRead.connect(receive)
        connection.disconnected.connect(connection.deleteLater)
        if connection.bytesAvailable():
            receive()

    server.newConnection.connect(activate)
    app.aboutToQuit.connect(window.shutdown)
    app.aboutToQuit.connect(server.close)
    if not tray_only:
        window.show()
    elif not QSystemTrayIcon.isSystemTrayAvailable():
        # Plasma may still be starting. Qt registers the tray icon when it appears.
        def check_tray():
            if not QSystemTrayIcon.isSystemTrayAvailable():
                window.show()

        QTimer.singleShot(15000, check_tray)
    return app.exec()
