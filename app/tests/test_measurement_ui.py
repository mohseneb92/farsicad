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
        self.assertIn("اندازه‌گیری", [tabs.tabText(i) for i in range(tabs.count())])
        labels = [button.text() for button in self.window.findChildren(QPushButton)]
        self.assertIn("اندازه‌گیری انتخاب", labels)
        self.assertIn("فاصله / زاویه دو انتخاب", labels)
    def test_measurement_result_format(self):
        text = self.window._format_measurement_report({"kind":"edge_length","value":12.5,"unit":"mm"})
        self.assertEqual(text, "طول لبه: 12.5000 میلی‌متر")
        text = self.window._format_measurement_report({"kind":"face_area","value":250.0,"unit":"mm^2"})
        self.assertEqual(text, "مساحت سطح: 250.000 میلی‌متر مربع")
        self.assertIn("درجه", self.window._format_measurement_report({"kind":"edge_angle","value":90.0,"unit":"deg"}))

if __name__ == "__main__":
    unittest.main()

    def test_measurement_report_formats_metric_units(self):
        cases = [
            ({"kind": "edge_length", "value": 12.5, "unit": "mm"}, "طول لبه: 12.5000 میلی‌متر"),
            ({"kind": "face_area", "value": 200.0, "unit": "mm^2"}, "مساحت سطح: 200.000 میلی‌متر مربع"),
            ({"kind": "center_distance", "value": 25.0, "unit": "mm"}, "فاصله مستقیم مراکز: 25.0000 میلی‌متر"),
            ({"kind": "edge_angle", "value": 90.0, "unit": "deg"}, "زاویه بین لبه‌ها: 90.0000 درجه"),
        ]
        for report, expected in cases:
            with self.subTest(kind=report["kind"]):
                self.assertEqual(self.window._format_measurement_report(report), expected)
