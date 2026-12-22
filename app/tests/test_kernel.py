import unittest

from farsicad.kernel import OpenCascadeKernel, PreviewMeshKernel, create_kernel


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

    def test_preview_backend_remains_available(self):
        kernel = PreviewMeshKernel()
        vertices, faces = kernel.create_box(10, 20, 30)
        self.assertEqual((len(vertices), len(faces)), (8, 6))


if __name__ == "__main__":
    unittest.main()
