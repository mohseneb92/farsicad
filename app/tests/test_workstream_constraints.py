import unittest
import math
from farsicad.model import Document

class ConstraintWorkstreamTests(unittest.TestCase):
    def test_dimension_constraints_drive_sketch_geometry(self):
        doc = Document("Constraint workstream")
        sketch = doc.add_sketch_rectangle(20, 10)
        doc.add_dimension_constraint(sketch.id, "width", 35)
        doc.add_dimension_constraint(sketch.id, "height", 18)
        self.assertEqual((sketch.parameters["x"], sketch.parameters["y"]), (35.0, 18.0))
        status = doc.sketch_constraint_status(sketch.id)
        self.assertEqual(status["constrained"], 2)
        self.assertEqual(status["remaining"], 3)
        self.assertFalse(status["fully_constrained"])

    def test_constraint_rejects_duplicate_and_nonfinite_dimensions(self):
        doc = Document("Constraint validation")
        sketch = doc.add_sketch_rectangle(20, 10)
        doc.add_dimension_constraint(sketch.id, "width", 20)
        with self.assertRaises(ValueError): doc.add_dimension_constraint(sketch.id, "width", 30)
        with self.assertRaises(ValueError): doc.add_dimension_constraint(sketch.id, "height", float("inf"))

    def test_origin_constraint_drives_center_and_persists(self):
        doc = Document("Origin constraint")
        sketch = doc.add_sketch_rectangle(20, 10, center_x=12, center_y=-7)
        constraint = doc.add_origin_constraint(sketch.id)
        self.assertEqual((sketch.parameters["center_x"], sketch.parameters["center_y"]), (0.0, 0.0))
        self.assertEqual(sketch.constraints[0]["kind"], "coincident_origin")
        with self.assertRaises(ValueError):
            doc.add_origin_constraint(sketch.id)
        self.assertTrue(doc.undo())
        restored = doc.get_feature(sketch.id)
        self.assertEqual(restored.constraints, [])
        self.assertEqual((restored.parameters["center_x"], restored.parameters["center_y"]), (12.0, -7.0))
        self.assertTrue(doc.redo())
        self.assertEqual(doc.get_feature(sketch.id).constraints[0]["id"], constraint["id"])

    def test_origin_constraint_rejects_non_sketch_feature(self):
        doc = Document("Invalid origin constraint")
        box = doc.add_box(2, 2, 2)
        with self.assertRaises(ValueError):
            doc.add_origin_constraint(box.id)

    def test_constraints_persist_and_undo(self):
        doc = Document("Constraint persistence")
        sketch = doc.add_sketch_circle(5)
        constraint = doc.add_dimension_constraint(sketch.id, "radius", 7)
        self.assertEqual(sketch.parameters["x"], 7.0)
        self.assertTrue(doc.undo())
        self.assertEqual(doc.get_feature(sketch.id).constraints, [])
        self.assertTrue(doc.redo())
        self.assertEqual(doc.get_feature(sketch.id).constraints[0]["id"], constraint["id"])


    def test_solver_reapplies_parallel_and_perpendicular_line_relations(self):
        doc = Document("Line relation solver")
        reference = doc.add_sketch_line(0, 0, 0, 8)
        parallel = doc.add_sketch_line(2, 1, 8, 1)
        doc.add_line_relation_constraint(parallel.id, reference.id, "parallel")
        parallel.parameters["end_x"], parallel.parameters["end_y"] = 7.0, 3.0
        result = doc.solve_sketch_constraints(parallel.id)
        self.assertTrue(result["solved"])
        self.assertAlmostEqual(parallel.parameters["end_x"], 2.0, places=7)
        self.assertAlmostEqual(parallel.parameters["end_y"], 7.0, places=7)
        perpendicular = doc.add_sketch_line(3, 0, 9, 0)
        doc.add_line_relation_constraint(perpendicular.id, reference.id, "perpendicular")
        perpendicular.parameters["end_x"], perpendicular.parameters["end_y"] = 8.0, 4.0
        doc.solve_sketch_constraints(perpendicular.id)
        self.assertAlmostEqual(perpendicular.parameters["end_x"], 3.0, places=7)
        self.assertAlmostEqual(perpendicular.parameters["end_y"], -6.0, places=7)

    def test_solver_reapplies_circle_symmetric_and_equal_relations(self):
        doc = Document("Circle relation solver")
        reference = doc.add_sketch_circle(4, center_x=5, center_y=3)
        mirrored = doc.add_sketch_circle(2, center_x=-5, center_y=3)
        doc.add_symmetric_constraint(mirrored.id, reference.id, "vertical")
        mirrored.parameters.update({"center_x": 12.0, "center_y": -8.0, "x": 9.0})
        doc.solve_sketch_constraints(mirrored.id)
        self.assertEqual((mirrored.parameters["center_x"], mirrored.parameters["center_y"]), (-5.0, 3.0))
        self.assertEqual(mirrored.parameters["x"], 4.0)
        equal = doc.add_sketch_circle(2, center_x=1, center_y=1)
        doc.add_sketch_relation_constraint(equal.id, reference.id, "equal")
        equal.parameters["x"] = 11.0
        doc.solve_sketch_constraints(equal.id)
        self.assertEqual(equal.parameters["x"], 4.0)

    def test_solver_reapplies_concentric_and_tangent_circle_relations(self):
        doc = Document("Circle center solver")
        reference = doc.add_sketch_circle(3, center_x=4, center_y=2)
        concentric = doc.add_sketch_circle(1, center_x=4, center_y=2)
        doc.add_sketch_relation_constraint(concentric.id, reference.id, "concentric")
        concentric.parameters.update({"center_x": -7.0, "center_y": 9.0})
        doc.solve_sketch_constraints(concentric.id)
        self.assertEqual((concentric.parameters["center_x"], concentric.parameters["center_y"]), (4.0, 2.0))
        tangent = doc.add_sketch_circle(2, center_x=9, center_y=2)
        doc.add_sketch_relation_constraint(tangent.id, reference.id, "tangent")
        tangent.parameters.update({"center_x": 0.0, "center_y": 0.0})
        doc.solve_sketch_constraints(tangent.id)
        self.assertAlmostEqual(math.hypot(tangent.parameters["center_x"]-4.0,
                                           tangent.parameters["center_y"]-2.0), 5.0, places=7)


    def test_solver_reapplies_coincident_start_and_end_points(self):
        doc = Document("Coincident solver")
        reference = doc.add_sketch_line(10, 4, 14, 7)
        moving_start = doc.add_sketch_line(0, 0, 3, 4)
        doc.add_coincident_constraint(moving_start.id, "start", reference.id, "end")
        reference.parameters.update({"end_x": 20.0, "end_y": 12.0})
        doc.solve_sketch_constraints(moving_start.id)
        self.assertEqual((moving_start.parameters["start_x"], moving_start.parameters["start_y"]), (20.0, 12.0))
        self.assertEqual((moving_start.parameters["end_x"], moving_start.parameters["end_y"]), (3.0, 4.0))
        moving_end = doc.add_sketch_line(0, 0, 5, 0)
        doc.add_coincident_constraint(moving_end.id, "end", reference.id, "start")
        reference.parameters.update({"start_x": -3.0, "start_y": 8.0})
        doc.solve_sketch_constraints(moving_end.id)
        self.assertEqual((moving_end.parameters["end_x"], moving_end.parameters["end_y"]), (-3.0, 8.0))

    def test_solver_rejects_conflicting_coincident_and_length_constraints(self):
        doc = Document("Coincident conflict")
        reference = doc.add_sketch_line(0, 0, 10, 0)
        moving = doc.add_sketch_line(0, 0, 3, 0)
        doc.add_coincident_constraint(moving.id, "end", reference.id, "end")
        doc.add_line_length_constraint(moving.id, 4)
        with self.assertRaisesRegex(ValueError, "تعارض"):
            doc.solve_sketch_constraints(moving.id)


    def test_constraint_status_counts_origin_as_two_locked_dimensions(self):
        doc = Document("Origin degrees of freedom")
        rectangle = doc.add_sketch_rectangle(20, 10)
        doc.add_dimension_constraint(rectangle.id, "width", 20)
        doc.add_dimension_constraint(rectangle.id, "height", 10)
        doc.add_origin_constraint(rectangle.id)
        status = doc.sketch_constraint_status(rectangle.id)
        self.assertEqual(status["constrained"], 4)
        self.assertEqual(status["remaining"], 1)
        self.assertTrue(status["under_constrained"])
        doc.add_dimension_constraint(rectangle.id, "elevation", 0)
        self.assertTrue(doc.sketch_constraint_status(rectangle.id)["fully_constrained"])

        circle = doc.add_sketch_circle(5)
        doc.add_dimension_constraint(circle.id, "radius", 5)
        doc.add_origin_constraint(circle.id)
        self.assertEqual(doc.sketch_constraint_status(circle.id)["remaining"], 1)
        doc.add_dimension_constraint(circle.id, "elevation", 0)
        self.assertTrue(doc.sketch_constraint_status(circle.id)["fully_constrained"])


    def test_solver_reapplies_equal_line_length_without_changing_direction(self):
        doc = Document("Equal line solver")
        reference = doc.add_sketch_line(0, 0, 0, 8)
        equal = doc.add_sketch_line(2, 1, 8, 1)
        doc.add_sketch_relation_constraint(equal.id, reference.id, "equal")
        self.assertAlmostEqual(equal.parameters["end_x"], 10.0, places=7)
        self.assertAlmostEqual(equal.parameters["end_y"], 1.0, places=7)
        reference.parameters["end_y"] = 12.0
        equal.parameters["end_x"], equal.parameters["end_y"] = 4.0, 1.0
        result = doc.solve_sketch_constraints(equal.id)
        self.assertIn("equal", result["applied_dimensions"])
        self.assertAlmostEqual(math.hypot(
            equal.parameters["end_x"]-equal.parameters["start_x"],
            equal.parameters["end_y"]-equal.parameters["start_y"]), 12.0, places=7)
        self.assertAlmostEqual(equal.parameters["end_x"], 14.0, places=7)
        self.assertAlmostEqual(equal.parameters["end_y"], 1.0, places=7)
        self.assertTrue(doc.undo())
        self.assertEqual((equal.parameters["end_x"], equal.parameters["end_y"]), (4.0, 1.0))
        self.assertTrue(doc.redo())
        self.assertAlmostEqual(equal.parameters["end_x"], 14.0, places=7)

    def test_solver_rejects_conflicting_equal_line_and_length_constraints(self):
        doc = Document("Equal line conflict")
        reference = doc.add_sketch_line(0, 0, 0, 8)
        equal = doc.add_sketch_line(2, 1, 8, 1)
        doc.add_sketch_relation_constraint(equal.id, reference.id, "equal")
        doc.add_line_length_constraint(equal.id, 5)
        with self.assertRaisesRegex(ValueError, "تعارض"):
            doc.solve_sketch_constraints(equal.id)


    def test_solver_combines_equal_length_with_parallel_relation_after_target_changes(self):
        doc = Document("Combined line relations")
        reference = doc.add_sketch_line(0, 0, 4, 0)
        moving = doc.add_sketch_line(2, 1, 2, 6)
        doc.add_line_relation_constraint(moving.id, reference.id, "parallel")
        doc.add_sketch_relation_constraint(moving.id, reference.id, "equal")
        reference.parameters.update({"end_x": 0.0, "end_y": 9.0})
        moving.parameters.update({"end_x": 7.0, "end_y": 2.0})
        result = doc.solve_sketch_constraints(moving.id)
        self.assertIn("parallel", result["applied_dimensions"])
        self.assertIn("equal", result["applied_dimensions"])
        self.assertAlmostEqual(moving.parameters["end_x"], 2.0, places=7)
        self.assertAlmostEqual(moving.parameters["end_y"], 10.0, places=7)
        self.assertAlmostEqual(math.hypot(
            moving.parameters["end_x"]-moving.parameters["start_x"],
            moving.parameters["end_y"]-moving.parameters["start_y"]), 9.0, places=7)

    def test_solver_rejects_conflicting_parallel_and_perpendicular_relations_without_mutation(self):
        doc = Document("Conflicting line directions")
        horizontal = doc.add_sketch_line(0, 0, 8, 0)
        moving = doc.add_sketch_line(2, 2, 5, 6)
        doc.add_line_relation_constraint(moving.id, horizontal.id, "parallel")
        doc.add_line_relation_constraint(moving.id, horizontal.id, "perpendicular")
        before = dict(moving.parameters)
        with self.assertRaisesRegex(ValueError, "تعارض"):
            doc.solve_sketch_constraints(moving.id)
        self.assertEqual(moving.parameters, before)


    def test_internal_tangent_circle_relation_reapplies_and_supports_undo_redo(self):
        doc = Document("Internal tangent solver")
        outer = doc.add_sketch_circle(5, center_x=0, center_y=0)
        inner = doc.add_sketch_circle(2, center_x=9, center_y=0)
        inner_id, outer_id = inner.id, outer.id
        constraint = doc.add_sketch_relation_constraint(inner_id, outer_id, "internal_tangent")
        self.assertEqual(constraint["kind"], "internal_tangent")
        inner, outer = doc.get_feature(inner_id), doc.get_feature(outer_id)
        self.assertAlmostEqual(math.hypot(
            inner.parameters["center_x"]-outer.parameters["center_x"],
            inner.parameters["center_y"]-outer.parameters["center_y"]), 3.0, places=7)
        self.assertTrue(doc.undo())
        inner = doc.get_feature(inner_id)
        self.assertEqual((inner.parameters["center_x"], inner.parameters["center_y"]), (9.0, 0.0))
        self.assertTrue(doc.redo())
        inner, outer = doc.get_feature(inner_id), doc.get_feature(outer_id)
        outer.parameters.update({"center_x": 1.0, "center_y": 2.0, "x": 6.0})
        inner.parameters.update({"center_x": 30.0, "center_y": 30.0})
        doc.solve_sketch_constraints(inner_id)
        inner, outer = doc.get_feature(inner_id), doc.get_feature(outer_id)
        self.assertAlmostEqual(math.hypot(
            inner.parameters["center_x"]-outer.parameters["center_x"],
            inner.parameters["center_y"]-outer.parameters["center_y"]), 4.0, places=7)

    def test_internal_tangent_rejects_equal_radii_without_mutation(self):
        doc = Document("Degenerate internal tangent")
        first = doc.add_sketch_circle(4, center_x=8, center_y=3)
        second = doc.add_sketch_circle(4, center_x=0, center_y=0)
        before = dict(first.parameters)
        with self.assertRaisesRegex(ValueError, "هم‌شعاع"):
            doc.add_sketch_relation_constraint(first.id, second.id, "internal_tangent")
        self.assertEqual(first.parameters, before)

    def test_symmetric_rectangle_constraint_reapplies_on_both_axes(self):
        for axis, expected_center in (("vertical", (-6.0, 4.0)),
                                      ("horizontal", (6.0, -4.0))):
            with self.subTest(axis=axis):
                doc = Document("Symmetric rectangle solver")
                reference = doc.add_sketch_rectangle(20, 8, center_x=6, center_y=4)
                moving = doc.add_sketch_rectangle(5, 3, center_x=0, center_y=0)
                constraint = doc.add_symmetric_constraint(moving.id, reference.id, axis)
                self.assertEqual(constraint["axis"], axis)
                self.assertEqual((moving.parameters["center_x"], moving.parameters["center_y"]),
                                 expected_center)
                self.assertEqual((moving.parameters["x"], moving.parameters["y"]), (20.0, 8.0))
                reference.parameters.update({"center_x": 9.0, "center_y": -2.0,
                                             "x": 24.0, "y": 12.0})
                moving.parameters.update({"center_x": 30.0, "center_y": 30.0,
                                          "x": 2.0, "y": 2.0})
                result = doc.solve_sketch_constraints(moving.id)
                self.assertIn("symmetric", result["applied_dimensions"])
                expected = (-9.0, -2.0) if axis == "vertical" else (9.0, 2.0)
                self.assertEqual((moving.parameters["center_x"], moving.parameters["center_y"]),
                                 expected)
                self.assertEqual((moving.parameters["x"], moving.parameters["y"]), (24.0, 12.0))

    def test_symmetric_rectangle_rejects_conflicting_dimensions_without_mutation(self):
        doc = Document("Symmetric rectangle conflict")
        reference = doc.add_sketch_rectangle(20, 8, center_x=5, center_y=2)
        moving = doc.add_sketch_rectangle(10, 4, center_x=-5, center_y=2)
        doc.add_dimension_constraint(moving.id, "width", 10)
        before = dict(moving.parameters)
        with self.assertRaisesRegex(ValueError, "تعارض"):
            doc.add_symmetric_constraint(moving.id, reference.id, "vertical")
        self.assertEqual(moving.parameters, before)
        self.assertFalse(any(item.get("kind") == "symmetric" for item in moving.constraints))

    def test_symmetric_rectangle_propagates_to_dependent_pad(self):
        doc = Document("Symmetric rectangle Pad propagation")
        reference = doc.add_sketch_rectangle(20, 8, center_x=5, center_y=2)
        moving = doc.add_sketch_rectangle(10, 4, center_x=-5, center_y=2)
        pad = doc.add_extrude(moving.id, 6)
        doc.add_symmetric_constraint(moving.id, reference.id, "vertical")
        self.assertEqual(pad.profile, moving.profile)
        reference.parameters.update({"center_x": 7.0, "x": 26.0, "y": 10.0})
        doc.solve_sketch_constraints(moving.id)
        self.assertEqual((moving.parameters["center_x"], moving.parameters["x"],
                          moving.parameters["y"]), (-7.0, 26.0, 10.0))
        self.assertEqual(pad.profile, moving.profile)

    def test_symmetric_line_constraint_reapplies_on_both_axes_and_undo_redo(self):
        for axis, expected in (("vertical", (-2.0, 3.0, -8.0, 7.0)), ("horizontal", (2.0, -3.0, 8.0, -7.0))):
            with self.subTest(axis=axis):
                doc = Document("Symmetric line solver")
                reference = doc.add_sketch_line(2, 3, 8, 7)
                moving = doc.add_sketch_line(0, 0, 1, 1)
                moving_id = moving.id
                constraint = doc.add_symmetric_constraint(moving_id, reference.id, axis)
                self.assertEqual((moving.parameters["start_x"], moving.parameters["start_y"], moving.parameters["end_x"], moving.parameters["end_y"]), expected)
                self.assertTrue(doc.undo())
                self.assertFalse(doc.get_feature(moving_id).constraints)
                self.assertTrue(doc.redo())
                restored = doc.get_feature(moving_id)
                restored.parameters.update({"start_x": 50.0, "start_y": 60.0, "end_x": 70.0, "end_y": 80.0})
                result = doc.solve_sketch_constraints(moving_id)
                self.assertIn("symmetric", result["applied_dimensions"])
                self.assertEqual((restored.parameters["start_x"], restored.parameters["start_y"], restored.parameters["end_x"], restored.parameters["end_y"]), expected)
                self.assertEqual(restored.constraints[0]["id"], constraint["id"])

    def test_symmetric_line_rejects_conflicting_dimension_and_plane_without_mutation(self):
        doc = Document("Symmetric line validation")
        reference = doc.add_sketch_line(0, 0, 4, 0)
        moving = doc.add_sketch_line(0, 2, 4, 2)
        doc.add_line_length_constraint(moving.id, 5)
        before = dict(moving.parameters)
        with self.assertRaisesRegex(ValueError, "تعارض"): doc.add_symmetric_constraint(moving.id, reference.id, "vertical")
        self.assertEqual(moving.parameters, before)
        other_plane = doc.add_sketch_line(0, 0, 4, 0, plane="XZ")
        with self.assertRaisesRegex(ValueError, "یک صفحه"): doc.add_symmetric_constraint(moving.id, other_plane.id, "vertical")
        self.assertEqual(moving.parameters, before)

    def test_line_solver_rejects_unknown_and_invalid_persisted_constraints(self):
        cases = (
            ({"kind": "unknown_relation"}, "نوع قید"),
            ({"kind": "length", "value": float("nan")}, "طول خط"),
            ({"kind": "length", "value": 0.0}, "طول خط"),
            ({"kind": "angle", "value_degrees": float("inf")}, "زاویه خط"),
            ({"kind": "angle", "value_degrees": 361.0}, "زاویه خط"),
        )
        for constraint, message in cases:
            with self.subTest(constraint=constraint):
                doc = Document("Persisted constraint validation")
                line = doc.add_sketch_line(0, 0, 4, 3)
                line.constraints.append({"id": "invalid", **constraint})
                before = dict(line.parameters)
                with self.assertRaisesRegex(ValueError, message):
                    doc.solve_sketch_constraints(line.id)
                self.assertEqual(line.parameters, before)

    def test_symmetric_line_solver_rejects_unsupported_relation_without_mutation(self):
        doc = Document("Symmetric line relation conflict")
        reference = doc.add_sketch_line(0, 0, 4, 0)
        moving = doc.add_sketch_line(0, 2, 4, 2)
        doc.add_symmetric_constraint(moving.id, reference.id, "vertical")
        moving.constraints.append({"id": "manual-conflict", "kind": "parallel", "target_id": reference.id})
        before = dict(moving.parameters)
        with self.assertRaisesRegex(ValueError, "رابطه‌ای"): doc.solve_sketch_constraints(moving.id)
        self.assertEqual(moving.parameters, before)

if __name__ == "__main__": unittest.main()
