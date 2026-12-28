import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import unittest

from PySide6.QtWidgets import QApplication

from farsicad.main import MainWindow


class MaterialUiIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.window = MainWindow()
        self.window.add_box()
        self.feature = self.window.doc.features[-1]
        self.window.selected_id = self.feature.id

    def tearDown(self):
        self.window.close()
        self.window.deleteLater()
        self.app.processEvents()

    def test_material_tab_exposes_assignment_and_mass_report(self):
        tabs = self.window.findChild(__import__(
            "PySide6.QtWidgets", fromlist=["QTabWidget"]).QTabWidget)
        self.assertIsNotNone(tabs)
        self.assertIn("مواد", [tabs.tabText(i) for i in range(tabs.count())])
        labels = [button.text() for button in self.window.findChildren(
            __import__("PySide6.QtWidgets", fromlist=["QPushButton"]).QPushButton)]
        self.assertIn("اختصاص ماده به قطعه / بدنه", labels)
        self.assertIn("گزارش جرم و مرکز جرم", labels)

    def test_ui_bridge_assigns_preset_and_custom_density(self):
        self.window.assign_material_to_selected(material="steel")
        self.assertEqual(self.window.doc.get_feature(self.feature.id).parameters["material"], "steel")
        self.window.assign_material_to_selected(density_kg_m3=2700.0)
        parameters = self.window.doc.get_feature(self.feature.id).parameters
        self.assertEqual(parameters["density_kg_m3"], 2700.0)
        self.assertNotIn("material", parameters)

    def test_ui_bridge_clears_assignment_and_supports_undo(self):
        self.window.assign_material_to_selected(material="steel")
        self.window.assign_material_to_selected()
        self.assertNotIn("material", self.window.doc.get_feature(self.feature.id).parameters)
        self.assertTrue(self.window.doc.undo())
        self.assertEqual(self.window.doc.get_feature(self.feature.id).parameters["material"], "steel")

    def test_mass_report_explains_unassigned_bodies(self):
        report = {
            "body_count": 1, "volume_mm3": 1000.0, "surface_area_mm2": 600.0,
            "center_of_mass_mm": None, "mass_assigned": False,
            "unassigned_body_count": 1, "bodies": [
                {"feature_name": "Box", "body_index": 0}
            ],
        }
        text = self.window._format_material_report(report)
        self.assertIn("جرم کل محاسبه نشده است", text)
        self.assertIn("بدون تخصیص ماده: 1 بدنه", text)


if __name__ == "__main__":
    unittest.main()
