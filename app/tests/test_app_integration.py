import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication
from unittest.mock import patch
from farsicad.main import MainWindow


class MainWindowKernelIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_polygon_sketch_ui_draws_closed_profile_and_pads_to_valid_solid(self):
        window = MainWindow()
        try:
            with patch("farsicad.main.QInputDialog.getInt", return_value=(6, True)), \
                 patch("farsicad.main.QInputDialog.getDouble",
                       side_effect=[(20.0, True), (2.0, True), (-3.0, True),
                                    (15.0, True), (0.0, True)]), \
                 patch("farsicad.main.QInputDialog.getItem", return_value=("XY", True)):
                window.add_polygon_sketch()
            self.assertEqual(len(window.doc.features), 1)
            polygon = window.doc.features[0]
            self.assertEqual(polygon.kind, "sketch_polygon")
            self.assertEqual(len(polygon.profile), 6)
            self.assertEqual(window.tree.topLevelItem(0).childCount(), 1)
            world_points = window.viewport._sketch_polyline_world_points(polygon)
            self.assertEqual(len(world_points), 6)
            self.assertAlmostEqual(world_points[0][2], 0.0)

            window.selected_id = polygon.id
            window.spin["z"].setValue(15.0)
            window.add_extrude()
            self.assertEqual(window.doc.features[-1].kind, "extrude")
            self.assertEqual(len(window.viewport._solid_shapes), 1)
            report = window.viewport.kernel.validate_shape(
                window.viewport._solid_shapes[0])
            self.assertTrue(report["is_valid"])
            self.assertEqual(report["solid_count"], 1)
            self.assertIsNone(window.viewport._geometry_error)
        finally:
            window.close()
            window.deleteLater()
            self.app.processEvents()

    def test_create_box_rebuilds_exact_geometry_and_updates_feature_tree(self):
        window = MainWindow()
        try:
            self.assertTrue(window.viewport.kernel.capabilities.exact_brep)
            window.add_box()
            self.assertEqual(len(window.doc.features), 1)
            self.assertEqual(window.doc.features[0].kind, "box")
            self.assertEqual(window.tree.topLevelItemCount(), 1)
            self.assertEqual(window.tree.topLevelItem(0).childCount(), 1)
            self.assertEqual(len(window.viewport._solid_shapes), 1)
            self.assertIsNone(window.viewport._geometry_error)
            self.assertGreaterEqual(len(window.viewport._topology_items["edge"]), 12)
            self.assertGreaterEqual(len(window.viewport._topology_items["face"]), 6)
        finally:
            window.close()
            window.deleteLater()
            self.app.processEvents()


if __name__ == "__main__":
    unittest.main()
