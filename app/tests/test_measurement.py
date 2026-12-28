import math
import unittest

from farsicad.kernel import OpenCascadeKernel
from farsicad.measurement import (
    measure_center_distance,
    measure_edge,
    measure_edge_angle,
    measure_face,
)


class ExactMeasurementTests(unittest.TestCase):
    def setUp(self):
        self.kernel = OpenCascadeKernel()
        self.shape = self.kernel._MakeBox(10.0, 20.0, 30.0).Shape()
        self.edges = self.kernel.topology_catalog(self.shape, "edge")
        self.faces = self.kernel.topology_catalog(self.shape, "face")

    def test_edge_length_uses_exact_occt_linear_properties(self):
        report = measure_edge(self.kernel, self.shape, self.edges[0]["reference"])
        self.assertEqual(report["kind"], "edge_length")
        self.assertIn(report["value"], (10.0, 20.0, 30.0))
        self.assertEqual(report["unit"], "mm")

    def test_face_area_uses_exact_occt_surface_properties(self):
        report = measure_face(self.kernel, self.shape, self.faces[0]["reference"])
        self.assertIn(report["value"], (200.0, 300.0, 600.0))
        self.assertEqual(report["unit"], "mm^2")

    def test_center_distance_is_three_dimensional(self):
        first, second = self.edges[0], self.edges[1]
        report = measure_center_distance(
            self.kernel, self.shape, first["reference"], second["reference"])
        expected = math.dist(first["center"], second["center"])
        self.assertAlmostEqual(report["value"], expected, places=6)
        self.assertEqual(report["unit"], "mm")

    def test_edge_angle_is_clamped_and_orientation_independent(self):
        perpendicular = next(
            item for item in self.edges
            if abs(measure_edge_angle(
                self.kernel, self.shape, self.edges[0]["reference"],
                item["reference"])["value"] - 90.0) < 1.0e-6
        )
        report = measure_edge_angle(
            self.kernel, self.shape, self.edges[0]["reference"],
            perpendicular["reference"])
        self.assertAlmostEqual(report["value"], 90.0, places=6)
        self.assertEqual(report["unit"], "deg")

    def test_measurements_reject_stale_or_invalid_references(self):
        with self.assertRaisesRegex(ValueError, "وجود ندارد"):
            measure_edge(self.kernel, self.shape, "stale-reference")
        with self.assertRaisesRegex(ValueError, "edge یا face"):
            measure_center_distance(
                self.kernel, self.shape, self.edges[0]["reference"],
                self.edges[1]["reference"], kind="vertex")

    def test_same_reference_distance_is_zero(self):
        reference = self.edges[0]["reference"]
        report = measure_center_distance(
            self.kernel, self.shape, reference, reference)
        self.assertEqual(report["value"], 0.0)


if __name__ == "__main__":
    unittest.main()
