import unittest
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

if __name__ == "__main__": unittest.main()
