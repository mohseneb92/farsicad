import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import unittest
from PySide6.QtWidgets import QApplication, QTabWidget, QPushButton

from farsicad.main import MainWindow


class MeasurementUiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.window = MainWindow()

    def tearDown(self):
        self.window.close()
        self.window.deleteLater()
        self.app.processEvents()

    def test_measurement_tab_and_commands_exist(self):
        tabs = self.window.findChild(QTabWidget)
        self.assertIsNotNone(tabs)
        self.assertIn("اندازه‌گیری", [tabs.tabText(i) for i in range(tabs.count())])
        labels = [button.text() for button in self.window.findChildren(QPushButton)]
        self.assertIn("اندازه‌گیری انتخاب", labels)
        self.assertIn("فاصله / زاویه دو انتخاب", labels)
        self.assertIn("حجم و خواص بدنه", labels)
        self.assertIn("اعتبارسنجی هندسه", labels)

    def test_measurement_result_format(self):
        cases = [
            ({"kind": "edge_length", "value": 12.5, "unit": "mm"}, "طول لبه: 12.5000 میلی‌متر"),
            ({"kind": "face_area", "value": 200.0, "unit": "mm^2"}, "مساحت سطح: 200.000 میلی‌متر مربع"),
            ({"kind": "center_distance", "value": 25.0, "unit": "mm"}, "فاصله مستقیم مراکز: 25.0000 میلی‌متر"),
            ({"kind": "edge_angle", "value": 90.0, "unit": "deg"}, "زاویه بین لبه‌ها: 90.0000 درجه"),
        ]
        for report, expected in cases:
            with self.subTest(kind=report["kind"]):
                self.assertEqual(self.window._format_measurement_report(report), expected)

    def test_geometry_validation_report_formats_integrity_and_issues(self):
        report = {
            "is_valid": False, "solid_count": 0, "shell_count": 1,
            "face_count": 6, "edge_count": 12, "volume": 0.0,
            "surface_area": 2200.0, "bounding_box": {"size": (10.0, 20.0, 30.0)},
            "issues": ["هیچ حجم بسته‌ای (Solid) در هندسه وجود ندارد."],
        }
        text = self.window._format_geometry_validation_report(report, 1)
        self.assertIn("بدنه 1: وضعیت: نامعتبر", text)
        self.assertIn("تعداد سطح: 6", text)
        self.assertIn("ابعاد: 10.000 × 20.000 × 30.000 mm", text)
        self.assertIn("هیچ حجم بسته‌ای", text)

    def test_solid_geometry_report_formats_volume_area_center_and_bounds(self):
        report = {
            "volume_mm3": 6000.0, "surface_area_mm2": 2200.0,
            "center_of_mass_mm": (5.0, 10.0, 15.0),
            "bounding_box_mm": {"x": 10.0, "y": 20.0, "z": 30.0},
        }
        text = self.window._format_solid_geometry_report(report, 2)
        self.assertIn("بدنه 2: حجم: 6,000.000 میلی‌متر مکعب", text)
        self.assertIn("مساحت کل: 2,200.000 میلی‌متر مربع", text)
        self.assertIn("مرکز هندسی: 5.000, 10.000, 15.000 mm", text)
        self.assertIn("ابعاد جعبه محاطی: 10.000 × 20.000 × 30.000 mm", text)


if __name__ == "__main__":
    unittest.main()
