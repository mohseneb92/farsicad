import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import unittest
from PySide6.QtWidgets import QApplication, QTabWidget, QPushButton, QMessageBox
from unittest.mock import patch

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
        self.assertIn("اعتبارسنجی کل مدل", labels)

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

    def test_document_validation_report_lists_body_summary_and_issues(self):
        class Kernel:
            def rebuild_document(self, document):
                return ["shape-a", "shape-b"]
            last_rebuild_body_sources = [
                {"feature_id": "feature-a", "body_index": 0},
                {"feature_id": "feature-b", "body_index": 0},
            ]
            def validate_shapes(self, shapes):
                return {
                    "is_valid": False, "shape_count": 2, "invalid_indices": [1],
                    "shapes": [
                        {"is_valid": True, "issues": []},
                        {"is_valid": False, "issues": ["هندسه فاقد حجم بسته است."]},
                    ],
                }
        class Feature:
            def __init__(self, name):
                self.name = name
        class Document:
            features = []
            def get_feature(self, feature_id):
                return Feature({"feature-a": "قطعه اول", "feature-b": "قطعه دوم"}[feature_id])
        self.window.viewport.kernel = Kernel()
        self.window.doc = Document()
        with patch.object(QMessageBox, 'information') as show_information:
            self.window.validate_document_geometry()
        show_information.assert_called_once()
        message = show_information.call_args.args[2]
        self.assertIn("بدنه‌های معتبر: 1", message)
        self.assertIn("بدنه‌های نامعتبر: 1", message)
        self.assertIn("قطعه دوم", message)
        self.assertIn("هندسه فاقد حجم بسته است", message)

    def test_history_diagnostics_command_is_available_and_reports_issues(self):
        labels = [button.text() for button in self.window.findChildren(QPushButton)]
        self.assertIn("تشخیص خطاهای تاریخچه مدل", labels)
        class Document:
            def validate_history(self):
                return {
                    "is_valid": False, "feature_count": 3, "issue_count": 1,
                    "issues": [{
                        "feature_name": "Pocket test", "code": "missing_target",
                        "message": "بدنه هدف وجود ندارد.",
                    }],
                }
        self.window.doc = Document()
        with patch.object(QMessageBox, "information") as show_information:
            self.window.diagnose_document_history()
        message = show_information.call_args.args[2]
        self.assertIn("تعداد خطاهای تاریخچه: 1", message)
        self.assertIn("Pocket test", message)
        self.assertIn("بدنه هدف وجود ندارد", message)

    def test_interference_command_is_available_and_reports_body_pair(self):
        labels = [button.text() for button in self.window.findChildren(QPushButton)]
        self.assertIn("بررسی تداخل بدنه‌ها", labels)

        class Kernel:
            last_rebuild_body_sources = [
                {"feature_id": "feature-a", "body_index": 0},
                {"feature_id": "feature-b", "body_index": 1},
            ]
            def rebuild_document(self, document):
                return ["shape-a", "shape-b"]
            def check_interferences(self, shapes):
                return {
                    "body_count": 2, "pair_count": 1, "interference_count": 1,
                    "has_interference": True,
                    "interferences": [{
                        "first_index": 0, "second_index": 1,
                        "overlap_volume_mm3": 125.0,
                    }],
                }
        class Feature:
            def __init__(self, name):
                self.name = name
        class Document:
            def get_feature(self, feature_id):
                return Feature({"feature-a": "قطعه اول", "feature-b": "قطعه دوم"}[feature_id])
        self.window.viewport.kernel = Kernel()
        self.window.doc = Document()
        with patch.object(QMessageBox, "information") as show_information:
            self.window.check_document_interferences()
        message = show_information.call_args.args[2]
        self.assertIn("تداخل‌های حجمی: 1", message)
        self.assertIn("قطعه اول", message)
        self.assertIn("قطعه دوم", message)
        self.assertIn("125.000000 mm³", message)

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
