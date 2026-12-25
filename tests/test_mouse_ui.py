import os
import tempfile
import unittest
from unittest.mock import patch

os.environ["QT_QPA_PLATFORM"] = "offscreen"
try:
    from uwc import gui, mouse_ui as ui
except ModuleNotFoundError as e:
    if e.name != "PySide6":
        raise
    gui = None

from uwc import basilisk as b


@unittest.skipIf(gui is None, "Install PySide6 for UI tests")
class MouseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = gui.QApplication.instance() or gui.QApplication([])
        cls.app.setStyleSheet(gui.STYLE)

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.parent = gui.QWidget()
        self.parent.settings = gui.QSettings(tmp.name + "/test.ini", gui.QSettings.IniFormat)
        self.snap = b.Snapshot(1, (1,), "2.1", {
            "dpi": [2400, 2400], "stages": [2, [[800, 900], [2400, 2400]]],
            "idle": 300, "threshold": 76, "free": 0, "smart": 0, "accel": 0,
            "tracking": [2], "rate": 1000, "brightness/1": 0, "effect/1": "03000000",
            "button/1": b.block(1, 1, 1), "button/15": "06010501900190",
        })
        with patch.object(ui.MouseDialog, "start"):
            self.editor = ui.MouseDialog(self.parent, b"path")
        self.editor.snapshot = self.snap
        self.editor.reset()
        self.editor.show()
        self.addCleanup(self.editor.hide)
        self.assertEqual(self.editor.changes(), {})

    def test_independent_axes_and_stage(self):
        self.editor.x.setValue(2450)
        self.assertEqual(self.editor.changes(), {"dpi": [2450, 2450]})
        self.editor.locked.click()
        self.editor.y.setValue(2100)
        self.assertEqual(self.editor.changes()["dpi"], [2450, 2100])
        self.editor.pick_stage(1)
        self.assertEqual(self.editor.changes()["dpi"], [800, 900])
        self.assertEqual(self.editor.changes()["stages"][0], 1)
        self.editor.reset()
        self.assertFalse(self.editor.changes())

    def test_binding_round_trip(self):
        for value in [*b.ACTIONS.values(), "06010501900190", b.block(2, 2, 3, 5),
                      b.block(2, 2, 1, 0), b.block(13, 4, 2, 89, 0, 60),
                      b.block(14, 3, 2, 0, 50), b.block(3, 3, 0, 1, 2),
                      *(b.block(i, 2, 0, 1) for i in (4, 5, 15))]:
            with self.subTest(value=value):
                d = ui.BindingDialog(self.editor, "Test", value, (1,))
                self.assertEqual(d.value(), value)
                self.assertTrue(b.valid_button(value, (1,)))

    def test_load_only_stages_a_draft(self):
        self.editor.x.setValue(1200)
        with patch.object(gui.QInputDialog, "getText", return_value=("Work", True)):
            self.editor.save_preset()
        self.editor.reset()
        with patch.object(b, "apply") as write:
            self.editor.load_preset()
            write.assert_not_called()
        self.assertEqual(self.editor.changes(), {"dpi": [1200, 1200]})

    def test_cancel_is_read_only(self):
        self.editor.x.setValue(1200)
        with patch.object(ui, "yes", return_value=False), patch.object(self.editor, "start") as start:
            self.editor.apply_changes()
            start.assert_not_called()

    def test_macro_editor_requires_confirmation(self):
        from PySide6.QtWidgets import QLineEdit, QListWidget, QPushButton
        from uwc import mouse_macros

        tab = self.editor.tabs.widget(5)
        buttons = {w.text(): w for w in tab.findChildren(QPushButton)}
        name = next(w for w in tab.findChildren(QLineEdit) if w.placeholderText())
        name.setText("Test")
        buttons["Добавить шаг"].click()
        self.assertEqual(tab.findChild(QListWidget).count(), 1)
        with patch.object(mouse_macros, "create") as write, patch.object(self.editor, "start") as start:
            with patch.object(ui, "yes", return_value=False):
                buttons["Записать макрос"].click()
                start.assert_not_called()
            with patch.object(ui, "yes", return_value=True):
                buttons["Записать макрос"].click()
                start.call_args.args[0]()
                write.assert_called_once_with(b"path", self.snap, "Test", [["key", 4]])

    def test_editing_inactive_stage_keeps_live_dpi(self):
        self.editor.x.setValue(1800)
        self.editor.rows[0][0].setValue(1200)
        self.assertEqual(self.editor.changes()["dpi"], [1800, 1800])
        self.editor.pick_stage(2)
        self.assertNotIn("dpi", self.editor.changes())

    def test_macro_draft_survives_reload(self):
        tab = self.editor.tabs.widget(5)
        buttons = {w.text(): w for w in tab.findChildren(ui.QPushButton)}
        self.editor.macro_name.setText("Work")
        buttons["Добавить шаг"].click()
        self.editor.reset()
        self.assertEqual(self.editor.macro_name.text(), "Work")
        self.assertEqual(self.editor.macro_steps.count(), 1)
