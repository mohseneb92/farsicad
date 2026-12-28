import unittest

from farsicad.materials import MATERIALS, get_material, list_materials
from farsicad.kernel import OpenCascadeKernel


class MaterialPresetTests(unittest.TestCase):
    def test_material_presets_have_valid_positive_densities(self):
        presets = list_materials()
        self.assertEqual(len(presets), 9)
        self.assertEqual(len({item.key for item in presets}), len(presets))
        self.assertTrue(all(item.density_kg_m3 > 0 for item in presets))
        self.assertEqual(get_material(" STEEL ").density_kg_m3, 7850.0)
        self.assertEqual(get_material("aluminum").name, "آلومینیوم")

    def test_material_registry_is_read_only(self):
        with self.assertRaises(TypeError):
            MATERIALS["lead"] = get_material("steel")

    def test_unknown_material_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "تعریف نشده"):
            get_material("unobtainium")

    def test_mass_properties_accepts_material_preset(self):
        kernel = OpenCascadeKernel()
        shape = kernel._MakeBox(10.0, 20.0, 30.0).Shape()
        report = kernel.mass_properties(shape, material="steel")
        self.assertAlmostEqual(report["mass_kg"], 0.0471, places=9)
        self.assertEqual(report["material"], "فولاد کربنی")
        self.assertEqual(report["density_kg_m3"], 7850.0)

    def test_mass_properties_rejects_density_and_material_together(self):
        kernel = OpenCascadeKernel()
        shape = kernel._MakeBox(1.0, 1.0, 1.0).Shape()
        with self.assertRaisesRegex(ValueError, "هم‌زمان"):
            kernel.mass_properties(shape, density_kg_m3=7850.0, material="steel")


if __name__ == "__main__":
    unittest.main()
