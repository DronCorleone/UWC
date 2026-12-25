"""Non-blocking settings editor for the mouse paired to a Mouse Dock Pro."""

import json
import struct
from copy import deepcopy

from PySide6.QtCore import QThread, Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QColorDialog, QComboBox, QDialog, QGridLayout, QInputDialog,
    QLabel, QMessageBox, QPushButton, QScrollArea, QSpinBox, QTabWidget, QWidget,
)

from . import basilisk as b
from .gui import button, label, layout, DIM, GREEN

STYLE = """
QScrollArea QPushButton { background: #283441; border: 1px solid #3c4c5b; border-radius: 8px; }
QScrollArea QPushButton:hover { background:#374b59; }
QScrollBar:vertical { width: 9px; background: #191f28; }
QScrollBar::handle:vertical { background:#425160; min-height:32px; border-radius:4px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height:0px; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
QTabWidget::pane { border: 0; background:#191f28; border-radius:12px; }
QTabBar::tab { background: #12171e; color:#aab8c5; padding: 11px 15px; }
QTabBar::tab:selected { color:#69efbd; border-bottom:2px solid #69efbd; }
QTabBar::tab:hover { color: white; }
QComboBox, QSpinBox { background:#262f3a; color:#eef4f7; border:1px solid #3a4652;
    border-radius:7px; padding:6px 10px; min-height:20px; }
QComboBox QAbstractItemView { background:#202833; selection-background-color:#376256; }
QCheckBox { spacing: 8px; }
QCheckBox::indicator { width:16px; height:16px; }
QCheckBox::indicator:unchecked { border:1px solid #677b8d; border-radius:5px; background:#242d38; }
QCheckBox::indicator:checked { border:1px solid #66dbb0; border-radius:5px; background:#52c69d; }
QPushButton#primary:enabled { color:#122e28; background:#69efbd; border-color:#69efbd; }
QPushButton#primary:hover:enabled { background:#99f5d3; }
QWidget:disabled { color:#82919e; }
"""


class Task(QThread):
    def __init__(self, path, operation):
        super().__init__()
        self.path, self.operation = path, operation
        self.result = self.error = self.message = None

    def run(self):
        try:
            if self.operation:
                self.message = self.operation()
            self.result = b.inspect(self.path)
        except b.SettingsError as error:
            self.error = str(error)
        except OSError:
            self.error = "Нет ответа от мыши. Разбудите её и нажмите «Обновить»."
        except Exception as error:
            self.error = f"Ошибка параметров ({type(error).__name__}). Обновите данные."


def spin(low, high, value, step=1, suffix=""):
    widget = QSpinBox()
    widget.setButtonSymbols(QSpinBox.PlusMinus)
    widget.setRange(low, high)
    widget.setSingleStep(step)
    widget.setValue(value)
    widget.setSuffix(suffix)
    widget.setMinimumWidth(100)
    widget.setKeyboardTracking(False)
    widget.setFocusPolicy(Qt.StrongFocus)
    return widget


def combo(options, value):
    widget = QComboBox()
    for title, data in options.items():
        widget.addItem(title, data)
    widget.setCurrentIndex(widget.findData(value))
    widget.setFocusPolicy(Qt.StrongFocus)
    return widget


def row(box, *items):
    line = layout(None, True, spacing=12)
    for widget in items:
        if widget is None:
            line.addStretch()
        else:
            line.addWidget(widget)
    box.addLayout(line)


def heading(box, title, caption=""):
    box.addWidget(label(title, 17, "#f1f5f8", 650))
    if caption:
        text = label(caption, 13)
        text.setWordWrap(True)
        box.addWidget(text)


def yes(parent, text):
    return QMessageBox.question(parent, b.NAME, text, QMessageBox.Yes | QMessageBox.No,
                                QMessageBox.No) == QMessageBox.Yes


KEYS = {**{chr(65+i): 4+i for i in range(26)}, **{str((i+1) % 10): 30+i for i in range(10)},
        **{v: 40+i for i, v in enumerate(("Enter", "Esc", "Backspace", "Tab", "Пробел", "-",
                                          "=", "[", "]", "Backslash", "#", ";", "'", "`", ",", ".", "/",
                                          "Caps Lock"))},
        **{f"F{i+1}": 58+i for i in range(12)},
        **{f"F{i+13}": 104+i for i in range(12)},
        **{v: 70+i for i, v in enumerate(("Print Screen", "Scroll Lock", "Pause", "Insert",
                                         "Home", "Page Up", "Delete", "End", "Page Down",
                                         "Вправо", "Влево", "Вниз", "Вверх"))},
        **{f"Num {s}": 83+i for i, s in enumerate(("Lock", "/", "*", "-", "+", "Enter", *"1234567890."))},
        "ISO Backslash": 100, "Меню": 101, "Power": 102, "Num =": 103}
MODIFIERS = ("Ctrl", "Shift", "Alt", "Super", "R Ctrl", "R Shift", "AltGr", "R Super")


def macro_choices(ids, names):
    return {f"{i} · {names[i]}" if names and i in names else f"Макрос {i}": i for i in ids}


def describe(value):
    for text, action in b.ACTIONS.items():
        if action == value:
            return text
    data = bytes.fromhex(value)
    if data[0] in (2, 13):
        mods = [m for i, m in enumerate(MODIFIERS) if (1 << i) & data[2]]
        key = next((name for name, usage in KEYS.items() if usage == data[3]), "?")
        shortcut = " + ".join(mods + ([key] if data[3] else []))
        if data[0] == 13:
            return f"{shortcut} · каждые {int.from_bytes(data[4:6], 'big')} мс"
        return shortcut
    if data[:3] in (b"\x06\x05\x05", b"\x06\x01\x05"):
        return "Удержание · %d × %d DPI" % struct.unpack(">HH", data[3:])
    if data[:2] == b"\x0e\x03":
        return f"Повтор · {b.BUTTONS.get(data[2], '?')} · {int.from_bytes(data[3:5], 'big')} мс"
    if data[0] in b.MACRO_MODES:
        play = f"× {data[4]}" if data[0] == 3 else b.MACRO_MODES[data[0]]
        return f"Макрос {int.from_bytes(data[2:4], 'big')} · {play}"
    return "Особое назначение"


class BindingDialog(QDialog):
    def __init__(self, parent, title, value, macros, names=None):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setMinimumWidth(440)
        box = layout(self, padding=22, spacing=14)
        heading(box, title, "Сейчас · " + describe(value))
        data = bytes.fromhex(value)
        options = b.ACTIONS | {"Клавиша или сочетание": "key", "DPI при удержании": "clutch",
                               "Повтор щелчка": "repeat"}
        if macros:
            options["Макрос из памяти мыши"] = "macro"
        kind = {2: "key", 13: "key", 6: "clutch", 14: "repeat", **dict.fromkeys(b.MACRO_MODES, "macro")}.get(data[0])
        if value in b.ACTIONS.values():
            kind = value
        self.clutch_length = data[1] if kind == "clutch" else 5
        self.action = combo(options, kind)
        box.addWidget(self.action)
        self.parts = {}
        for part in ("key", "clutch", "repeat", "macro"):
            widget = QWidget()
            self.parts[part] = widget
            form = layout(widget)
            box.addWidget(widget)
            if part == "key":
                self.key = combo(KEYS | {"Только модификаторы": 0}, data[3] if kind == part else 4)
                row(form, label("Клавиша"), None, self.key)
                self.mods = []
                grid = QGridLayout()
                form.addLayout(grid)
                for i, mod in enumerate(MODIFIERS):
                    item = QCheckBox(mod)
                    item.setChecked(kind == part and bool(data[2] & (1 << i)))
                    self.mods.append(item)
                    grid.addWidget(item, i // 4, i % 4)
                self.turbo = QCheckBox("Повторять при удержании")
                self.turbo.setChecked(data[0] == 13)
                interval = int.from_bytes(data[4:6], "big") if data[0] == 13 else 100
                self.interval = spin(20, 1000, interval, 10, " мс")
                self.interval.setEnabled(self.turbo.isChecked())
                self.turbo.toggled.connect(self.interval.setEnabled)
                row(form, self.turbo, None, self.interval)
            elif part == "clutch":
                x, y = struct.unpack(">HH", data[3:]) if kind == part else (400, 400)
                self.x, self.y = spin(100, 30000, x, 50), spin(100, 30000, y, 50)
                row(form, label("X"), self.x, label("Y"), self.y)
            elif part == "repeat":
                self.click = combo({b.BUTTONS[i]: i for i in range(1, 6)}, data[2] if kind == part else 1)
                self.delay = spin(20, 1000, int.from_bytes(data[3:5], "big") if kind == part else 100, 10, " мс")
                row(form, self.click, self.delay)
            elif macros:
                self.macro = combo(macro_choices(macros, names),
                                   int.from_bytes(data[2:4], "big") if kind == part else macros[0])
                self.times = spin(1, 255, data[4] if kind == part else 1)
                self.play = combo({v: k for k, v in b.MACRO_MODES.items()}, data[0] if kind == part else 3)
                self.times.setVisible(self.play.currentData() == 3)
                self.play.currentIndexChanged.connect(lambda: self.times.setVisible(self.play.currentData() == 3))
                form.addWidget(self.macro)
                row(form, self.play, self.times)
        self.action.currentIndexChanged.connect(self.update_form)
        self.update_form()
        row(box, None, button("Отмена", self.reject), button("Выбрать", self.accept))

    def update_form(self):
        for name, part in self.parts.items():
            part.setVisible(self.action.currentData() == name)

    def accept(self):
        if self.action.currentData() == "key" and not self.key.currentData():
            if self.turbo.isChecked() or not any(m.isChecked() for m in self.mods):
                QMessageBox.warning(self, b.NAME, "Выберите клавишу или укажите модификаторы без повтора.")
                return
        super().accept()

    def value(self):
        kind = self.action.currentData()
        if kind == "key":
            mods = sum(1 << i for i, m in enumerate(self.mods) if m.isChecked())
            if self.turbo.isChecked():
                return b.block(13, 4, mods, self.key.currentData(), *self.interval.value().to_bytes(2, "big"))
            return b.block(2, 2, mods, self.key.currentData())
        if kind == "clutch":
            return b.block(6, self.clutch_length, 5, *struct.pack(">HH", self.x.value(), self.y.value()))
        if kind == "repeat":
            return b.block(14, 3, self.click.currentData(), *self.delay.value().to_bytes(2, "big"))
        if kind == "macro":
            mode = self.play.currentData()
            number = self.macro.currentData().to_bytes(2, "big")
            if mode != 3:
                return b.block(mode, 2, *number)
            return b.block(3, 3, *number, self.times.value())
        return kind


class MouseDialog(QDialog):
    def __init__(self, parent, path):
        super().__init__(parent)
        self.path = path
        self.settings = parent.settings
        self.snapshot = None
        self.draft = {}
        self.task = None
        self.macro_steps = None
        self.macro_name = None
        self.setWindowTitle("UWC · " + b.NAME)
        self.setStyleSheet(STYLE)
        self.resize(850, min(806, self.screen().availableGeometry().height() - 70))
        self.setMinimumSize(780, 560)
        box = layout(self, padding=24, spacing=16)
        self.subtitle = label("Mouse Dock Pro   /   2,4 ГГц", 13)
        row(box, label(b.NAME, 23, "#f1f5f9", 700), None, self.subtitle)
        self.tabs = QTabWidget()
        box.addWidget(self.tabs, 1)
        self.status = label("Чтение настроек…", 13)
        self.status.setWordWrap(True)
        box.addWidget(self.status)
        self.reload = button("Обновить", self.refresh)
        self.revert = button("Отменить правки", self.reset)
        self.commit = button("Применить", self.apply_changes)
        self.commit.setObjectName("primary")
        self.done_button = button("Закрыть", self.reject)
        row(box, self.reload, self.revert, None, self.done_button, self.commit)
        for btn in (self.reload, self.revert, self.done_button, self.commit):
            btn.setAutoDefault(False)
        QApplication.instance().aboutToQuit.connect(self.wait_for_task)
        self.start()

    def wait_for_task(self):
        if self.task:
            self.task.wait()

    def changes(self):
        if not self.snapshot:
            return {}
        return {key: v for key, v in self.draft.items() if self.snapshot.values[key] != v}

    def reject(self):
        if self.task:
            return
        pending = self.changes() or (self.macro_steps and self.macro_steps.count())
        if not pending or yes(self, "Закрыть без применения изменений?"):
            super().reject()

    def refresh(self):
        if not self.changes() or yes(self, "Загрузить данные мыши и отменить правки?"):
            self.start()

    def start(self, operation=None):
        self.task = Task(self.path, operation)
        self.status.setText("Запись и проверка…" if operation else "Чтение через Mouse Dock Pro…")
        for w in (self.tabs, self.commit, self.revert, self.done_button, self.reload):
            w.setEnabled(False)
        self.task.finished.connect(self.loaded)
        self.task.start()

    def loaded(self):
        task = self.task
        self.task = None
        task.deleteLater()
        self.done_button.setEnabled(True)
        self.reload.setEnabled(True)
        if task.error:
            self.status.setText(task.error + "   Нажмите «Обновить».")
            return
        if getattr(task, "clear_macro", False):
            self.macro_steps.clear()
            self.macro_name.clear()
        self.snapshot = task.result
        self.subtitle.setText(f"Прошивка {self.snapshot.firmware}   /   Профиль {self.snapshot.profile}")
        self.tabs.setEnabled(True)
        self.reset()
        if task.operation:
            self.status.setText(task.message or "Данные перечитаны. Мышь подтвердила запись.")

    def reset(self):
        self.draft = deepcopy(self.snapshot.values)
        self.render()

    def render(self):
        current = self.tabs.currentIndex()
        while self.tabs.count():
            page = self.tabs.widget(0)
            self.tabs.removeTab(0)
            page.deleteLater()
        for title, builder in [("Чувствительность", self.sensitivity), ("Колесо и питание", self.wheel),
                               ("Кнопки", self.bindings), ("Подсветка", self.lighting),
                               ("Профили", self.profiles), ("Макросы", self.macros)]:
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            content = QWidget()
            body = layout(content, padding=16, spacing=7 if title == "Чувствительность" else 10)
            builder(body)
            body.addStretch()
            scroll.setWidget(content)
            self.tabs.addTab(scroll, title)
        self.tabs.setCurrentIndex(max(0, current))
        self.changed()

    def edit(self, name, value):
        self.draft[name] = value
        self.changed()

    def changed(self):
        count = len(self.changes())
        self.commit.setEnabled(bool(count))
        self.revert.setEnabled(bool(count))
        self.status.setText(f"Изменено параметров · {count}. Запись только после подтверждения."
                            if count else "Показаны данные устройства. Изменений нет.")

    def apply_changes(self):
        changes = deepcopy(self.changes())
        groups = {"free": "Режим колеса", "accel": "Ускорение", "smart": "Smart-Reel",
                  "idle": "Сон", "tracking": "Калибровка сенсора", "threshold": "Энергосбережение",
                  "rate": "Частота опроса", "dpi": "Текущий DPI", "stages": "Ступени DPI"}
        fields = []
        for key in changes:
            if "/" in key:
                kind, index = key.split("/")
                fields.append((b.BUTTONS if kind in ("button", "shift") else b.ZONES)[int(index)])
            else:
                fields.append(groups[key])
        preview = ", ".join(dict.fromkeys(fields))
        if not yes(self, f"Применить изменения через док?\n\n{preview}\n\n"
                   "Кроме текущего DPI, настройки могут сохраниться в памяти устройств."):
            return
        snapshot = self.snapshot
        self.settings.setValue("basilisk/backup", json.dumps(snapshot.values))
        self.start(lambda: b.apply(self.path, snapshot, changes))

    def sensitivity(self, box):
        if "dpi" in self.draft:
            heading(box, "Текущая чувствительность", "Изменение действует до переключения ступени или профиля.")
            x, y = self.draft["dpi"]
            self.x, self.y = spin(100, 30000, x, 50), spin(100, 30000, y, 50)
            self.locked = QCheckBox("Связать оси")
            self.locked.setChecked(x == y)
            self.y.setEnabled(x != y)
            row(box, label("X"), self.x, label("Y"), self.y, None, self.locked)
            self.x.valueChanged.connect(self.live_dpi)
            self.y.valueChanged.connect(self.live_dpi)
            self.locked.toggled.connect(self.live_dpi)
        if "rate" in self.draft:
            rate = combo({f"{n} Гц": n for n in b.RATES}, self.draft["rate"])
            rate.currentIndexChanged.connect(lambda: self.edit("rate", rate.currentData()))
            row(box, label("Частота опроса"), None, rate)
            box.addWidget(label("Высокая частота увеличивает расход заряда и нагрузку на процессор.", 12))
        if "stages" not in self.draft:
            return
        heading(box, "Ступени DPI", "Выберите активную ступень и задайте чувствительность по каждой оси.")
        active, pairs = self.draft["stages"]
        self.count = spin(1, 5, len(pairs))
        self.active = spin(1, len(pairs), active)
        row(box, label("Количество"), self.count, None, label("Активная"), self.active)
        self.rows = []
        self.buttons = []
        for i in range(5):
            x, y = pairs[min(i, len(pairs)-1)]
            sx, sy = spin(100, 30000, x, 50), spin(100, 30000, y, 50)
            self.rows.append((sx, sy))
            for w in (sx, sy):
                w.setEnabled(i < len(pairs))
                w.valueChanged.connect(self.stages_changed)
            choose = button("Выбрать", lambda _, n=i+1: self.pick_stage(n))
            self.buttons.append(choose)
            choose.setEnabled(i < len(pairs))
            choose.setText("Активна" if i+1 == active else "Выбрать")
            choose.setMinimumWidth(110)
            row(box, label(f"  {i+1}  ", 15, GREEN, 600), label("X"), sx, label("Y"), sy, None, choose)
        self.count.valueChanged.connect(self.stages_changed)
        self.active.valueChanged.connect(self.stages_changed)

    def live_dpi(self):
        self.y.setEnabled(not self.locked.isChecked())
        if self.locked.isChecked():
            self.y.setValue(self.x.value())
        self.edit("dpi", [self.x.value(), self.y.value()])

    def pick_stage(self, index):
        if index <= self.count.value():
            self.active.setValue(index)
            self.stages_changed(select=True)

    def stages_changed(self, value=None, *, select=False):
        n = self.count.value()
        self.active.setMaximum(n)
        for i, pair in enumerate(self.rows):
            self.buttons[i].setEnabled(i < n)
            self.buttons[i].setText("Активна" if i+1 == self.active.value() else "Выбрать")
            for widget in pair:
                widget.setEnabled(i < n)
        rows = [[x.value(), y.value()] for x, y in self.rows[:n]]
        active = self.active.value()
        previous, old_rows = self.draft["stages"]
        sync = select or active != previous or rows[active-1] != old_rows[previous-1]
        self.edit("stages", [active, rows])
        if sync and "dpi" in self.draft:
            x, y = rows[active-1]
            self.locked.setChecked(x == y)
            self.x.setValue(x)
            self.y.setValue(y)
            self.live_dpi()

    def wheel(self, box):
        heading(box, "Колесо HyperScroll")
        for key, title, choices in [
                ("free", "Вращение", {"С отсечками": 0, "Свободное": 1}),
                ("smart", "Smart-Reel · автоматический переход", {"Выкл": 0, "Вкл": 1}),
                ("accel", "Ускорение прокрутки", {"Выкл": 0, "Вкл": 1})]:
            if key in self.draft:
                setting = combo(choices, self.draft[key])
                setting.setMinimumWidth(165)
                setting.currentIndexChanged.connect(lambda _, k=key, w=setting: self.edit(k, w.currentData()))
                row(box, label(title), None, setting)
        if "tracking" in self.draft:
            heading(box, "Отрыв и посадка", "Экспериментально. Для раздельных уровней посадка должна быть ниже отрыва.")
            values = self.draft["tracking"]
            tracking = combo({"Smart Tracking": 1, "Раздельно": 2}, len(values))
            height = spin(1, 3, values[0] if len(values) == 1 else 2, suffix=" мм")
            lift = spin(2, 26, values[0] if len(values) == 2 else 13)
            land = spin(1, 25, values[1] if len(values) == 2 else 12)
            pair = QWidget()
            row(layout(pair), label("Отрыв"), lift, label("Посадка"), land)
            row(box, tracking, None, height, pair)

            def update():
                separate = tracking.currentData() == 2
                height.setVisible(not separate)
                pair.setVisible(separate)
                land.setMaximum(lift.value() - 1)
                self.edit("tracking", [lift.value(), land.value()] if separate else [height.value()])

            update()
            tracking.currentIndexChanged.connect(update)
            for w in (height, lift, land):
                w.valueChanged.connect(update)
        heading(box, "Питание", "Порог самой мыши задаётся отдельно от уведомлений UWC.")
        if "idle" in self.draft:
            sleep = spin(60, 900, self.draft["idle"], 60, " с")
            sleep.valueChanged.connect(lambda v: self.edit("idle", v))
            row(box, label("Сон при бездействии"), None, sleep)
        if "threshold" in self.draft:
            raw = self.snapshot.values["threshold"]
            percent = spin(5, 100, round(self.draft["threshold"] * 100 / 255), 5, " %")
            percent.valueChanged.connect(lambda v: self.edit("threshold",
                                          raw if v == round(raw * 100 / 255) else round(v * 255 / 100)))
            row(box, label("Включать энергосбережение при"), None, percent)

    def bindings(self, box):
        heading(box, "Назначения", "Нажмите действие справа. Сохраните левый щелчок на основной, боковой или DPI-кнопке.")
        if not any(k.startswith("shift/") for k in self.draft):
            box.addWidget(label("HyperShift недоступен. Мышь не подтвердила отдельный слой.", 12))
        for layer in ("button", "shift"):
            if layer == "shift" and any(k.startswith("shift/") for k in self.draft):
                heading(box, "HyperShift")
            for slot, title in b.BUTTONS.items():
                key = f"{layer}/{slot}"
                if key not in self.draft:
                    continue
                edit = QPushButton(describe(self.draft[key]))
                edit.setCursor(Qt.PointingHandCursor)
                edit.clicked.connect(self.bind_callback(key, title, edit))
                edit.setMinimumWidth(284)
                if not b.valid_button(self.draft[key], self.snapshot.macros):
                    edit.setEnabled(False)
                    edit.setToolTip("Сохранено неизвестное назначение")
                row(box, label(title, 14, "#d5dfe6"), None, edit)

    def bind_callback(self, key, title, widget):
        def choose():
            dialog = BindingDialog(self, title, self.draft[key], self.snapshot.macros, self.snapshot.macro_names)
            if dialog.exec() == QDialog.Accepted and dialog.action.currentIndex() >= 0:
                value = dialog.value()
                self.edit(key, value)
                widget.setText(describe(value))
            dialog.deleteLater()
        return choose

    def lighting(self, box):
        for zone, title in b.ZONES.items():
            bright = f"brightness/{zone}"
            effect = f"effect/{zone}"
            if bright not in self.draft and effect not in self.draft:
                continue
            heading(box, title)
            if bright in self.draft:
                value = spin(0, 255, self.draft[bright])
                value.valueChanged.connect(lambda v, k=bright: self.edit(k, v))
                row(box, label("Яркость · 0–255"), None, value)
            if effect in self.draft:
                self.effect_controls(box, effect)

        box.addSpacing(10)
        self.custom_lighting(box)

    def custom_lighting(self, box):
        heading(box, "Цвет каждой точки · экспериментально",
                "Нажмите на точку, чтобы выбрать цвет. Указана локальная палитра UWC. "
                "Кадр временно заменяет эффекты до перезапуска мыши. Чтение цветов недоступно.")
        if not any(self.draft.get(f"brightness/{zone}") for zone in (1, 4, 10)):
            heading(box, "Яркость зон на нуле или неизвестна", "Сначала настройте яркость выше и нажмите «Применить».")
        default = "69efbd" * 14
        stored = self.settings.value("basilisk/palette", default)
        if len(stored) != 84 or not all(c in "0123456789abcdef" for c in stored):
            stored = default
        colors = [stored[i:i+6] for i in range(0, 84, 6)]
        grid = QGridLayout()
        box.addLayout(grid)
        cells = []

        def paint(index, color):
            colors[index] = color
            ink = "#101820" if QColor("#" + color).lightness() > 130 else "white"
            cells[index].setStyleSheet(f"background: #{color}; color: {ink};")
            cells[index].setToolTip("#" + color.upper())

        def pick(index):
            chosen = QColorDialog.getColor(QColor("#" + colors[index]), self, "Цвет подсветки")
            if chosen.isValid():
                for i in (range(14) if index == -1 else [index]):
                    paint(i, chosen.name()[1:])
                self.settings.setValue("basilisk/palette", "".join(colors))

        positions = [("Логотип", 3, 1), ("Колесо", 0, 1)]
        positions.extend((f"Слева {i+1}", i, 0) for i in range(5))
        positions.extend((f"Справа {5-i}", 4-i, 2) for i in range(5))
        positions.extend([("Сзади 1", 5, 0), ("Сзади 2", 5, 2)])
        for index, (title, line, column) in enumerate(positions):
            cell = button(title, lambda _, i=index: pick(i))
            cells.append(cell)
            grid.addWidget(cell, line, column)
            paint(index, colors[index])

        def send():
            rgb = [bytes.fromhex(color) for color in colors]
            profile = self.snapshot.profile
            self.memory_action("Передать временные цвета на мышь? Сверить их можно только визуально.",
                               lambda: b.send_frame(self.path, profile, rgb))

        row(box, button("Один цвет для всех", lambda: pick(-1)), None, button("Передать кадр", send))

    def effect_controls(self, box, key):
        data = bytes.fromhex(self.draft[key])
        if not b.effect_valid(data):
            box.addWidget(label("Текущий эффект не распознан. Изменение отключено."))
            return
        names = {"Выкл": "00000000", "Постоянный": "01000001", "Спектр": "03000000",
                 "Дыхание · случайное": "02000000", "Дыхание · один цвет": "02010001",
                 "Дыхание · два цвета": "02020002", "Волна →": "04012800", "Волна ←": "04022800",
                 "Реакция": "05000101"}
        kind = combo(names, data[:4].hex() if data[0] != 5 else "05000101")
        speed = spin(1, 4, data[2] if data[0] == 5 else 2)
        speed.setPrefix("Скорость ")
        colors = [data[i:i+3].hex() or default for i, default in ((4, "69efbd"), (7, "9399ff"))]
        swatches = [QPushButton(), QPushButton()]

        def update():
            head = bytearray.fromhex(kind.currentData())
            speed.setVisible(head[0] == 5)
            if head[0] == 5:
                head[2] = speed.value()
            for i, swatch in enumerate(swatches):
                swatch.setVisible(i < head[3])
                swatch.setText("#" + colors[i].upper())
                ink = "#101820" if QColor("#" + colors[i]).lightness() > 130 else "white"
                swatch.setStyleSheet(f"background: #{colors[i]}; color: {ink};")
            self.edit(key, head.hex() + "".join(colors[:head[3]]))

        def pick(i):
            color = QColorDialog.getColor(QColor("#" + colors[i]), self, "Выбор цвета")
            if color.isValid():
                colors[i] = color.name()[1:]
                update()

        for i, swatch in enumerate(swatches):
            swatch.clicked.connect(lambda _, n=i: pick(n))
        row(box, kind, None, speed, *swatches)
        kind.currentIndexChanged.connect(update)
        speed.valueChanged.connect(update)
        update()

    def profiles(self, box):
        heading(box, "Память мыши", "Можно переключаться между активированными профилями.")
        selector = combo({f"Профиль {n}": n for n in self.snapshot.assigned}, self.snapshot.profile)
        switch = button("Переключить", lambda: self.switch(selector.currentData()))
        switch.setEnabled(len(self.snapshot.assigned) > 1)
        row(box, selector, None, label(f"Занято {len(self.snapshot.assigned)} из 5"), switch)
        box.addSpacing(8)
        heading(box, "Наборы UWC", "Сохраняются на этом компьютере. Загрузка переносит параметры в редактор, включая подсветку дока.")
        self.saved = QComboBox()
        self.saved.setMinimumWidth(225)
        self.fill_presets()
        row(box, self.saved, None, button("Загрузить", self.load_preset), button("Удалить", self.delete_preset))
        row(box, button("Сохранить набор…", self.save_preset), None,
            button("До последней записи", lambda: self.load_preset(backup=True)))
        box.addSpacing(8)
        heading(box, "Подключение")
        row(box, label("Мышь"), None, label("Basilisk V3 Pro   ·   1532:00AB"))
        row(box, label("Приёмник"), None, label("Mouse Dock Pro   ·   1532:00A4"))
        row(box, label("Сохранённых макросов"), None,
            label("Нет данных" if self.snapshot.macros is None else str(len(self.snapshot.macros))))

    def switch(self, target):
        old = self.snapshot.profile
        if target != old and yes(self, f"Переключить мышь на профиль {target}? Несохранённые правки будут отменены."):
            self.start(lambda: b.select_profile(self.path, old, target))

    def fill_presets(self):
        self.saved.clear()
        self.presets = json.loads(self.settings.value("basilisk/presets", "{}"))
        self.saved.addItems(sorted(self.presets))

    def save_preset(self):
        name, ok = QInputDialog.getText(self, "Набор UWC", "Имя набора")
        name = name.strip()[:60]
        if not ok or not name or (name in self.presets and not yes(self, "Заменить существующий набор?")):
            return
        self.presets[name] = self.draft
        self.settings.setValue("basilisk/presets", json.dumps(self.presets))
        self.fill_presets()
        self.saved.setCurrentText(name)

    def delete_preset(self):
        name = self.saved.currentText()
        if name and yes(self, f"Удалить локальный набор «{name}»?"):
            del self.presets[name]
            self.settings.setValue("basilisk/presets", json.dumps(self.presets))
            self.fill_presets()

    def load_preset(self, checked=False, backup=False):
        if self.changes() and not yes(self, "Заменить правки в редакторе?"):
            return
        preset = (json.loads(self.settings.value("basilisk/backup", "{}")) if backup else
                  self.presets.get(self.saved.currentText()))
        if not preset:
            self.status.setText("Сохранённых данных нет.")
            return
        try:
            for name, value in preset.items():
                if self.snapshot.values.get(name) != value:
                    b.commands(self.snapshot, name, value)
        except (b.SettingsError, ValueError, TypeError, AttributeError, OverflowError):
            self.status.setText("Набор несовместим с текущими настройками.")
            return
        self.draft = deepcopy(self.snapshot.values | preset)
        self.render()
        self.tabs.setCurrentIndex(0)

    def macros(self, box):
        from PySide6.QtWidgets import QListWidget, QLineEdit
        from . import mouse_macros

        if self.snapshot.macros is None:
            self.macro_steps = self.macro_name = None
            heading(box, "Нет ответа от памяти макросов")
            return
        heading(box, "Память мыши", "Экспериментально. Новый макрос записывается в свободный слот. Назначьте его кнопке после записи.")
        existing = combo(macro_choices(self.snapshot.macros, self.snapshot.macro_names),
                         self.snapshot.macros[0] if self.snapshot.macros else None)
        existing.setMinimumWidth(180)
        existing.setMaximumWidth(420)

        def delete():
            number = existing.currentData()
            self.memory_action(f"Удалить макрос {number} из памяти мыши без возможности отмены?",
                               lambda: mouse_macros.remove(self.path, self.snapshot, number))

        remove = button("Удалить из памяти", delete)
        can_check = all(f"shift/{slot}" in self.snapshot.values for slot in b.BUTTONS)
        remove.setEnabled(bool(self.snapshot.macros) and can_check)
        if not can_check:
            remove.setToolTip("Мышь не позволяет проверить назначения второго слоя.")
        existing.setEnabled(bool(self.snapshot.macros))
        if not self.snapshot.macros:
            existing.setPlaceholderText("Нет макросов")
        row(box, existing, None, remove)
        heading(box, "Новая последовательность")
        name = QLineEdit()
        name.setPlaceholderText("Название макроса")
        name.setMaxLength(40)
        name.setMinimumHeight(32)
        box.addWidget(name)
        kind = combo({"Клавиша": "key", "Щелчок": "click", "Колесо": "wheel", "Пауза": "pause"}, "key")
        key = combo(KEYS, 4)
        click = combo({b.BUTTONS[i]: i for i in range(1, 6)}, 1)
        wheel = combo({"Вверх": 1, "Вниз": -1}, 1)
        pause = spin(1, 60000, 100, 10, " мс")
        steps = QListWidget()
        steps.setStyleSheet("background: #131a22; border-radius: 7px; padding: 6px;")
        steps.setMinimumHeight(110)
        if self.macro_steps is not None:
            name.setText(self.macro_name.text())
            while self.macro_steps.count():
                steps.addItem(self.macro_steps.takeItem(0))
        self.macro_steps, self.macro_name = steps, name
        items = {"key": key, "click": click, "wheel": wheel, "pause": pause}

        def refresh():
            for code, widget in items.items():
                widget.setVisible(kind.currentData() == code)

        def add():
            if steps.count() >= 64:
                return
            action = kind.currentData()
            widget = items[action]
            label_text = widget.text() if widget is pause else widget.currentText()
            value = widget.value() if widget is pause else widget.currentData()
            steps.addItem(kind.currentText() + "   ·   " + label_text)
            steps.item(steps.count()-1).setData(Qt.UserRole, [action, value])
            steps.setCurrentRow(steps.count()-1)

        def move(delta):
            index = steps.currentRow()
            if index >= 0 and 0 <= index + delta < steps.count():
                steps.insertItem(index + delta, steps.takeItem(index))
                steps.setCurrentRow(index + delta)

        def save():
            sequence = [steps.item(i).data(Qt.UserRole) for i in range(steps.count())]
            title = name.text().strip()
            if not title or not sequence:
                self.status.setText("Укажите название и добавьте шаги.")
                return
            if self.memory_action(f"Записать новый макрос «{title}» в память мыши?",
                                  lambda: mouse_macros.create(self.path, self.snapshot, title, sequence)):
                self.task.clear_macro = True

        kind.currentIndexChanged.connect(refresh)
        refresh()
        row(box, kind, *items.values(), None, button("Добавить шаг", add))
        box.addWidget(steps)
        row(box, button("↑", lambda: move(-1)), button("↓", lambda: move(1)),
            button("Убрать шаг", lambda: steps.takeItem(steps.currentRow())),
            None, button("Записать макрос", save))

    def memory_action(self, question, operation):
        if self.changes():
            self.status.setText("Сначала примените или отмените правки в других разделах.")
        elif yes(self, question):
            self.start(operation)
            return self.task is not None
