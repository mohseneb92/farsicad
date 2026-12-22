import tempfile
import unittest
from pathlib import Path

from farsicad.kernel import OpenCascadeKernel, PreviewMeshKernel, create_kernel
from farsicad.model import Document


class KernelAdapterTests(unittest.TestCase):
    def test_default_backend_uses_occt(self):
        kernel = create_kernel()
        self.assertIsInstance(kernel, OpenCascadeKernel)
        self.assertTrue(kernel.capabilities.exact_brep)

    def test_exact_box_and_extrusion(self):
        kernel = OpenCascadeKernel()
        kernel.create_box(10, 20, 30)
        self.assertEqual(len(kernel.shapes), 1)
        self.assertFalse(kernel.shapes[-1].IsNull())

        profile = [(-2, -3), (2, -3), (2, 3), (-2, 3)]
        kernel.extrude_profile(profile, 8)
        self.assertEqual(len(kernel.shapes), 2)
        self.assertFalse(kernel.shapes[-1].IsNull())

    def test_step_export_from_parametric_document(self):
        doc = Document("STEP export test")
        sketch = doc.add_sketch_rectangle(40, 20)
        doc.add_extrude(sketch.id, 15)
        kernel = OpenCascadeKernel()
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "part.step"
            result = kernel.export_step(doc, target)
            self.assertEqual(result, str(target))
            self.assertTrue(target.is_file())
            self.assertGreater(target.stat().st_size, 100)
            self.assertIn("ISO-10303-21", target.read_text(errors="ignore"))

    def test_boolean_pocket_rebuilds_final_solid(self):
        doc = Document("Pocket boolean test")
        base_sketch = doc.add_sketch_rectangle(40, 30)
        pad = doc.add_extrude(base_sketch.id, 20)
        pocket_sketch = doc.add_sketch_rectangle(10, 8)
        pocket = doc.add_pocket(pocket_sketch.id, 6)
        kernel = OpenCascadeKernel()
        final_shapes = kernel.rebuild_document(doc)
        self.assertEqual(len(final_shapes), 1)
        self.assertFalse(final_shapes[0].IsNull())
        self.assertTrue(kernel._Analyzer(final_shapes[0]).IsValid())

    def test_preview_backend_rejects_step_export(self):
        with self.assertRaises(RuntimeError):
            PreviewMeshKernel().export_step(Document(), "unused.step")

    def test_preview_backend_remains_available(self):
        kernel = PreviewMeshKernel()
        vertices, faces = kernel.create_box(10, 20, 30)
        self.assertEqual((len(vertices), len(faces)), (8, 6))


if __name__ == "__main__":
    unittest.main()
