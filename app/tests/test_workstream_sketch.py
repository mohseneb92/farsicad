import unittest
from farsicad.model import Document

class SketchWorkstreamTests(unittest.TestCase):
    def test_sketch_translation_updates_dependent_pad_and_history(self):
        doc = Document("Sketch drag")
        sketch = doc.add_sketch_rectangle(20, 10, center_x=2, center_y=3)
        pad = doc.add_extrude(sketch.id, 8)
        doc.translate_sketch(sketch.id, 5, -4)
        self.assertEqual((sketch.parameters["center_x"], sketch.parameters["center_y"]), (7.0, -1.0))
        self.assertEqual(pad.profile, [(-3.0, -6.0), (17.0, -6.0), (17.0, 4.0), (-3.0, 4.0)])
        self.assertTrue(doc.undo())
        restored = doc.get_feature(sketch.id)
        self.assertEqual((restored.parameters["center_x"], restored.parameters["center_y"]), (2.0, 3.0))
        self.assertTrue(doc.redo())
        self.assertEqual(doc.get_feature(sketch.id).parameters["center_x"], 7.0)

    def test_sketch_translation_moves_polyline_and_rejects_nonfinite_delta(self):
        doc = Document("Polyline drag")
        line = doc.add_sketch_polyline([(0, 0), (4, 3)])
        doc.translate_sketch(line.id, -2, 6)
        self.assertEqual(line.parameters["points"], [[-2.0, 6.0], [2.0, 9.0]])
        self.assertEqual(line.profile, [(-2.0, 6.0), (2.0, 9.0)])
        with self.assertRaises(ValueError):
            doc.translate_sketch(line.id, float("inf"), 0)

    def test_rectangle_and_circle_sketches_keep_independent_geometry(self):
        doc = Document("Sketch workstream")
        rect = doc.add_sketch_rectangle(40, 20, 12, -8, plane="XZ")
        circle = doc.add_sketch_circle(6, -4, 9, plane="YZ")
        self.assertEqual(rect.parameters["plane"], "XZ")
        self.assertEqual(circle.parameters["plane"], "YZ")
        self.assertEqual((circle.parameters["center_x"], circle.parameters["center_y"]), (-4.0, 9.0))

    def test_editing_sketch_dimensions_refreshes_dependent_pad_profile(self):
        doc = Document("Sketch dependency")
        sketch = doc.add_sketch_rectangle(20, 10, 5, -3)
        pad = doc.add_extrude(sketch.id, 8)
        doc.update_feature(sketch.id, {"x": 30, "center_y": 7})
        self.assertEqual(pad.profile, [(-10.0, 2.0), (20.0, 2.0), (20.0, 12.0), (-10.0, 12.0)])
        self.assertEqual(pad.parameters["x"], 30.0)

    def test_regular_polygon_profile_pads_to_valid_exact_solid(self):
        doc = Document("Polygon pad")
        sketch = doc.add_sketch_polygon(6, 10, center_x=3, center_y=-2,
                                        rotation_degrees=15, plane="XY")
        self.assertEqual(len(sketch.profile), 6)
        pad = doc.add_extrude(sketch.id, 12)
        self.assertEqual(len(pad.profile), 6)
        kernel = __import__("farsicad.kernel", fromlist=["OpenCascadeKernel"]).OpenCascadeKernel()
        shapes = kernel.rebuild_document(doc)
        report = kernel.validate_shape(shapes[0])
        self.assertTrue(report["is_valid"])
        self.assertEqual(report["solid_count"], 1)

    def test_polygon_sketch_supports_all_planes_and_persists(self):
        import tempfile
        from pathlib import Path
        doc = Document("Polygon persistence")
        polygon = doc.add_sketch_polygon(
            7, 12, center_x=4, center_y=-3, rotation_degrees=22,
            plane="YZ", elevation=8)
        self.assertEqual(polygon.kind, "sketch_polygon")
        self.assertEqual(len(polygon.profile), 7)
        self.assertEqual(polygon.parameters["sides"], 7)
        self.assertEqual(polygon.parameters["plane"], "YZ")
        for plane in ("XY", "XZ", "YZ"):
            self.assertEqual(
                doc.add_sketch_polygon(5, 8, plane=plane).parameters["plane"],
                plane)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "polygon.fcd"
            doc.save(path)
            loaded = Document.load(path)
            self.assertEqual(loaded.features[0].profile, polygon.profile)
            self.assertEqual(loaded.features[0].parameters, polygon.parameters)
        feature_ids_before_history = [feature.id for feature in doc.features]
        last_feature_id = feature_ids_before_history[-1]
        self.assertIn(polygon.id, feature_ids_before_history)
        self.assertTrue(doc.undo())
        self.assertNotIn(last_feature_id, [feature.id for feature in doc.features])
        self.assertTrue(doc.redo())
        self.assertEqual(
            [feature.id for feature in doc.features], feature_ids_before_history)
        self.assertIn(polygon.id, [feature.id for feature in doc.features])

    def test_polygon_validation_rejects_bad_sides_radius_and_plane(self):
        doc = Document("Polygon validation")
        for args in ((2, 10), (129, 10), (6, 0), (6, float("inf")),
                     (6, "not-a-number"), (6, 10, float("nan"))):
            with self.subTest(args=args), self.assertRaises(ValueError):
                doc.add_sketch_polygon(*args)
        with self.assertRaises(ValueError):
            doc.add_sketch_polygon(5, 10, plane="AB")

    def test_line_sketch_validates_geometry_and_supports_all_principal_planes(self):
        doc = Document("Line sketch")
        line = doc.add_sketch_line(-5, 2, 15, 12, plane="XZ", elevation=7)
        self.assertEqual(line.kind, "sketch_line")
        self.assertEqual(line.parameters["plane"], "XZ")
        self.assertEqual(line.parameters["elevation"], 7.0)
        self.assertEqual(line.parameters["start_x"], -5.0)
        self.assertTrue(doc.validate_history()["is_valid"])
        for plane in ("XY", "XZ", "YZ"):
            self.assertEqual(doc.add_sketch_line(0, 0, 1, 1, plane=plane).parameters["plane"], plane)
        with self.assertRaises(ValueError):
            doc.add_sketch_line(1, 1, 1, 1)
        with self.assertRaises(ValueError):
            doc.add_sketch_line(0, 0, 1, 1, plane="AB")
        with self.assertRaises(ValueError):
            doc.add_sketch_line(0, 0, float("inf"), 1)

    def test_line_sketch_persists_and_participates_in_undo_redo(self):
        import tempfile
        from pathlib import Path
        doc = Document("Line persistence")
        line = doc.add_sketch_line(1, 2, 30, 40, plane="YZ", elevation=-4)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "line.fcd"
            doc.save(path)
            loaded = Document.load(path)
            self.assertEqual(loaded.features[0].parameters, line.parameters)
        self.assertTrue(doc.undo())
        self.assertEqual(doc.features, [])
        self.assertTrue(doc.redo())
        self.assertEqual(doc.features[0].id, line.id)

    def test_sketch_rejects_nonpositive_dimensions_and_unknown_plane(self):
        doc = Document("Sketch validation")
        with self.assertRaises(ValueError): doc.add_sketch_rectangle(0, 10)
        with self.assertRaises(ValueError): doc.add_sketch_circle(-1)
        with self.assertRaises(ValueError): doc.add_sketch_rectangle(10, 10, plane="AB")

    def test_polyline_sketch_supports_multiple_points_planes_and_history(self):
        import tempfile
        from pathlib import Path
        doc = Document("Polyline sketch")
        polyline = doc.add_sketch_polyline(
            [(0, 0), (10, 0), (12, 8), (20, 9)], plane="YZ", elevation=4)
        self.assertEqual(polyline.kind, "sketch_polyline")
        self.assertEqual(polyline.profile, [(0.0, 0.0), (10.0, 0.0),
                                            (12.0, 8.0), (20.0, 9.0)])
        self.assertEqual(polyline.parameters["plane"], "YZ")
        self.assertTrue(doc.validate_history()["is_valid"])
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "polyline.fcd"
            doc.save(path)
            loaded = Document.load(path)
            self.assertEqual(loaded.features[0].parameters, polyline.parameters)
        self.assertTrue(doc.undo())
        self.assertEqual(doc.features, [])
        self.assertTrue(doc.redo())
        self.assertEqual(doc.features[0].id, polyline.id)

    def test_polyline_rejects_invalid_points_plane_and_zero_length_segments(self):
        doc = Document("Polyline validation")
        invalid = [
            ([], "XY", 0),
            ([(0, 0)], "XY", 0),
            ([(0, 0), (0, 0)], "XY", 0),
            ([(0, 0), (1, 0), (1, 0)], "XY", 0),
            ([(0, 0), (float("inf"), 1)], "XY", 0),
            ([(0, 0), (1, 1)], "AB", 0),
            ([(0, 0), (1, 1)], "XY", float("nan")),
        ]
        for points, plane, elevation in invalid:
            with self.subTest(points=points, plane=plane, elevation=elevation):
                with self.assertRaises(ValueError):
                    doc.add_sketch_polyline(points, plane=plane, elevation=elevation)

    def test_arc_sketch_generates_profile_on_all_principal_planes_and_persists(self):
        import tempfile
        from pathlib import Path
        doc = Document("Arc sketch")
        arc = doc.add_sketch_arc(2, 3, 10, 0, 180, plane="XZ", elevation=7)
        self.assertEqual(arc.kind, "sketch_arc")
        self.assertEqual(arc.parameters["plane"], "XZ")
        self.assertEqual(arc.parameters["radius"], 10.0)
        self.assertEqual(len(arc.profile), 37)
        self.assertAlmostEqual(arc.profile[0][0], 12.0)
        self.assertAlmostEqual(arc.profile[-1][0], -8.0)
        for plane in ("XY", "XZ", "YZ"):
            self.assertEqual(doc.add_sketch_arc(0, 0, 5, 0, 90, plane=plane).parameters["plane"], plane)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "arc.fcd"
            doc.save(path)
            loaded = Document.load(path)
            self.assertEqual(loaded.features[0].parameters, arc.parameters)
        self.assertTrue(doc.undo())
        self.assertTrue(doc.redo())

    def test_arc_sketch_rejects_invalid_radius_angles_coordinates_and_plane(self):
        doc = Document("Arc validation")
        invalid = [(0, 0, 0, 0, 90, "XY", 0), (0, 0, -2, 0, 90, "XY", 0),
                   (0, 0, 2, 10, 10, "XY", 0), (0, 0, 2, 0, 361, "XY", 0),
                   (float("inf"), 0, 2, 0, 90, "XY", 0),
                   (0, 0, 2, 0, 90, "AB", 0),
                   (0, 0, 2, 0, 90, "XY", float("nan"))]
        for args in invalid:
            with self.subTest(args=args), self.assertRaises(ValueError):
                doc.add_sketch_arc(*args)


    def test_polygon_translation_refreshes_dependent_pad_profile(self):
        doc = Document("Polygon dependency")
        sketch = doc.add_sketch_polygon(5, 10, center_x=2, center_y=-3)
        pad = doc.add_extrude(sketch.id, 12)
        original = list(pad.profile)
        doc.translate_sketch(sketch.id, 4, 7)
        expected = [(x + 4, y + 7) for x, y in original]
        self.assertEqual(pad.profile, expected)
        self.assertEqual(sketch.profile, expected)
        self.assertTrue(doc.undo())
        self.assertEqual(doc.get_feature(pad.id).profile, original)
        self.assertTrue(doc.redo())
        self.assertEqual(doc.get_feature(pad.id).profile, expected)

    def test_translation_rejects_origin_constrained_sketch_without_mutation(self):
        doc = Document("Constrained sketch")
        sketch = doc.add_sketch_rectangle(20, 10)
        doc.add_origin_constraint(sketch.id)
        before = doc._state()
        with self.assertRaisesRegex(ValueError, "قید مبدأ"):
            doc.translate_sketch(sketch.id, 5, -2)
        self.assertEqual(doc._state(), before)


    def test_rectangle_translation_refreshes_pad_revolve_pocket_and_loft(self):
        doc = Document("Rectangle drag dependents")
        sketch = doc.add_sketch_rectangle(20, 10, center_x=2, center_y=3)
        pad = doc.add_extrude(sketch.id, 8)
        pocket = doc.add_pocket(sketch.id, 2)
        revolve = doc.add_revolve(sketch.id)
        upper = doc.add_sketch_rectangle(12, 8, elevation=25)
        loft = doc.add_loft([sketch.id, upper.id])

        original_profile = list(pad.profile)
        doc.translate_sketch(sketch.id, 5, -4)
        expected = [(x + 5, y - 4) for x, y in original_profile]
        self.assertEqual(pad.profile, expected)
        self.assertEqual(pocket.profile, expected)
        self.assertEqual(revolve.profile, expected)
        self.assertEqual(revolve.parameters["axis_x"], -3.0)
        self.assertEqual(loft.parameters["sections"][0], expected)
        self.assertEqual(loft.parameters["heights"], [0.0, 25.0])

        self.assertTrue(doc.undo())
        self.assertEqual(doc.get_feature(pad.id).profile, original_profile)
        self.assertEqual(doc.get_feature(revolve.id).parameters["axis_x"], -8.0)
        self.assertTrue(doc.redo())
        self.assertEqual(doc.get_feature(pocket.id).profile, expected)
        self.assertEqual(doc.get_feature(loft.id).parameters["sections"][0], expected)

    def test_circle_translation_refreshes_hole_and_loft_dependents(self):
        doc = Document("Circle drag dependents")
        base = doc.add_sketch_rectangle(40, 30)
        doc.add_extrude(base.id, 20)
        circle = doc.add_sketch_circle(5, center_x=2, center_y=3, elevation=0)
        hole = doc.add_hole(circle.id, 12)
        upper = doc.add_sketch_circle(3, center_x=2, center_y=3, elevation=25)
        loft = doc.add_loft([circle.id, upper.id])

        doc.translate_sketch(circle.id, -4, 6)
        self.assertEqual((hole.parameters["center_x"], hole.parameters["center_y"]), (-2.0, 9.0))
        self.assertEqual(loft.parameters["sections"][0][0], (3.0, 9.0))
        self.assertEqual(loft.parameters["heights"], [0.0, 25.0])

        self.assertTrue(doc.undo())
        restored_hole = doc.get_feature(hole.id)
        self.assertEqual((restored_hole.parameters["center_x"],
                          restored_hole.parameters["center_y"]), (2.0, 3.0))
        self.assertTrue(doc.redo())
        self.assertEqual(doc.get_feature(hole.id).parameters["center_x"], -2.0)

if __name__ == "__main__": unittest.main()
