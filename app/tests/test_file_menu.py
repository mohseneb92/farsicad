import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QMessageBox
from farsicad.main import MainWindow


class FileMenuTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.window = MainWindow()

    def tearDown(self):
        with patch("farsicad.main.QMessageBox.question",
                   return_value=QMessageBox.StandardButton.Discard):
            self.window.close()
        self.window.deleteLater()
        self.app.processEvents()

    def _texts(self, menu):
        return [action.text() for action in menu.actions()]

    def test_file_menu_contains_expected_order_and_nested_groups(self):
        self.assertEqual(self.window.file_menu.title(), "فایل")
        labels = self._texts(self.window.file_menu)
        self.assertEqual(labels, [
            "جدید", "باز کردن...", "اسناد اخیر", "", "بستن سند", "ذخیره",
            "ذخیره با نام...", "ذخیره همه", "", "وارد کردن", "خروجی گرفتن",
            "", "چاپ...", "", "خروج"])
        new_menu = self.window.new_menu
        self.assertEqual(self._texts(new_menu), ["قطعه (Part)", "مونتاژ (Assembly)", "نقشه (Drawing)"])
        self.assertTrue(new_menu.actions()[0].isEnabled())
        self.assertFalse(new_menu.actions()[1].isEnabled())
        self.assertFalse(new_menu.actions()[2].isEnabled())
        self.assertEqual(self._texts(self.window.import_menu), ["فایل STEP..."])
        self.assertEqual(self._texts(self.window.export_menu),
                         ["فایل STEP...", "گزارش PDF از نمای فعلی..."])

    def test_file_actions_have_standard_shortcuts(self):
        self.assertEqual(self.window.new_part_action.shortcut().toString(), "Ctrl+N")
        self.assertEqual(self.window.open_action.shortcut().toString(), "Ctrl+O")
        self.assertEqual(self.window.save_action.shortcut().toString(), "Ctrl+S")
        self.assertEqual(self.window.save_as_action.shortcut().toString(), "Ctrl+Shift+S")
        self.assertEqual(self.window.print_action.shortcut().toString(), "Ctrl+P")

    def test_recent_menu_lists_existing_project_files_and_opens_selected_path(self):
        with tempfile.TemporaryDirectory() as folder:
            project = Path(folder) / "recent.fcd"
            from farsicad.model import Document
            Document().save(project)
            from farsicad.welcome import record_recent_file
            record_recent_file(str(project))
            self.window._refresh_recent_menu()
            actions = self.window.recent_menu.actions()
            self.assertGreaterEqual(len(actions), 3)
            self.assertEqual(actions[0].text(), "recent.fcd")
            with patch.object(self.window, "_confirm_discard_changes", return_value=True), \
                 patch.object(self.window, "load_document_file") as load:
                actions[0].trigger()
                load.assert_called_once()
                self.assertTrue(Path(load.call_args.args[0]).samefile(project))

    def test_dirty_document_prompts_before_replacing_and_cancel_preserves_document(self):
        self.window.doc.add_box(10, 10, 10)
        self.window._refresh_tree()
        with patch("farsicad.main.QMessageBox.question",
                   return_value=QMessageBox.StandardButton.Cancel):
            self.assertFalse(self.window.new_document())
        self.assertEqual(len(self.window.doc.features), 1)

    def test_discard_allows_new_document_and_resets_dirty_state(self):
        self.window.doc.add_box(10, 10, 10)
        self.window._refresh_tree()
        with patch("farsicad.main.QMessageBox.question",
                   return_value=QMessageBox.StandardButton.Discard):
            self.assertTrue(self.window.new_document())
        self.assertEqual(self.window.doc.features, [])
        self.assertFalse(self.window._is_document_modified())

    def test_save_as_cancel_returns_false_without_changing_document_path(self):
        with patch("farsicad.main.QFileDialog.getSaveFileName", return_value=("", "")):
            self.assertFalse(self.window.save_as())
        self.assertIsNone(self.window.doc.file_path)

    def test_recent_menu_can_remove_one_file_and_clear_the_list(self):
        with tempfile.TemporaryDirectory() as folder:
            from farsicad.model import Document
            from farsicad.welcome import record_recent_file, recent_files
            first = Path(folder) / "first.fcd"
            second = Path(folder) / "second.fcd"
            Document().save(first)
            Document().save(second)
            record_recent_file(str(first))
            record_recent_file(str(second))
            self.window._refresh_recent_menu()
            remove_action = next(a for a in self.window.recent_menu.actions() if a.text() == "حذف از فهرست: second.fcd")
            remove_action.trigger()
            self.assertEqual(recent_files(), [str(first.resolve())])
            clear_action = next(a for a in self.window.recent_menu.actions() if a.text() == "پاک‌کردن فهرست اسناد اخیر")
            clear_action.trigger()
            self.assertEqual(recent_files(), [])

    def test_close_document_returns_to_welcome_when_callback_exists(self):
        returned = []
        self.window.return_to_welcome = lambda: returned.append(True)
        self.assertTrue(self.window.close_document())
        self.assertEqual(returned, [True])

    def test_close_document_cancel_preserves_document(self):
        self.window.doc.add_box(10, 10, 10)
        self.window._refresh_tree()
        self.window.return_to_welcome = lambda: self.fail("must not return on cancel")
        with patch.object(self.window, "_confirm_discard_changes", return_value=False):
            self.assertFalse(self.window.close_document())
        self.assertEqual(len(self.window.doc.features), 1)

if __name__ == "__main__":
    unittest.main()
