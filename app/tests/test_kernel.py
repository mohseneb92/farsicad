import unittest

from farsicad.kernel import PreviewMeshKernel, create_kernel


class KernelAdapterTests(unittest.TestCase):
    def test_default_backend_is_lightweight_preview(self):
        kernel = create_kernel()
        self.assertIsInstance(kernel, PreviewMeshKernel)
        self.assertFalse(kernel.capabilities.exact_brep)
        self.assertTrue(kernel.capabilities.mesh_preview)

    def test_box_backend(self):
        vertices, faces = create_kernel().create_box(10, 20, 30)
        self.assertEqual(len(vertices), 8)
        self.assertEqual(len(faces), 6)

    def test_extrusion_backend(self):
        profile = [(-2, -3), (2, -3), (2, 3), (-2, 3)]
        vertices, faces = create_kernel().extrude_profile(profile, 8)
        self.assertEqual(len(vertices), 8)
        self.assertEqual(len(faces), 6)


if __name__ == "__main__":
    unittest.main()
