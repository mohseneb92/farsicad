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


    def test_assembly_mass_properties_aggregates_different_materials(self):
        kernel = OpenCascadeKernel()
        steel = kernel._MakeBox(10.0, 10.0, 10.0).Shape()
        aluminum = kernel._MakeBox(10.0, 10.0, 10.0).Shape()
        from OCP.TopLoc import TopLoc_Location
        from OCP.gp import gp_Trsf, gp_Vec
        transform = gp_Trsf()
        transform.SetTranslation(gp_Vec(20.0, 0.0, 0.0))
        aluminum.Move(TopLoc_Location(transform))
        report = kernel.assembly_mass_properties([
            {"shape": steel, "material": "steel"},
            {"shape": aluminum, "material": "aluminum"},
        ])
        self.assertEqual(report["body_count"], 2)
        self.assertAlmostEqual(report["volume_mm3"], 2000.0, places=6)
        self.assertAlmostEqual(report["mass_kg"], 0.01055, places=9)
        self.assertAlmostEqual(report["center_of_mass_mm"][0], 10.1184834, places=5)
        self.assertEqual(report["bodies"][0]["material"], "فولاد کربنی")
        self.assertEqual(report["bodies"][1]["material"], "آلومینیوم")

    def test_assembly_without_all_densities_reports_volume_centroid_only(self):
        kernel = OpenCascadeKernel()
        first = kernel._MakeBox(10.0, 10.0, 10.0).Shape()
        second = kernel._MakeBox(10.0, 10.0, 10.0).Shape()
        report = kernel.assembly_mass_properties([
            {"shape": first, "material": "steel"},
            {"shape": second},
        ])
        self.assertIn("center_of_volume_mm", report)
        self.assertNotIn("center_of_mass_mm", report)
        self.assertNotIn("mass_kg", report)

    def test_assembly_rejects_empty_or_conflicting_body_specs(self):
        kernel = OpenCascadeKernel()
        shape = kernel._MakeBox(1.0, 1.0, 1.0).Shape()
        with self.assertRaisesRegex(ValueError, "نباید خالی باشد"):
            kernel.assembly_mass_properties([])
        with self.assertRaisesRegex(ValueError, "فقط ماده یا چگالی"):
            kernel.assembly_mass_properties([{"shape": shape, "material": "steel", "density_kg_m3": 1.0}])



if __name__ == "__main__":
    unittest.main()
