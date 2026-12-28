import unittest
from farsicad.kernel import OpenCascadeKernel
from farsicad.model import Document

class ThreeDFeatureWorkstreamTests(unittest.TestCase):
    def test_revolve_rebuilds_as_valid_exact_solid(self):
        doc = Document("Revolve workstream")
        sketch = doc.add_sketch_rectangle(20, 30)
        doc.add_revolve(sketch.id)
        kernel = OpenCascadeKernel()
        shapes = kernel.rebuild_document(doc)
        self.assertEqual(len(shapes), 1)
        report = kernel.validate_shape(shapes[0])
        self.assertTrue(report["is_valid"])
        self.assertEqual(report["solid_count"], 1)

    def test_linear_pattern_supports_each_principal_axis(self):
        for axis in ("X", "Y", "Z"):
            with self.subTest(axis=axis):
                doc = Document("Axis pattern")
                box = doc.add_box(4, 4, 4)
                doc.add_linear_pattern(3, 10, target_id=box.id, axis=axis)
                kernel = OpenCascadeKernel()
                shapes = kernel.rebuild_document(doc)
                report = kernel.validate_shape(shapes[0])
                self.assertTrue(report["is_valid"])
                self.assertEqual(report["solid_count"], 3)
                self.assertAlmostEqual(report["volume"], 192.0, places=5)
                expected_size = {"X": (24.0, 4.0, 4.0),
                                 "Y": (4.0, 24.0, 4.0),
                                 "Z": (4.0, 4.0, 24.0)}[axis]
                for actual, expected in zip(report["bounding_box"]["size"], expected_size):
                    self.assertAlmostEqual(actual, expected, places=5)

    def test_linear_pattern_rejects_unknown_axis(self):
        doc = Document("Invalid axis")
        box = doc.add_box(4, 4, 4)
        with self.assertRaises(ValueError):
            doc.add_linear_pattern(2, 10, target_id=box.id, axis="A")

    def test_loft_rebuilds_between_multiple_sections(self):
        doc = Document("Loft workstream")
        lower = doc.add_sketch_rectangle(30, 20, elevation=0)
        middle = doc.add_sketch_rectangle(24, 16, elevation=15)
        upper = doc.add_sketch_rectangle(12, 8, elevation=30)
        doc.add_loft([upper.id, lower.id, middle.id])
        kernel = OpenCascadeKernel()
        shapes = kernel.rebuild_document(doc)
        self.assertEqual(len(shapes), 1)
        self.assertTrue(kernel.validate_shape(shapes[0])["is_valid"])

if __name__ == "__main__": unittest.main()
