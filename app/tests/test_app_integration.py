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

    def test_spline_sketch_ui_creates_open_smooth_curve_and_viewport_path(self):
        from farsicad.model import Document
        from farsicad.viewport import Viewport
        doc = Document("Spline UI integration")
        spline = doc.add_sketch_spline([(0, 0), (10, 15), (20, -5), (30, 0)], plane="YZ", elevation=6)
        viewport = Viewport()
        try:
            viewport.set_document(doc)
            points = viewport._sketch_polyline_world_points(spline)
            self.assertEqual(len(points), len(spline.profile))
            self.assertGreater(len(points), 40)
            self.assertTrue(all(abs(point[0] - 6.0) < 1e-9 for point in points))
            self.assertEqual(points[0], (6.0, 0.0, 0.0))
            self.assertEqual(points[-1], (6.0, 30.0, 0.0))
        finally:
            viewport.close()
            viewport.deleteLater()
            self.app.processEvents()

    def test_ellipse_sketch_ui_draws_profile_and_pads_to_valid_solid(self):
        window = MainWindow()
        try:
            with patch("farsicad.main.QInputDialog.getDouble",
                       side_effect=[(18.0, True), (9.0, True), (2.0, True),
                                    (-3.0, True), (25.0, True), (4.0, True)]), \
                 patch("farsicad.main.QInputDialog.getItem", return_value=("XZ", True)):
                window.add_ellipse_sketch()
            ellipse = window.doc.features[0]
            self.assertEqual(ellipse.kind, "sketch_ellipse")
            self.assertEqual(len(ellipse.profile), 96)
            self.assertEqual(window.tree.topLevelItem(0).childCount(), 1)
            world_points = window.viewport._sketch_polyline_world_points(ellipse)
            self.assertEqual(len(world_points), 96)
            self.assertTrue(all(abs(point[1] - 4.0) < 1e-8 for point in world_points))
            window.selected_id = ellipse.id
            window.spin["z"].setValue(12.0)
            window.add_extrude()
            self.assertEqual(window.doc.features[-1].kind, "extrude")
            self.assertEqual(len(window.viewport._solid_shapes), 1)
            self.assertTrue(window.doc.undo())
            self.assertEqual(len(window.doc.features), 1)
        finally:
            window.close()
            window.deleteLater()
            self.app.processEvents()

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

    def test_viewport_projects_rectangle_circle_and_polygon_sketches_for_selection(self):
        from PySide6.QtCore import QPointF
        from PySide6.QtGui import QMouseEvent
        from PySide6.QtCore import QEvent
        from PySide6.QtWidgets import QApplication
        from farsicad.model import Document
        from farsicad.viewport import Viewport

        app = QApplication.instance() or QApplication([])
        doc = Document("Sketch picking")
        rectangle = doc.add_sketch_rectangle(40, 20)
        circle = doc.add_sketch_circle(12, center_x=55)
        polygon = doc.add_sketch_polygon(5, 10, center_x=95)
        viewport = Viewport()
        try:
            viewport.resize(640, 480)
            viewport.set_document(doc)
            # Sketch-only documents establish their view transform from sketch geometry.
            viewport._draw_sketch_lines_for_test = True
            paths = [viewport._sketch_polyline_world_points(feature)
                     for feature in doc.features]
            self.assertEqual([len(path) for path in paths], [4, 64, 5])
            self.assertEqual(paths[0][0], (-20.0, -10.0, 0.0))
            self.assertAlmostEqual(paths[1][0][0], 67.0)
            self.assertEqual(viewport.selected_sketch_id, None)
            viewport.close()
        finally:
            viewport.deleteLater()
            app.processEvents()

    def test_viewport_click_selects_sketch_and_syncs_feature_tree(self):
        from PySide6.QtCore import Qt
        from PySide6.QtGui import QMouseEvent

        window = MainWindow()
        try:
            feature = window.doc.add_sketch_rectangle(40.0, 20.0)
            window._refresh_tree()
            window.show()
            self.app.processEvents()
            path = window.viewport._sketch_polyline_world_points(feature)
            screen = window.viewport._screen_point(path[0])
            event = QMouseEvent(
                QMouseEvent.Type.MouseButtonPress, screen,
                Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton,
                Qt.KeyboardModifier.NoModifier)
            self.app.sendEvent(window.viewport, event)
            self.app.processEvents()
            self.assertEqual(window.selected_id, feature.id)
            self.assertEqual(window.viewport.selected_sketch_id, feature.id)
            self.assertEqual(window.tree.selectedItems()[0].data(
                0, Qt.ItemDataRole.UserRole), feature.id)
            self.assertIn(feature.name, window.property_title.text())
        finally:
            window.close()
            window.deleteLater()
            self.app.processEvents()

    def test_viewport_click_selects_sketch_on_all_principal_planes(self):
        from PySide6.QtCore import Qt
        from PySide6.QtGui import QMouseEvent

        for plane in ("XY", "XZ", "YZ"):
            with self.subTest(plane=plane):
                window = MainWindow()
                try:
                    feature = window.doc.add_sketch_rectangle(40.0, 20.0, plane=plane)
                    window._refresh_tree()
                    window.show()
                    self.app.processEvents()
                    point = window.viewport._screen_point(
                        window.viewport._sketch_polyline_world_points(feature)[0])
                    event = QMouseEvent(
                        QMouseEvent.Type.MouseButtonPress, point,
                        Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton,
                        Qt.KeyboardModifier.NoModifier)
                    self.app.sendEvent(window.viewport, event)
                    self.app.processEvents()
                    self.assertEqual(window.selected_id, feature.id)
                    self.assertEqual(window.viewport.selected_sketch_id, feature.id)
                    self.assertIsNotNone(window.viewport._sketch_drag)
                finally:
                    window.close()
                    window.deleteLater()
                    self.app.processEvents()

    def test_sketch_drag_release_outside_viewport_commits_and_clears_state(self):
        from PySide6.QtCore import Qt, QPointF
        from PySide6.QtGui import QMouseEvent

        window = MainWindow()
        try:
            feature = window.doc.add_sketch_rectangle(40.0, 20.0)
            window._refresh_tree()
            window.show()
            self.app.processEvents()
            point = window.viewport._screen_point(
                window.viewport._sketch_polyline_world_points(feature)[0])
            start = QPointF(point)
            outside = QPointF(-20.0, -18.0)
            press = QMouseEvent(
                QMouseEvent.Type.MouseButtonPress, start,
                Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton,
                Qt.KeyboardModifier.NoModifier)
            release = QMouseEvent(
                QMouseEvent.Type.MouseButtonRelease, outside,
                Qt.MouseButton.LeftButton, Qt.MouseButton.NoButton,
                Qt.KeyboardModifier.NoModifier)
            self.app.sendEvent(window.viewport, press)
            self.app.sendEvent(window.viewport, release)
            self.app.processEvents()

            moved = window.doc.get_feature(feature.id)
            self.assertNotEqual(
                (moved.parameters["center_x"], moved.parameters["center_y"]),
                (0.0, 0.0))
            self.assertIsNone(window.viewport._sketch_drag)
            self.assertEqual(len(window.doc._undo), 2)
            self.assertTrue(window.doc.undo())
            restored = window.doc.get_feature(feature.id)
            self.assertEqual(
                (restored.parameters["center_x"], restored.parameters["center_y"]),
                (0.0, 0.0))
        finally:
            window.close()
            window.deleteLater()
            self.app.processEvents()

    def test_dragging_sketch_moves_model_and_is_undoable(self):
        from PySide6.QtCore import Qt, QPointF
        from PySide6.QtGui import QMouseEvent
        window = MainWindow()
        try:
            feature = window.doc.add_sketch_rectangle(40.0, 20.0)
            window._refresh_tree()
            window.show()
            self.app.processEvents()
            point = window.viewport._screen_point(
                window.viewport._sketch_polyline_world_points(feature)[0])
            start = QPointF(point)
            end = QPointF(point.x() + 18.0, point.y() + 9.0)
            press = QMouseEvent(QMouseEvent.Type.MouseButtonPress, start,
                Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
            release = QMouseEvent(QMouseEvent.Type.MouseButtonRelease, end,
                Qt.MouseButton.LeftButton, Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier)
            self.app.sendEvent(window.viewport, press)
            self.app.sendEvent(window.viewport, release)
            self.app.processEvents()
            moved = window.doc.get_feature(feature.id)
            self.assertNotAlmostEqual(moved.parameters["center_x"], 0.0)
            self.assertNotAlmostEqual(moved.parameters["center_y"], 0.0)
            self.assertEqual(window.selected_id, feature.id)
            self.assertTrue(window.doc.undo())
            self.assertEqual(window.doc.get_feature(feature.id).parameters["center_x"], 0.0)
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



    def test_sketch_click_below_drag_threshold_does_not_move_model(self):
        from PySide6.QtCore import Qt, QPointF
        from PySide6.QtGui import QMouseEvent
        window = MainWindow()
        try:
            feature = window.doc.add_sketch_rectangle(40.0, 20.0)
            undo_depth = len(window.doc._undo)
            window._refresh_tree()
            window.show()
            self.app.processEvents()
            point = window.viewport._screen_point(
                window.viewport._sketch_polyline_world_points(feature)[0])
            start = QPointF(point)
            end = QPointF(point.x() + 2.0, point.y() + 1.0)
            press = QMouseEvent(QMouseEvent.Type.MouseButtonPress, start,
                Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
            release = QMouseEvent(QMouseEvent.Type.MouseButtonRelease, end,
                Qt.MouseButton.LeftButton, Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier)
            self.app.sendEvent(window.viewport, press)
            self.app.sendEvent(window.viewport, release)
            self.app.processEvents()
            moved = window.doc.get_feature(feature.id)
            self.assertEqual((moved.parameters["center_x"], moved.parameters["center_y"]), (0.0, 0.0))
            self.assertEqual(len(window.doc._undo), undo_depth)
        finally:
            window.close()
            window.deleteLater()
            self.app.processEvents()

    def test_sketch_drag_preview_does_not_mutate_model_until_release(self):
        from PySide6.QtCore import Qt, QPointF
        from PySide6.QtGui import QMouseEvent
        window = MainWindow()
        try:
            feature = window.doc.add_sketch_rectangle(40.0, 20.0)
            window._refresh_tree()
            window.show()
            self.app.processEvents()
            point = window.viewport._screen_point(
                window.viewport._sketch_polyline_world_points(feature)[0])
            start = QPointF(point)
            moved = QPointF(point.x() + 14.0, point.y() - 8.0)
            press = QMouseEvent(QMouseEvent.Type.MouseButtonPress, start,
                Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
            move = QMouseEvent(QMouseEvent.Type.MouseMove, moved,
                Qt.MouseButton.NoButton, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
            self.app.sendEvent(window.viewport, press)
            self.app.sendEvent(window.viewport, move)
            self.app.processEvents()
            current = window.doc.get_feature(feature.id)
            self.assertEqual((current.parameters["center_x"], current.parameters["center_y"]), (0.0, 0.0))
            self.assertIsNotNone(window.viewport._sketch_drag)
            self.assertEqual(window.viewport._sketch_drag["current"], moved)
            release = QMouseEvent(QMouseEvent.Type.MouseButtonRelease, moved,
                Qt.MouseButton.LeftButton, Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier)
            self.app.sendEvent(window.viewport, release)
            self.app.processEvents()
            self.assertIsNone(window.viewport._sketch_drag)
            current = window.doc.get_feature(feature.id)
            self.assertNotEqual((current.parameters["center_x"], current.parameters["center_y"]), (0.0, 0.0))
        finally:
            window.close()
            window.deleteLater()
            self.app.processEvents()

    def test_escape_cancels_sketch_drag_without_mutating_model(self):
        from PySide6.QtCore import Qt, QPointF
        from PySide6.QtGui import QKeyEvent, QMouseEvent
        window = MainWindow()
        try:
            feature = window.doc.add_sketch_rectangle(40.0, 20.0)
            window._refresh_tree()
            window.show()
            self.app.processEvents()
            point = window.viewport._screen_point(
                window.viewport._sketch_polyline_world_points(feature)[0])
            start = QPointF(point)
            moved = QPointF(point.x() + 16.0, point.y() - 7.0)
            press = QMouseEvent(QMouseEvent.Type.MouseButtonPress, start,
                Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
            move = QMouseEvent(QMouseEvent.Type.MouseMove, moved,
                Qt.MouseButton.NoButton, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
            self.app.sendEvent(window.viewport, press)
            self.app.sendEvent(window.viewport, move)
            self.assertIsNotNone(window.viewport._sketch_drag)
            self.assertEqual(len(window.doc._undo), 1)
            self.assertEqual(window.viewport.focusPolicy(), Qt.FocusPolicy.StrongFocus)
            self.assertTrue(window.viewport.hasFocus())
            escape = QKeyEvent(QKeyEvent.Type.KeyPress, Qt.Key.Key_Escape,
                Qt.KeyboardModifier.NoModifier)
            self.app.sendEvent(window.viewport, escape)
            self.app.processEvents()
            self.assertIsNone(window.viewport._sketch_drag)
            self.assertEqual(window.doc.get_feature(feature.id).parameters["center_x"], 0.0)
            self.assertEqual(window.doc.get_feature(feature.id).parameters["center_y"], 0.0)
            self.assertEqual(len(window.doc._undo), 1)
        finally:
            window.close()
            window.deleteLater()
            self.app.processEvents()

    def test_origin_constrained_sketch_drag_is_rejected_and_preview_cleared(self):
        from PySide6.QtCore import Qt, QPointF
        from PySide6.QtGui import QMouseEvent
        window = MainWindow()
        try:
            feature = window.doc.add_sketch_rectangle(40.0, 20.0)
            window.doc.add_origin_constraint(feature.id)
            window._refresh_tree()
            window.show()
            self.app.processEvents()
            point = window.viewport._screen_point(
                window.viewport._sketch_polyline_world_points(feature)[0])
            start = QPointF(point)
            end = QPointF(point.x() + 18.0, point.y() + 8.0)
            press = QMouseEvent(QMouseEvent.Type.MouseButtonPress, start,
                Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
            release = QMouseEvent(QMouseEvent.Type.MouseButtonRelease, end,
                Qt.MouseButton.LeftButton, Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier)
            with patch("farsicad.main.QMessageBox.warning") as warning:
                self.app.sendEvent(window.viewport, press)
                self.app.sendEvent(window.viewport, release)
                self.app.processEvents()
            warning.assert_called_once()
            self.assertIsNone(window.viewport._sketch_drag)
            moved = window.doc.get_feature(feature.id)
            self.assertEqual((moved.parameters["center_x"], moved.parameters["center_y"]), (0.0, 0.0))
            self.assertEqual(len(window.doc._undo), 2)
        finally:
            window.close()
            window.deleteLater()
            self.app.processEvents()


    def test_screen_delta_inverse_projection_for_all_sketch_planes(self):
        from farsicad.viewport import Viewport
        scale = 2.5
        cases = {
            "XY": (3.0, -4.0),
            "XZ": (-2.0, 5.0),
            "YZ": (6.0, 1.5),
        }
        for plane, (dx, dy) in cases.items():
            if plane == "XY":
                sx = 0.8660254037844386 * scale * (dx - dy)
                sy = 0.5 * scale * (dx + dy)
            elif plane == "XZ":
                sx = 0.8660254037844386 * scale * dx
                sy = scale * (0.5 * dx - dy)
            else:
                sx = -0.8660254037844386 * scale * dx
                sy = scale * (0.5 * dx - dy)
            actual = Viewport._screen_delta_to_sketch_delta(sx, sy, scale, plane)
            self.assertAlmostEqual(actual[0], dx)
            self.assertAlmostEqual(actual[1], dy)


    def test_dragging_sketch_preserves_local_coordinates_on_all_planes(self):
        from PySide6.QtCore import Qt, QPointF
        from PySide6.QtGui import QMouseEvent
        for plane in ("XY", "XZ", "YZ"):
            window = MainWindow()
            try:
                feature = window.doc.add_sketch_rectangle(40.0, 20.0, plane=plane)
                window._refresh_tree()
                window.show()
                self.app.processEvents()
                point = window.viewport._screen_point(
                    window.viewport._sketch_polyline_world_points(feature)[0])
                start = QPointF(point)
                end = QPointF(point.x() + 18.0, point.y() - 11.0)
                press = QMouseEvent(QMouseEvent.Type.MouseButtonPress, start,
                    Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
                self.app.sendEvent(window.viewport, press)
                self.assertIsNotNone(window.viewport._sketch_drag)
                scale = window.viewport._sketch_drag["scale"]
                expected = window.viewport._screen_delta_to_sketch_delta(
                    18.0, -11.0, scale, plane)
                release = QMouseEvent(QMouseEvent.Type.MouseButtonRelease, end,
                    Qt.MouseButton.LeftButton, Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier)
                self.app.sendEvent(window.viewport, release)
                self.app.processEvents()
                moved = window.doc.get_feature(feature.id)
                self.assertAlmostEqual(moved.parameters["center_x"], expected[0], places=6)
                self.assertAlmostEqual(moved.parameters["center_y"], expected[1], places=6)
                self.assertIsNone(window.viewport._sketch_drag)
            finally:
                window.close()
                window.deleteLater()
                self.app.processEvents()


    def test_offset_command_creates_profile_and_updates_feature_tree(self):
        from unittest.mock import patch
        window = MainWindow()
        try:
            source = window.doc.add_sketch_rectangle(40.0, 20.0)
            window._refresh_tree()
            window._sketch_selected(source.id)
            with patch("farsicad.main.QInputDialog.getDouble", return_value=(5.0, True)):
                window.offset_selected_sketch()
            self.assertEqual(len(window.doc.features), 2)
            offset = window.doc.features[1]
            self.assertEqual(offset.kind, "sketch_polygon")
            self.assertEqual(window.selected_id, offset.id)
            self.assertEqual(window.tree.topLevelItem(0).childCount(), 2)
            self.assertEqual(len(window.viewport._sketch_polyline_world_points(offset)), 4)
        finally:
            window.close()
            window.deleteLater()
            self.app.processEvents()

    def test_feature_tree_extended_selection_tracks_multiple_features(self):
        window = MainWindow()
        try:
            first = window.doc.add_box(10.0, 10.0, 10.0)
            second = window.doc.add_box(20.0, 20.0, 20.0)
            window._refresh_tree()
            root = window.tree.topLevelItem(0)
            root.child(0).setSelected(True)
            root.child(1).setSelected(True)
            self.app.processEvents()
            self.assertEqual(set(window.selected_ids), {first.id, second.id})
            self.assertIsNone(window.selected_id)
            self.assertIn("2", window.property_title.text())
        finally:
            window.close()
            window.deleteLater()
            self.app.processEvents()

    def test_delete_selected_removes_all_selected_features_and_clears_selection(self):
        window = MainWindow()
        try:
            first = window.doc.add_box(10.0, 10.0, 10.0)
            second = window.doc.add_box(20.0, 20.0, 20.0)
            window._refresh_tree()
            root = window.tree.topLevelItem(0)
            root.child(0).setSelected(True)
            root.child(1).setSelected(True)
            self.app.processEvents()
            window.delete_selected()
            self.assertEqual(window.doc.features, [])
            self.assertEqual(window.tree.topLevelItem(0).childCount(), 0)
            self.assertEqual(window.selected_ids, [])
            self.assertIsNone(window.selected_id)
        finally:
            window.close()
            window.deleteLater()
            self.app.processEvents()

    def test_sketch_grid_visibility_spacing_and_snap_controls(self):
        window = MainWindow()
        try:
            self.assertTrue(window.viewport.grid_visible)
            self.assertFalse(window.viewport.snap_enabled)
            self.assertEqual(window.viewport.grid_spacing_mm, 10.0)
            window.grid_toggle.setChecked(False)
            window.snap_toggle.setChecked(True)
            window.grid_spacing.setValue(5.0)
            self.assertFalse(window.viewport.grid_visible)
            self.assertTrue(window.viewport.snap_enabled)
            self.assertEqual(window.viewport.grid_spacing_mm, 5.0)
        finally:
            window.close()
            window.deleteLater()
            self.app.processEvents()

    def test_sketch_drag_snap_rounds_displacement_to_grid(self):
        from farsicad.viewport import Viewport
        self.assertEqual(Viewport._snap_sketch_delta(6.2, -4.8, 5.0), (5.0, -5.0))
        self.assertEqual(Viewport._snap_sketch_delta(-7.6, 12.4, 5.0), (-10.0, 10.0))
        for spacing in (0.0, -1.0, float("inf")):
            with self.assertRaises(ValueError):
                Viewport._snap_sketch_delta(1.0, 1.0, spacing)

    def test_viewport_cursor_coordinates_round_trip_on_principal_planes(self):
        from farsicad.model import Document
        from farsicad.viewport import Viewport
        for plane in ("XY", "XZ", "YZ"):
            viewport = Viewport()
            try:
                doc = Document()
                feature = doc.add_sketch_rectangle(20.0, 10.0, plane=plane, elevation=7.0)
                viewport.resize(640, 480)
                viewport.set_document(doc)
                viewport.selected_sketch_id = feature.id
                world = {"XY": (12.5, -8.0, 7.0),
                         "XZ": (12.5, 7.0, -8.0),
                         "YZ": (7.0, 12.5, -8.0)}[plane]
                screen = viewport._screen_point(world)
                origin = viewport._screen_point({"XY": (0.0, 0.0, 7.0),
                                                 "XZ": (0.0, 7.0, 0.0),
                                                 "YZ": (7.0, 0.0, 0.0)}[plane])
                actual = viewport._screen_delta_to_sketch_delta(
                    screen.x() - origin.x(), screen.y() - origin.y(),
                    viewport._view_scale, plane)
                self.assertAlmostEqual(actual[0], 12.5, places=6)
                self.assertAlmostEqual(actual[1], -8.0, places=6)
            finally:
                viewport.close()
                viewport.deleteLater()
                self.app.processEvents()

    def test_parallel_and_perpendicular_constraint_controls_use_two_selected_lines(self):
        window = MainWindow()
        try:
            first = window.doc.add_sketch_line(0, 0, 4, 3)
            second = window.doc.add_sketch_line(0, 5, 8, 5)
            window._refresh_tree()
            window.selected_ids = [first.id, second.id]
            window.constrain_selected_lines("parallel")
            p = window.doc.get_feature(first.id).parameters
            self.assertAlmostEqual(p["end_y"], p["start_y"])
            third = window.doc.add_sketch_line(2, 2, 2, 9)
            window.selected_ids = [first.id, third.id]
            window.constrain_selected_lines("perpendicular")
            p = window.doc.get_feature(first.id).parameters
            q = window.doc.get_feature(third.id).parameters
            dot = (p["end_x"]-p["start_x"])*(q["end_x"]-q["start_x"]) + (p["end_y"]-p["start_y"])*(q["end_y"]-q["start_y"])
            self.assertAlmostEqual(dot, 0.0, places=7)
        finally:
            window.close()
            window.deleteLater()
            self.app.processEvents()

    def test_sketch_orientation_constraint_buttons_apply_constraints_to_selected_line(self):
        window = MainWindow()
        try:
            line = window.doc.add_sketch_line(0.0, 1.0, 10.0, 8.0)
            window._refresh_tree()
            window._sketch_selected(line.id)

            def fail_on_warning(*args):
                raise AssertionError(f"Unexpected constraint warning: {args[-1]}")

            # A modal QMessageBox would block a headless CI runner. Turn it into
            # an immediate assertion so the underlying error is visible.
            with patch("farsicad.main.QMessageBox.warning", side_effect=fail_on_warning):
                window.constrain_selected_line("horizontal")
                updated = window.doc.get_feature(line.id)
                self.assertEqual(updated.parameters["end_y"], 1.0)
                self.assertEqual(updated.constraints[-1]["kind"], "horizontal")
                window.constrain_selected_line("vertical")
                updated = window.doc.get_feature(line.id)
                self.assertEqual(updated.parameters["end_x"], 0.0)
                self.assertEqual(updated.constraints[-1]["kind"], "vertical")
        finally:
            window.close()
            window.deleteLater()
            self.app.processEvents()

if __name__ == "__main__":
    unittest.main()
