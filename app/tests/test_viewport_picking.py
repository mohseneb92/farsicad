import unittest

from farsicad.viewport_picking import (
    pick_edge_hit, pick_face_hit, point_segment_distance, triangle_hit_depth,
    resolve_topology_target,
)


class ViewportPickingTests(unittest.TestCase):
    def test_point_segment_distance_and_projection(self):
        distance, parameter = point_segment_distance((5, 3), (0, 0, 1), (10, 0, 3))
        self.assertAlmostEqual(distance, 3.0)
        self.assertAlmostEqual(parameter, 0.5)

    def test_degenerate_segment_distance(self):
        distance, parameter = point_segment_distance((3, 4), (0, 0, 2), (0, 0, 2))
        self.assertEqual(distance, 5.0)
        self.assertEqual(parameter, 0.0)

    def test_edge_hit_uses_curve_segments_and_tolerance(self):
        candidates = [
            ("edge-a", [(0, 0, 1), (10, 0, 1), (20, 0, 1)]),
            ("edge-b", [(0, 12, 2), (20, 12, 2)]),
        ]
        self.assertEqual(pick_edge_hit(candidates, (8, 2), 3), "edge-a")
        self.assertIsNone(pick_edge_hit(candidates, (8, 5), 3))

    def test_edge_hit_prefers_nearer_segment_when_distances_tie(self):
        candidates = [
            ("behind", [(0, 0, 1), (10, 0, 1)]),
            ("front", [(0, 0, 5), (10, 0, 5)]),
        ]
        self.assertEqual(pick_edge_hit(candidates, (5, 0), 2), "front")

    def test_point_inside_triangle_interpolates_depth(self):
        triangle = ((0, 0, 1), (10, 0, 3), (0, 10, 5))
        # Barycentric weights at (2, 2) are 0.6, 0.2, 0.2.
        self.assertAlmostEqual(triangle_hit_depth((2, 2), triangle), 2.2)
        self.assertIsNone(triangle_hit_depth((12, 12), triangle))

    def test_edge_pick_rejects_edge_hidden_behind_face(self):
        rear_edge = ("rear-edge", [(2, 2, 1), (8, 2, 1)])
        front_face = ("front-face", [((0, 0, 5), (10, 0, 5), (0, 10, 5))])
        self.assertIsNone(pick_edge_hit(
            [rear_edge], (5, 2), tolerance=2, occluders=[front_face]))

    def test_edge_pick_keeps_edge_in_front_of_face(self):
        front_edge = ("front-edge", [(2, 2, 6), (8, 2, 6)])
        rear_face = ("rear-face", [((0, 0, 3), (10, 0, 3), (0, 10, 3))])
        self.assertEqual(pick_edge_hit(
            [front_edge], (5, 2), tolerance=2, occluders=[rear_face]),
            "front-edge")

    def test_face_pick_resolves_occlusion_by_depth(self):
        back = ("back", [((0, 0, 1), (10, 0, 1), (0, 10, 1))])
        front = ("front", [((0, 0, 4), (10, 0, 4), (0, 10, 4))])
        self.assertEqual(pick_face_hit([back, front], (2, 2)), "front")

    def test_face_pick_rejects_cursor_outside_all_triangles(self):
        face = ("face", [((0, 0, 1), (10, 0, 1), (0, 10, 1))])
        self.assertIsNone(pick_face_hit([face], (20, 20)))


    def test_topology_references_are_qualified_by_body(self):
        from farsicad.viewport_picking import qualify_topology_reference

        self.assertEqual(
            qualify_topology_reference(0, "edge-abc"),
            "body:0:edge-abc",
        )
        self.assertNotEqual(
            qualify_topology_reference(0, "edge-abc"),
            qualify_topology_reference(1, "edge-abc"),
        )
        for body_index, reference in ((-1, "edge"), (True, "edge"),
                                      (0, ""), (0, None)):
            with self.assertRaises(ValueError):
                qualify_topology_reference(body_index, reference)

    def test_topology_target_resolves_face_and_edge_ownership(self):
        items = [
            {"reference": "body:0:face-a", "source_reference": "face-a",
             "target_feature_id": "step-1", "target_body_index": 0},
            {"reference": "body:0:face-b", "source_reference": "face-b",
             "target_feature_id": "step-1", "target_body_index": 0},
        ]
        target = resolve_topology_target(
            ["body:0:face-a", "body:0:face-b"], items, "سطح"
        )
        self.assertEqual(target, {
            "feature_id": "step-1", "body_index": 0,
            "references": ["face-a", "face-b"],
        })
        self.assertIsNone(resolve_topology_target([], items, "سطح"))

    def test_topology_target_rejects_stale_and_mixed_body_selection(self):
        items = [
            {"reference": "body:0:edge-a", "source_reference": "edge-a",
             "target_feature_id": "step-1", "target_body_index": 0},
            {"reference": "body:1:edge-b", "source_reference": "edge-b",
             "target_feature_id": "step-1", "target_body_index": 1},
        ]
        with self.assertRaisesRegex(ValueError, "دیگر در هندسه"):
            resolve_topology_target(["stale"], items, "لبه")
        with self.assertRaisesRegex(ValueError, "یک بدنه"):
            resolve_topology_target(
                ["body:0:edge-a", "body:1:edge-b"], items, "لبه"
            )

    def test_topology_target_rejects_missing_owner_metadata(self):
        items = [{"reference": "face", "source_reference": "face",
                  "target_feature_id": None, "target_body_index": 0}]
        with self.assertRaisesRegex(ValueError, "مالک بدنه"):
            resolve_topology_target(["face"], items, "سطح")
