import unittest
from farsicad.model import Document

class SketchWorkstreamTests(unittest.TestCase):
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

    def test_sketch_rejects_nonpositive_dimensions_and_unknown_plane(self):
        doc = Document("Sketch validation")
        with self.assertRaises(ValueError): doc.add_sketch_rectangle(0, 10)
        with self.assertRaises(ValueError): doc.add_sketch_circle(-1)
        with self.assertRaises(ValueError): doc.add_sketch_rectangle(10, 10, plane="AB")

if __name__ == "__main__": unittest.main()
