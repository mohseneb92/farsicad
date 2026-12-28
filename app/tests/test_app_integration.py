import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication
from farsicad.main import MainWindow


class MainWindowKernelIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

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
