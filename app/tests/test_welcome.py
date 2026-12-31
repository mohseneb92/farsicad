import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QPushButton
from farsicad.welcome import WelcomeWindow, recent_files, record_recent_file


class WelcomeWindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.window = WelcomeWindow()

    def tearDown(self):
        self.window.close()
        self.window.deleteLater()
        self.app.processEvents()

    def test_welcome_opens_on_home_with_four_navigation_sections(self):
        self.assertEqual(self.window.pages.currentIndex(), 0)
        self.assertEqual(len(self.window.nav_buttons), 4)
        self.assertEqual(
            [button.text() for button in self.window.nav_buttons],
            ["خانه", "اخیر", "آموزش", "اطلاعیه‌ها"])
        self.assertTrue(self.window.part_button.findChild(QPushButton).isEnabled())
        self.assertFalse(self.window.assembly_button.findChild(QPushButton).isEnabled())
        self.assertFalse(self.window.drawing_button.findChild(QPushButton).isEnabled())

    def test_part_card_emits_new_part_request(self):
        requested = []
        self.window.newPartRequested.connect(lambda: requested.append(True))
        buttons = self.window.part_button.findChildren(type(self.window.open_button))
        self.assertTrue(buttons)
        buttons[-1].click()
        self.assertEqual(requested, [True])

    def test_navigation_switches_pages(self):
        self.window.nav_buttons[1].click()
        self.assertEqual(self.window.pages.currentIndex(), 1)
        self.window.nav_buttons[2].click()
        self.assertEqual(self.window.pages.currentIndex(), 2)
        self.window.nav_buttons[3].click()
        self.assertEqual(self.window.pages.currentIndex(), 3)

    def test_recent_file_registry_deduplicates_and_keeps_existing_paths(self):
        with tempfile.TemporaryDirectory() as folder:
            first = Path(folder) / "first.fcd"
            second = Path(folder) / "second.fcd"
            first.write_text("first", encoding="utf-8")
            second.write_text("second", encoding="utf-8")
            record_recent_file(str(first))
            record_recent_file(str(second))
            record_recent_file(str(first))
            self.assertEqual(recent_files()[:2], [str(first.resolve()), str(second.resolve())])


if __name__ == "__main__":
    unittest.main()
