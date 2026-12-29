import tempfile
import unittest
import math
from pathlib import Path
from farsicad.model import Document, box_mesh, extrude_mesh

def square(w,h): return [(-w/2,-h/2),(w/2,-h/2),(w/2,h/2),(-w/2,h/2)]

class DocumentTests(unittest.TestCase):
    def test_imported_step_is_embedded_portably_and_participates_in_undo(self):
        import gzip
        import base64
        doc = Document("STEP document")
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "external.step"
            source.write_bytes(b"ISO-10303-21;\nEND-ISO-10303-21;")
            feature = doc.add_imported_step(source)
            self.assertEqual(feature.kind, "imported_step")
            payload = gzip.decompress(base64.b64decode(feature.parameters["compressed_data"]))
            self.assertEqual(payload, source.read_bytes())
            with tempfile.TemporaryDirectory() as saved_folder:
                target = Path(saved_folder) / "portable.fcd"
                doc.save(target)
                loaded = Document.load(target)
                restored = loaded.features[0]
                self.assertEqual(restored.parameters["file_name"], "external.step")
                self.assertEqual(
                    gzip.decompress(base64.b64decode(restored.parameters["compressed_data"])),
                    source.read_bytes(),
                )
            source.unlink()
            self.assertTrue(doc.undo())
            self.assertEqual(doc.features, [])
            self.assertTrue(doc.redo())
            self.assertEqual(doc.features[0].id, feature.id)

    def test_history_validation_accepts_valid_parametric_dependencies(self):
        doc = Document("Valid feature history")
        base = doc.add_box(20, 20, 20)
        sketch = doc.add_sketch_rectangle(5, 5)
        doc.add_extrude(sketch.id, 10, target_id=base.id)
        report = doc.validate_history()
        self.assertTrue(report["is_valid"])
        self.assertEqual(report["feature_count"], 3)
        self.assertEqual(report["issue_count"], 0)

    def test_history_validation_reports_duplicate_and_missing_references(self):
        doc = Document("Broken feature history")
        base = doc.add_box(20, 20, 20)
        sketch = doc.add_sketch_rectangle(5, 5)
        pad = doc.add_extrude(sketch.id, 10, target_id=base.id)
        pad.id = base.id
        pad.target_id = "missing-body"
        report = doc.validate_history()
        codes = [issue["code"] for issue in report["issues"]]
        self.assertFalse(report["is_valid"])
        self.assertIn("duplicate_id", codes)
        self.assertIn("missing_or_late_target", codes)

    def test_history_validation_detects_missing_sketch_hidden_target_and_bad_body_index(self):
        doc = Document("Invalid references")
        base = doc.add_box(20, 20, 20)
        base.visible = False
        sketch = doc.add_sketch_rectangle(5, 5)
        pad = doc.add_extrude(sketch.id, 5, target_id=base.id)
        pad.parameters["target_body_index"] = -1
        pad.source_id = "missing-sketch"
        report = doc.validate_history()
        codes = [issue["code"] for issue in report["issues"]]
        self.assertIn("hidden_target", codes)
        self.assertIn("invalid_body_index", codes)
        self.assertIn("missing_sketch", codes)

    def test_history_validation_rejects_non_finite_feature_parameters_and_profiles(self):
        doc = Document("Non-finite history")
        base = doc.add_box(20, 20, 20)
        base.parameters["x"] = float("nan")
        sketch = doc.add_sketch_rectangle(5, 5)
        sketch.parameters["center_x"] = float("inf")
        pad = doc.add_extrude(sketch.id, 5, target_id=base.id)
        pad.profile[0] = (float("-inf"), pad.profile[0][1])
        report = doc.validate_history()
        codes = [issue["code"] for issue in report["issues"]]
        self.assertFalse(report["is_valid"])
        self.assertGreaterEqual(codes.count("non_finite_parameter"), 3)

    def test_spline_interpolates_control_points_and_supports_undo_redo_and_translation(self):
        doc = Document("Spline")
        controls = [(0, 0), (10, 15), (20, -5), (30, 0)]
        spline = doc.add_sketch_spline(controls, plane="XZ", elevation=7)
        self.assertEqual(spline.kind, "sketch_spline")
        self.assertEqual(spline.profile[0], controls[0])
        self.assertEqual(spline.profile[-1], controls[-1])
        self.assertGreater(len(spline.profile), len(controls))
        self.assertTrue(all(math.isfinite(v) for p in spline.profile for v in p))
        doc.translate_sketch(spline.id, 4, -2)
        self.assertEqual(spline.profile[0], (4.0, -2.0))
        self.assertTrue(doc.undo())
        self.assertEqual(doc.get_feature(spline.id).profile[0], controls[0])
        self.assertTrue(doc.redo())
        self.assertEqual(doc.get_feature(spline.id).profile[0], (4.0, -2.0))
        with self.assertRaises(ValueError):
            doc.add_sketch_spline([(0, 0), (0, 0), (2, 2)])


    def test_trim_sketch_line_removes_clicked_interval_and_is_undoable(self):
        doc = Document("Trim")
        target = doc.add_sketch_line(0, 0, 20, 0)
        doc.add_sketch_line(5, -5, 5, 5)
        doc.add_sketch_line(15, -5, 15, 5)
        retained = doc.trim_sketch_line(target.id, 10, 0)
        self.assertEqual(len(retained), 2)
        pieces = [doc.get_feature(item) for item in retained]
        spans = sorted((min(f.parameters["start_x"], f.parameters["end_x"]),
                        max(f.parameters["start_x"], f.parameters["end_x"]))
                       for f in pieces)
        self.assertEqual(spans, [(0.0, 5.0), (15.0, 20.0)])
        self.assertTrue(doc.undo())
        restored = doc.get_feature(target.id)
        self.assertEqual((restored.parameters["start_x"], restored.parameters["end_x"]), (0.0, 20.0))
        self.assertTrue(doc.redo())
        self.assertEqual(len([f for f in doc.features if f.kind == "sketch_line"]), 4)

    def test_trim_sketch_line_rejects_non_coplanar_and_parallel_lines(self):
        doc = Document("Trim validation")
        target = doc.add_sketch_line(0, 0, 20, 0)
        doc.add_sketch_line(5, -5, 5, 5, plane="XZ")
        doc.add_sketch_line(0, 2, 20, 2)
        with self.assertRaises(ValueError):
            doc.trim_sketch_line(target.id, 10, 0)
        with self.assertRaises(ValueError):
            doc.trim_sketch_line(target.id, 10, 4)
        self.assertEqual((doc.get_feature(target.id).parameters["start_x"],
                          doc.get_feature(target.id).parameters["end_x"]), (0.0, 20.0))

    def test_trim_sketch_line_rejects_non_line_feature(self):
        doc = Document("Trim validation")
        circle = doc.add_sketch_circle(5)
        with self.assertRaises(ValueError):
            doc.trim_sketch_line(circle.id, 0, 0)

    def test_extend_sketch_line_to_target_and_undo(self):
        doc = Document("Extend")
        line = doc.add_sketch_line(0, 0, 10, 0)
        target = doc.add_sketch_line(15, -5, 15, 5)
        t = doc.extend_sketch_line(line.id, "end", target.id)
        self.assertAlmostEqual(t, 1.5)
        self.assertEqual(doc.get_feature(line.id).parameters["end_x"], 15.0)
        self.assertTrue(doc.undo())
        self.assertEqual(doc.get_feature(line.id).parameters["end_x"], 10.0)
        self.assertTrue(doc.redo())
        self.assertEqual(doc.get_feature(line.id).parameters["end_x"], 15.0)

    def test_extend_rejects_wrong_side_parallel_and_non_coplanar(self):
        doc = Document("Extend validation")
        line = doc.add_sketch_line(0, 0, 10, 0)
        wrong_side = doc.add_sketch_line(5, -2, 5, 2)
        parallel = doc.add_sketch_line(0, 4, 10, 4)
        other_plane = doc.add_sketch_line(15, -2, 15, 2, plane="XZ")
        with self.assertRaises(ValueError):
            doc.extend_sketch_line(line.id, "start", wrong_side.id)
        with self.assertRaises(ValueError):
            doc.extend_sketch_line(line.id, "end", parallel.id)
        with self.assertRaises(ValueError):
            doc.extend_sketch_line(line.id, "end", other_plane.id)

    def test_rotate_sketch_line_and_polyline_with_undo(self):
        doc = Document("Rotate")
        line = doc.add_sketch_line(1, 0, 2, 0)
        doc.rotate_sketch(line.id, 90)
        self.assertAlmostEqual(doc.get_feature(line.id).parameters["start_x"], 0.0, places=8)
        self.assertAlmostEqual(doc.get_feature(line.id).parameters["start_y"], 1.0, places=8)
        self.assertTrue(doc.undo())
        self.assertEqual(doc.get_feature(line.id).parameters["start_x"], 1.0)
        self.assertTrue(doc.redo())
        self.assertAlmostEqual(doc.get_feature(line.id).parameters["start_y"], 1.0, places=8)
        polyline = doc.add_sketch_polyline([(0, 0), (1, 0), (1, 1)])
        doc.rotate_sketch(polyline.id, 90)
        self.assertAlmostEqual(doc.get_feature(polyline.id).parameters["points"][1][1], 1.0, places=8)

    def test_rotate_rectangle_preserves_rotated_profile_for_pad_and_move(self):
        doc = Document("Rotate rectangle")
        rectangle = doc.add_sketch_rectangle(20, 10, center_x=10, center_y=5)
        doc.rotate_sketch(rectangle.id, 90, 10, 5)
        rotated = doc.get_feature(rectangle.id)
        self.assertAlmostEqual(rotated.profile[0][0], 15.0, places=7)
        self.assertAlmostEqual(rotated.profile[0][1], -5.0, places=7)
        pad = doc.add_extrude(rectangle.id, 5)
        self.assertEqual(pad.profile, rotated.profile)
        doc.translate_sketch(rectangle.id, 3, 4)
        self.assertAlmostEqual(doc.get_feature(rectangle.id).profile[0][0], 18.0, places=7)
        self.assertAlmostEqual(doc.get_feature(pad.id).profile[0][0], 18.0, places=7)

    def test_rotate_arc_updates_angle_parameters_and_profile(self):
        doc = Document("Rotate arc")
        arc = doc.add_sketch_arc(0, 0, 10, 0, 90)
        before = list(arc.profile)
        doc.rotate_sketch(arc.id, 90)
        rotated = doc.get_feature(arc.id)
        self.assertEqual(rotated.parameters["start_angle_degrees"], 90.0)
        self.assertEqual(rotated.parameters["end_angle_degrees"], 180.0)
        self.assertAlmostEqual(rotated.profile[0][0], 0.0, places=7)
        self.assertAlmostEqual(rotated.profile[0][1], 10.0, places=7)
        self.assertNotEqual(rotated.profile, before)

    def test_duplicate_sketch_is_independent_and_undoable(self):
        doc = Document("Duplicate")
        source = doc.add_sketch_rectangle(20, 10)
        clone = doc.duplicate_sketch(source.id, 30, -5)
        self.assertNotEqual(source.id, clone.id)
        self.assertEqual(clone.kind, source.kind)
        self.assertEqual(clone.parameters["center_x"], 30.0)
        self.assertEqual(clone.parameters["center_y"], -5.0)
        self.assertEqual(source.parameters["center_x"], 0.0)
        clone.parameters["x"] = 99
        self.assertEqual(source.parameters["x"], 20.0)
        self.assertTrue(doc.undo())
        with self.assertRaises(KeyError):
            doc.get_feature(clone.id)

    def test_add_undo_redo(self):
        doc=Document(); doc.add_box(10,20,30)
        self.assertEqual(len(doc.features),1); self.assertTrue(doc.undo()); self.assertEqual(len(doc.features),0)
        self.assertTrue(doc.redo()); self.assertEqual(doc.features[0].parameters["z"],30)
    def test_update_undo(self):
        doc=Document(); f=doc.add_box(10,10,10); doc.update_feature(f.id,{"x":20,"y":10,"z":10})
        self.assertEqual(doc.features[0].parameters["x"],20); doc.undo(); self.assertEqual(doc.features[0].parameters["x"],10)
    def test_save_load(self):
        doc=Document("آزمایش"); s=doc.add_sketch_rectangle(12,13); doc.add_extrude(s.id,14)
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"part.fcd"; doc.save(p); loaded=Document.load(p)
            self.assertEqual(loaded.name,"آزمایش"); self.assertEqual(loaded.features[1].parameters["z"],14)
            self.assertEqual(loaded.features[1].profile,square(12,13))
    def test_mesh_topology(self):
        vertices,faces=box_mesh(1,2,3); self.assertEqual((len(vertices),len(faces)),(8,6))
        vertices,faces=extrude_mesh(square(4,6),10); self.assertEqual((len(vertices),len(faces)),(8,6))
    def test_pocket_history_and_persistence(self):
        doc = Document()
        base_sketch = doc.add_sketch_rectangle(40, 30)
        pad = doc.add_extrude(base_sketch.id, 20)
        cut_sketch = doc.add_sketch_rectangle(10, 8)
        pocket = doc.add_pocket(cut_sketch.id, 6)
        self.assertEqual(pocket.kind, "pocket")
        self.assertEqual(pocket.target_id, pad.id)
        self.assertEqual(pocket.parameters["base_top_z"], 20.0)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "pocket.fcd"
            doc.save(path)
            loaded = Document.load(path)
            self.assertEqual(loaded.features[-1].target_id, pad.id)


    def test_circle_hole_history_and_persistence(self):
        doc = Document()
        base_sketch = doc.add_sketch_rectangle(40, 30)
        pad = doc.add_extrude(base_sketch.id, 20)
        circle = doc.add_sketch_circle(3.5, 12.0, -7.0)
        hole = doc.add_hole(circle.id, 12)
        self.assertEqual(hole.kind, "hole")
        self.assertEqual(hole.target_id, pad.id)
        self.assertEqual(hole.parameters["x"], 3.5)
        self.assertEqual(hole.parameters["center_x"], 12.0)
        self.assertEqual(hole.parameters["center_y"], -7.0)
        self.assertEqual(hole.parameters["base_top_z"], 20.0)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "hole.fcd"
            doc.save(path)
            loaded = Document.load(path)
            self.assertEqual(loaded.features[-2].kind, "sketch_circle")
            self.assertEqual(loaded.features[-1].target_id, pad.id)
            self.assertEqual(loaded.features[-1].parameters["x"], 3.5)

    def test_revolve_feature_is_parametric_and_updates_with_sketch(self):
        doc = Document()
        sketch = doc.add_sketch_rectangle(20, 30)
        revolve = doc.add_revolve(sketch.id)
        self.assertEqual(revolve.kind, "revolve")
        self.assertEqual(revolve.parameters["angle"], 360.0)
        self.assertEqual(revolve.parameters["axis_x"], -10.0)
        doc.update_feature(sketch.id, {"x": 40, "y": 50, "z": 0})
        self.assertEqual(revolve.profile[1], (20.0, -25.0))
        self.assertEqual(revolve.parameters["axis_x"], -20.0)
        doc.undo()
        self.assertEqual(doc.get_feature(revolve.id).parameters["axis_x"], -10.0)

    def test_box_and_pad_top_face_references(self):
        doc = Document()
        box = doc.add_box(20, 20, 10)
        self.assertEqual(doc._top_z(box), 5.0)
        sketch = doc.add_sketch_rectangle(20, 20)
        pad = doc.add_extrude(sketch.id, 25)
        self.assertEqual(doc._top_z(pad), 25.0)
        circle = doc.add_sketch_circle(2)
        hole = doc.add_hole(circle.id, 5)
        self.assertEqual(hole.parameters["base_top_z"], 25.0)

    def test_offset_sketch_drives_pad_profile_and_updates_dependents(self):
        doc = Document()
        sketch = doc.add_sketch_rectangle(20, 10, 35, -12)
        pad = doc.add_extrude(sketch.id, 8)
        self.assertEqual(pad.profile, [(25.0, -17.0), (45.0, -17.0),
                                       (45.0, -7.0), (25.0, -7.0)])
        doc.update_feature(sketch.id, {"center_x": 50, "center_y": 15})
        self.assertEqual(pad.profile, [(40.0, 10.0), (60.0, 10.0),
                                       (60.0, 20.0), (40.0, 20.0)])
        self.assertTrue(doc.undo())
        self.assertEqual(doc.get_feature(pad.id).profile[0], (25.0, -17.0))

    def test_extrude_mesh_grows_from_sketch_plane(self):
        vertices, _ = extrude_mesh(square(4, 6), 10)
        self.assertEqual(min(point[2] for point in vertices), 0.0)
        self.assertEqual(max(point[2] for point in vertices), 10.0)


    def test_editing_pocket_preserves_internal_top_face_metadata(self):
        doc = Document()
        base_sketch = doc.add_sketch_rectangle(40, 30)
        pad = doc.add_extrude(base_sketch.id, 20)
        cut_sketch = doc.add_sketch_rectangle(10, 8)
        pocket = doc.add_pocket(cut_sketch.id, 6)
        doc.update_feature(pocket.id, {"x": 10, "y": 8, "z": 4})
        self.assertEqual(pocket.parameters["base_top_z"], 20.0)
        self.assertEqual(pocket.parameters["z"], 4.0)

    def test_direct_pocket_edit_updates_source_sketch_and_undo(self):
        doc = Document()
        base = doc.add_sketch_rectangle(40, 30)
        doc.add_extrude(base.id, 20)
        profile = doc.add_sketch_rectangle(10, 8, 2, -3)
        pocket = doc.add_pocket(profile.id, 6)

        doc.update_feature(pocket.id, {"x": 14, "y": 9, "z": 4})
        self.assertEqual((profile.parameters["x"], profile.parameters["y"]), (14.0, 9.0))
        self.assertEqual((pocket.parameters["x"], pocket.parameters["y"], pocket.parameters["z"]),
                         (14.0, 9.0, 4.0))
        self.assertEqual(pocket.profile, [(-5.0, -7.5), (9.0, -7.5),
                                          (9.0, 1.5), (-5.0, 1.5)])
        self.assertTrue(doc.undo())
        self.assertEqual((doc.get_feature(profile.id).parameters["x"],
                          doc.get_feature(profile.id).parameters["y"]), (10.0, 8.0))

    def test_direct_hole_edit_updates_source_circle_and_undo(self):
        doc = Document()
        base = doc.add_sketch_rectangle(60, 40)
        doc.add_extrude(base.id, 20)
        circle = doc.add_sketch_circle(3, 5, -4)
        hole = doc.add_hole(circle.id, 12)

        doc.update_feature(hole.id, {"x": 5, "center_x": -8, "center_y": 6, "z": 9})
        self.assertEqual((circle.parameters["x"], circle.parameters["center_x"],
                          circle.parameters["center_y"]), (5.0, -8.0, 6.0))
        self.assertEqual((hole.parameters["x"], hole.parameters["center_x"],
                          hole.parameters["center_y"], hole.parameters["z"]),
                         (5.0, -8.0, 6.0, 9.0))
        self.assertTrue(doc.undo())
        restored = doc.get_feature(circle.id)
        self.assertEqual((restored.parameters["x"], restored.parameters["center_x"],
                          restored.parameters["center_y"]), (3.0, 5.0, -4.0))

    def test_direct_cut_edit_respects_driving_sketch_constraints(self):
        doc = Document()
        base = doc.add_sketch_rectangle(60, 40)
        doc.add_extrude(base.id, 20)
        profile = doc.add_sketch_rectangle(10, 8)
        pocket = doc.add_pocket(profile.id, 6)
        doc.add_dimension_constraint(profile.id, "width", 10)
        before = doc._state()
        with self.assertRaises(ValueError):
            doc.update_feature(pocket.id, {"x": 12})
        self.assertEqual(doc._state(), before)

        circle = doc.add_sketch_circle(3)
        hole = doc.add_hole(circle.id, 8)
        doc.add_dimension_constraint(circle.id, "radius", 3)
        before = doc._state()
        with self.assertRaises(ValueError):
            doc.update_feature(hole.id, {"x": 4})
        self.assertEqual(doc._state(), before)

    def test_direct_pad_edit_updates_source_sketch_and_dependents(self):
        doc = Document()
        base_sketch = doc.add_sketch_rectangle(40, 30)
        pad = doc.add_extrude(base_sketch.id, 20)
        cut_sketch = doc.add_sketch_rectangle(10, 8)
        pocket = doc.add_pocket(cut_sketch.id, 6)

        doc.update_feature(pad.id, {"x": 45, "y": 35, "z": 25})
        self.assertEqual((base_sketch.parameters["x"], base_sketch.parameters["y"]), (45.0, 35.0))
        self.assertEqual((pad.parameters["x"], pad.parameters["y"], pad.parameters["z"]), (45.0, 35.0, 25.0))
        self.assertEqual(pad.profile, [(-22.5, -17.5), (22.5, -17.5),
                                       (22.5, 17.5), (-22.5, 17.5)])
        self.assertEqual(pocket.parameters["base_top_z"], 25.0)

        self.assertTrue(doc.undo())
        restored_sketch = doc.get_feature(base_sketch.id)
        restored_pad = doc.get_feature(pad.id)
        restored_pocket = doc.get_feature(pocket.id)
        self.assertEqual((restored_sketch.parameters["x"], restored_sketch.parameters["y"]), (40.0, 30.0))
        self.assertEqual(restored_pad.profile, [(-20.0, -15.0), (20.0, -15.0),
                                                (20.0, 15.0), (-20.0, 15.0)])
        self.assertEqual(restored_pocket.parameters["base_top_z"], 20.0)

    def test_direct_pad_edit_respects_driving_sketch_constraints(self):
        doc = Document()
        sketch = doc.add_sketch_rectangle(40, 30)
        pad = doc.add_extrude(sketch.id, 20)
        doc.add_dimension_constraint(sketch.id, "width", 40)
        before = doc._state()
        with self.assertRaises(ValueError):
            doc.update_feature(pad.id, {"x": 45})
        self.assertEqual(doc._state(), before)

    def test_editing_base_updates_dependent_cut_reference(self):
        doc = Document()
        base_sketch = doc.add_sketch_rectangle(40, 30)
        pad = doc.add_extrude(base_sketch.id, 20)
        cut_sketch = doc.add_sketch_rectangle(10, 8)
        pocket = doc.add_pocket(cut_sketch.id, 6)
        doc.update_feature(pad.id, {"x": 40, "y": 30, "z": 25})
        self.assertEqual(pocket.parameters["base_top_z"], 25.0)

    def test_editing_profile_updates_dependent_pocket(self):
        doc = Document()
        base_sketch = doc.add_sketch_rectangle(40, 30)
        doc.add_extrude(base_sketch.id, 20)
        cut_sketch = doc.add_sketch_rectangle(10, 8)
        pocket = doc.add_pocket(cut_sketch.id, 6)
        doc.update_feature(cut_sketch.id, {"x": 12, "y": 9, "z": 0})
        self.assertEqual(pocket.parameters["x"], 12.0)
        self.assertEqual(pocket.parameters["y"], 9.0)
        self.assertEqual(pocket.profile[1], (6.0, -4.5))

    def test_fillet_and_chamfer_are_parametric_history_features(self):
        doc = Document()
        sketch = doc.add_sketch_rectangle(40, 30)
        pad = doc.add_extrude(sketch.id, 20)
        fillet = doc.add_fillet(2.0)
        self.assertEqual(fillet.kind, "fillet")
        self.assertEqual(fillet.target_id, pad.id)
        self.assertEqual(fillet.parameters["radius"], 2.0)
        chamfer = doc.add_chamfer(1.0)
        self.assertEqual(chamfer.kind, "chamfer")
        self.assertEqual(chamfer.target_id, fillet.id)
        self.assertTrue(doc.undo())
        self.assertEqual(len(doc.features), 3)
        self.assertTrue(doc.redo())
        self.assertEqual(doc.features[-1].kind, "chamfer")

    def test_delete_feature_cascades_through_dependents_and_is_undoable(self):
        doc = Document()
        base_sketch = doc.add_sketch_rectangle(40, 30)
        pad = doc.add_extrude(base_sketch.id, 20)
        cut_sketch = doc.add_sketch_rectangle(8, 6)
        pocket = doc.add_pocket(cut_sketch.id, 5)
        removed = doc.delete_feature(base_sketch.id)
        self.assertEqual(removed, [base_sketch.id, pad.id, pocket.id])
        self.assertEqual([feature.id for feature in doc.features], [cut_sketch.id])
        self.assertTrue(doc.undo())
        self.assertEqual([feature.id for feature in doc.features],
                         [base_sketch.id, pad.id, cut_sketch.id, pocket.id])

    def test_delete_unknown_feature_does_not_change_document(self):
        doc = Document()
        doc.add_box(10, 10, 10)
        before = [feature.id for feature in doc.features]
        with self.assertRaises(KeyError):
            doc.delete_feature("missing-feature")
        self.assertEqual([feature.id for feature in doc.features], before)

    def test_linear_pattern_and_mirror_are_parametric_history_features(self):
        doc = Document()
        sketch = doc.add_sketch_rectangle(20, 10)
        pad = doc.add_extrude(sketch.id, 8)
        pattern = doc.add_linear_pattern(3, 30)
        self.assertEqual(pattern.kind, "linear_pattern")
        self.assertEqual(pattern.target_id, pad.id)
        self.assertEqual(pattern.parameters, {"count": 3.0, "spacing": 30.0, "axis": "X"})
        mirror = doc.add_mirror()
        self.assertEqual(mirror.kind, "mirror")
        self.assertEqual(mirror.target_id, pattern.id)
        self.assertTrue(doc.undo())
        self.assertEqual(doc.features[-1].kind, "linear_pattern")
        self.assertTrue(doc.redo())
        self.assertEqual(doc.features[-1].kind, "mirror")

    def test_circular_pattern_is_parametric_and_supports_undo(self):
        doc = Document("Circular pattern history")
        sketch = doc.add_sketch_rectangle(6, 6, center_x=20)
        pad = doc.add_extrude(sketch.id, 8)
        pattern = doc.add_circular_pattern(4, 360, "Z")
        self.assertEqual(pattern.kind, "circular_pattern")
        self.assertEqual(pattern.target_id, pad.id)
        self.assertEqual(pattern.parameters, {"count": 4.0, "angle_degrees": 360.0, "axis": "Z"})
        doc.update_feature(pattern.id, {"count": 6, "angle_degrees": 180, "axis": "Y"})
        self.assertEqual(pattern.parameters["count"], 6.0)
        self.assertEqual(pattern.parameters["angle_degrees"], 180.0)
        self.assertEqual(pattern.parameters["axis"], "Y")
        self.assertTrue(doc.undo())
        self.assertEqual(doc.get_feature(pattern.id).parameters["count"], 4.0)
        self.assertTrue(doc.redo())
        self.assertEqual(doc.get_feature(pattern.id).parameters["axis"], "Y")

    def test_rectangular_pattern_is_parametric_and_supports_undo(self):
        doc = Document("Rectangular pattern history")
        base = doc.add_box(4, 4, 4)
        pattern = doc.add_rectangular_pattern(3, 2, 12, 10)
        self.assertEqual(pattern.kind, "rectangular_pattern")
        self.assertEqual(pattern.target_id, base.id)
        self.assertEqual(pattern.parameters, {
            "count_x": 3.0, "count_y": 2.0, "spacing_x": 12.0, "spacing_y": 10.0})
        doc.update_feature(pattern.id, {"count_x": 2, "count_y": 3, "spacing_y": 14})
        self.assertEqual(doc.get_feature(pattern.id).parameters["count_x"], 2.0)
        self.assertEqual(doc.get_feature(pattern.id).parameters["count_y"], 3.0)
        self.assertTrue(doc.undo())
        self.assertEqual(doc.get_feature(pattern.id).parameters["count_y"], 2.0)
        self.assertTrue(doc.redo())
        self.assertEqual(doc.get_feature(pattern.id).parameters["count_y"], 3.0)

    def test_rectangular_pattern_rejects_invalid_parameters(self):
        doc = Document()
        doc.add_box(10, 10, 10)
        for args in ((1, 1, 10, 10), (101, 2, 10, 10), (2, 2, 0, 10),
                     (2, 2, 10, float("inf")), (True, 2, 10, 10)):
            with self.assertRaises(ValueError):
                doc.add_rectangular_pattern(*args)
        pattern = doc.add_rectangular_pattern(2, 2, 10, 10)
        for update in ({"count_x": 1.5}, {"count_x": True}, {"count_y": 0}, {"spacing_x": 0}):
            with self.assertRaises(ValueError):
                doc.update_feature(pattern.id, update)

    def test_circular_pattern_rejects_invalid_parameters(self):
        doc = Document()
        doc.add_box(10, 10, 10)
        for args in ((1, 360, "Z"), (101, 360, "Z"), (3, 0, "Z"), (3, 361, "Z"), (3, 90, "A")):
            with self.assertRaises(ValueError):
                doc.add_circular_pattern(*args)
        pattern = doc.add_circular_pattern(3, 180, "X")
        for update in ({"count": 2.5}, {"count": True}, {"angle_degrees": 0}, {"axis": "A"}):
            with self.assertRaises(ValueError):
                doc.update_feature(pattern.id, update)

    def test_pattern_rejects_invalid_parameters(self):
        doc = Document()
        doc.add_box(10, 10, 10)
        with self.assertRaises(ValueError):
            doc.add_linear_pattern(1, 10)
        with self.assertRaises(ValueError):
            doc.add_linear_pattern(3, 0)

    def test_invalid_dimensions(self):
        with self.assertRaises(ValueError): Document().add_box(0,2,3)
    def test_ellipse_sketch_profile_validation_translation_and_history(self):
        doc = Document()
        ellipse = doc.add_sketch_ellipse(20, 10, center_x=3, center_y=-4,
                                         rotation_degrees=30, plane="XZ", elevation=7)
        self.assertEqual(ellipse.kind, "sketch_ellipse")
        self.assertEqual(len(ellipse.profile), 96)
        self.assertAlmostEqual(ellipse.profile[0][0], 3 + 20 * math.cos(math.radians(30)))
        self.assertEqual(doc.validate_history()["issue_count"], 0)
        with self.assertRaises(ValueError):
            doc.add_sketch_ellipse(0, 10)
        with self.assertRaises(ValueError):
            doc.add_sketch_ellipse(10, float("inf"))
        doc.translate_sketch(ellipse.id, 5, 6)
        self.assertAlmostEqual(ellipse.parameters["center_x"], 8)
        self.assertAlmostEqual(ellipse.parameters["center_y"], 2)
        self.assertAlmostEqual(ellipse.profile[0][0],
                               8 + 20 * math.cos(math.radians(30)))
        self.assertTrue(doc.undo())
        self.assertAlmostEqual(doc.get_feature(ellipse.id).parameters["center_x"], 3)
        self.assertTrue(doc.redo())
        self.assertAlmostEqual(doc.get_feature(ellipse.id).parameters["center_x"], 8)

    def test_ellipse_profile_can_drive_pad_and_refresh_after_move(self):
        doc = Document()
        ellipse = doc.add_sketch_ellipse(15, 8, plane="XY")
        pad = doc.add_extrude(ellipse.id, 12)
        self.assertEqual(pad.profile, ellipse.profile)
        doc.translate_sketch(ellipse.id, 4, -3)
        self.assertEqual(pad.profile, ellipse.profile)
        self.assertAlmostEqual(pad.profile[0][0], 19)
        self.assertEqual(doc.validate_history()["issue_count"], 0)

    def test_sketch_pad_and_dependency(self):
        doc=Document(); sketch=doc.add_sketch_rectangle(40,20); pad=doc.add_extrude(sketch.id,15)
        doc.update_feature(sketch.id,{"x":60,"y":30,"z":0})
        self.assertEqual(pad.parameters["x"],60); self.assertEqual(pad.profile,square(60,30))
        doc.undo(); self.assertEqual(doc.get_feature(pad.id).parameters["x"],40)

    def test_circle_position_updates_hole_and_allows_negative_coordinates(self):
        doc = Document()
        base = doc.add_sketch_rectangle(60, 40)
        doc.add_extrude(base.id, 15)
        circle = doc.add_sketch_circle(3, -12, 8)
        hole = doc.add_hole(circle.id, 10)
        self.assertEqual((hole.parameters["center_x"], hole.parameters["center_y"]), (-12.0, 8.0))
        doc.update_feature(circle.id, {"center_x": -20, "center_y": -5})
        self.assertEqual((hole.parameters["center_x"], hole.parameters["center_y"]), (-20.0, -5.0))
        self.assertTrue(doc.undo())
        self.assertEqual(doc.get_feature(hole.id).parameters["center_x"], -12.0)

    def test_reference_plane_pad_mesh_orientation(self):
        for plane, axis in (("XY", 2), ("XZ", 1), ("YZ", 0)):
            doc = Document()
            sketch = doc.add_sketch_rectangle(20, 10, 3, 4, plane)
            pad = doc.add_extrude(sketch.id, 8)
            self.assertEqual(pad.parameters["plane"], plane)
            vertices, _ = extrude_mesh(pad.profile, 8, plane)
            spans = [max(p[i] for p in vertices) - min(p[i] for p in vertices) for i in range(3)]
            self.assertAlmostEqual(spans[axis], 8.0)
        with self.assertRaises(ValueError):
            Document().add_sketch_rectangle(10, 10, plane="AB")



    def test_loft_feature_tracks_sections_and_undo(self):
        doc = Document("Loft dependency test")
        lower = doc.add_sketch_rectangle(30, 20, elevation=0)
        upper = doc.add_sketch_rectangle(15, 10, elevation=40)
        loft = doc.add_loft([lower.id, upper.id])
        self.assertEqual(loft.kind, "loft")
        self.assertEqual(loft.parameters["heights"], [0.0, 40.0])
        doc.update_feature(upper.id, {"x": 12, "y": 8})
        self.assertEqual(loft.parameters["sections"][1][1], (6.0, -4.0))
        self.assertTrue(doc.undo())
        self.assertEqual(doc.get_feature(upper.id).parameters["x"], 15.0)

    def test_editing_sketch_elevation_updates_dependent_loft_and_undo(self):
        doc = Document("Loft elevation edit test")
        lower = doc.add_sketch_rectangle(30, 20, elevation=0)
        upper = doc.add_sketch_rectangle(15, 10, elevation=40)
        loft = doc.add_loft([lower.id, upper.id])

        doc.update_feature(upper.id, {"elevation": 65})
        self.assertEqual(doc.get_feature(upper.id).parameters["elevation"], 65.0)
        self.assertEqual(loft.parameters["heights"], [0.0, 65.0])

        self.assertTrue(doc.undo())
        self.assertEqual(doc.get_feature(upper.id).parameters["elevation"], 40.0)
        self.assertEqual(doc.get_feature(loft.id).parameters["heights"], [0.0, 40.0])

    def test_loft_accepts_three_sections_and_sorts_them_by_elevation(self):
        doc = Document()
        high = doc.add_sketch_rectangle(10, 8, elevation=60)
        low = doc.add_sketch_rectangle(30, 20, elevation=0)
        middle = doc.add_sketch_rectangle(20, 14, elevation=30)
        loft = doc.add_loft([high.id, low.id, middle.id])
        self.assertEqual(loft.parameters["section_ids"], [low.id, middle.id, high.id])
        self.assertEqual(loft.parameters["heights"], [0.0, 30.0, 60.0])
        self.assertEqual(len(loft.parameters["sections"]), 3)

    def test_loft_rejects_duplicate_heights_and_incompatible_sections(self):
        doc = Document()
        first = doc.add_sketch_rectangle(20, 20, elevation=0)
        duplicate = doc.add_sketch_rectangle(10, 10, elevation=0)
        with self.assertRaises(ValueError):
            doc.add_loft([first.id, duplicate.id])
        other_plane = doc.add_sketch_rectangle(10, 10, plane="XZ", elevation=20)
        with self.assertRaises(ValueError):
            doc.add_loft([first.id, other_plane.id])
        circle = doc.add_sketch_circle(5)
        with self.assertRaises(ValueError):
            doc.add_loft([first.id, circle.id])

    def test_deleting_any_loft_section_deletes_dependent_feature(self):
        doc = Document()
        first = doc.add_sketch_rectangle(30, 20, elevation=0)
        second = doc.add_sketch_rectangle(15, 10, elevation=30)
        loft = doc.add_loft([first.id, second.id])
        self.assertEqual(doc.delete_feature(second.id), [second.id, loft.id])

    def test_loft_accepts_circular_and_mixed_profiles(self):
        doc = Document("Circular Loft profile test")
        lower = doc.add_sketch_circle(12, center_x=2, center_y=-3, elevation=0)
        upper = doc.add_sketch_circle(6, center_x=2, center_y=-3, elevation=35)
        circle_loft = doc.add_loft([upper.id, lower.id])
        self.assertEqual(circle_loft.parameters["section_ids"], [lower.id, upper.id])
        self.assertEqual([len(profile) for profile in circle_loft.parameters["sections"]], [32, 32])
        self.assertAlmostEqual(circle_loft.parameters["sections"][0][0][0], 14.0)

        rectangle = doc.add_sketch_rectangle(20, 16, elevation=70)
        mixed = doc.add_loft([rectangle.id, upper.id])
        self.assertEqual([len(profile) for profile in mixed.parameters["sections"]], [32, 32])

    def test_circle_edits_rebuild_dependent_loft_and_resort_sections(self):
        doc = Document("Circular Loft dependency test")
        circle = doc.add_sketch_circle(10, elevation=0)
        rectangle = doc.add_sketch_rectangle(16, 12, elevation=30)
        loft = doc.add_loft([circle.id, rectangle.id])
        doc.update_feature(circle.id, {"x": 7, "elevation": 45})
        self.assertEqual(loft.parameters["section_ids"], [rectangle.id, circle.id])
        self.assertEqual(loft.parameters["heights"], [30.0, 45.0])
        self.assertAlmostEqual(loft.parameters["sections"][1][0][0], 7.0)
        self.assertTrue(doc.undo())
        restored_loft = doc.get_feature(loft.id)
        self.assertEqual(restored_loft.parameters["section_ids"], [circle.id, rectangle.id])
        self.assertEqual(restored_loft.parameters["heights"], [0.0, 30.0])


    def test_dimension_constraints_drive_sketch_and_dependents(self):
        doc = Document()
        sketch = doc.add_sketch_rectangle(20, 10, 4, -3)
        pad = doc.add_extrude(sketch.id, 12)
        constraint = doc.add_dimension_constraint(sketch.id, "width", 35)
        self.assertEqual(sketch.parameters["x"], 35.0)
        self.assertEqual(pad.profile[1][0], 21.5)
        doc.update_feature(sketch.id, {"x": 50, "y": 14})
        self.assertEqual(sketch.parameters["x"], 35.0)
        self.assertEqual(sketch.parameters["y"], 14.0)
        self.assertEqual(pad.parameters["x"], 35.0)
        self.assertTrue(doc.remove_sketch_constraint(sketch.id, constraint["id"]))
        doc.update_feature(sketch.id, {"x": 50})
        self.assertEqual(sketch.parameters["x"], 50.0)

    def test_dimension_constraints_validate_duplicates_and_values(self):
        doc = Document()
        sketch = doc.add_sketch_circle(5)
        doc.add_dimension_constraint(sketch.id, "radius", 7)
        with self.assertRaises(ValueError):
            doc.add_dimension_constraint(sketch.id, "radius", 8)
        with self.assertRaises(ValueError):
            doc.add_dimension_constraint(sketch.id, "radius", 0)
        with self.assertRaises(ValueError):
            doc.add_dimension_constraint(sketch.id, "diameter", 14)
        with self.assertRaises(ValueError):
            doc.add_dimension_constraint(sketch.id, "center_x", float("nan"))

    def test_constraint_status_and_persistence_and_undo(self):
        doc = Document("Sketch constraints")
        sketch = doc.add_sketch_circle(5)
        for dimension, value in (("radius", 5), ("center_x", 0), ("center_y", 0), ("elevation", 0)):
            doc.add_dimension_constraint(sketch.id, dimension, value)
        self.assertEqual(doc.sketch_constraint_status(sketch.id),
                         {"constrained": 4, "required": 4, "remaining": 0,
                          "fully_constrained": True, "under_constrained": False,
                          "over_constrained": False, "conflicts": []})
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "constraints.fcd"
            doc.save(path)
            loaded = Document.load(path)
            self.assertEqual(len(loaded.features[0].constraints), 4)
            self.assertTrue(loaded.sketch_constraint_status(sketch.id)["fully_constrained"])
        self.assertTrue(doc.undo())
        self.assertFalse(doc.sketch_constraint_status(sketch.id)["fully_constrained"])

    def test_constraint_solver_reapplies_dimensions_and_origin_with_undo_redo(self):
        doc = Document()
        circle = doc.add_sketch_circle(3, center_x=8, center_y=9)
        doc.add_dimension_constraint(circle.id, "diameter", 10)
        doc.add_origin_constraint(circle.id)
        # Simulate stale in-memory geometry; the solver restores driving values.
        doc.get_feature(circle.id).parameters.update({"x": 2.0, "center_x": 5.0, "center_y": 6.0})
        result = doc.solve_sketch_constraints(circle.id)
        p = doc.get_feature(circle.id).parameters
        self.assertEqual((p["x"], p["center_x"], p["center_y"]), (5.0, 0.0, 0.0))
        self.assertTrue(result["solved"])
        self.assertEqual(result["applied_dimensions"], ["radius"])
        self.assertTrue(result["origin_locked"])
        self.assertTrue(doc.undo())
        self.assertEqual(doc.get_feature(circle.id).parameters["x"], 2.0)
        self.assertTrue(doc.redo())
        self.assertEqual(doc.get_feature(circle.id).parameters["x"], 5.0)

    def test_constraint_solver_reapplies_line_angle_length_and_orientation(self):
        doc = Document()
        line = doc.add_sketch_line(1, 2, 4, 6)
        doc.add_line_length_constraint(line.id, 10)
        doc.add_line_angle_constraint(line.id, 90)
        p = doc.get_feature(line.id).parameters
        p["end_x"], p["end_y"] = 20.0, 30.0
        result = doc.solve_sketch_constraints(line.id)
        p = doc.get_feature(line.id).parameters
        self.assertAlmostEqual(p["end_x"], 1.0, places=8)
        self.assertAlmostEqual(p["end_y"], 12.0, places=8)
        self.assertTrue(result["solved"])
        self.assertEqual(result["applied_dimensions"], ["angle", "length"])
        self.assertTrue(doc.undo())
        self.assertEqual(doc.get_feature(line.id).parameters["end_x"], 20.0)
        self.assertTrue(doc.redo())
        self.assertAlmostEqual(doc.get_feature(line.id).parameters["end_y"], 12.0, places=8)

    def test_constraint_solver_rejects_conflicting_line_orientation_and_angle(self):
        doc = Document()
        line = doc.add_sketch_line(0, 0, 4, 2)
        doc.add_line_orientation_constraint(line.id, "horizontal")
        # Simulate a conflicting persisted constraint to verify solver-side validation.
        line.constraints.append({"id": "conflict", "kind": "angle", "value_degrees": 90.0})
        with self.assertRaisesRegex(ValueError, "تعارض"):
            doc.solve_sketch_constraints(line.id)

    def test_constraint_solver_rejects_conflicting_or_unsupported_sketches(self):
        doc = Document()
        circle = doc.add_sketch_circle(3)
        doc.add_origin_constraint(circle.id)
        doc.add_dimension_constraint(circle.id, "center_x", 2)
        with self.assertRaisesRegex(ValueError, "متناقض"):
            doc.solve_sketch_constraints(circle.id)
        spline = doc.add_sketch_spline([(0, 0), (1, 2), (3, 1)])
        with self.assertRaisesRegex(ValueError, "پشتیبانی"):
            doc.solve_sketch_constraints(spline.id)

    def test_over_constrained_status_detects_origin_dimension_conflict(self):
        doc = Document()
        circle = doc.add_sketch_circle(5)
        doc.add_origin_constraint(circle.id)
        doc.add_dimension_constraint(circle.id, "center_x", 4)
        status = doc.sketch_constraint_status(circle.id)
        self.assertTrue(status["over_constrained"])
        self.assertFalse(status["fully_constrained"])
        self.assertFalse(status["under_constrained"])
        self.assertTrue(any("تعارض" in item for item in status["conflicts"]))
        self.assertTrue(doc.undo())
        self.assertFalse(doc.sketch_constraint_status(circle.id)["over_constrained"])

    def test_free_move_preserves_shape_and_respects_locked_coordinates(self):
        doc = Document()
        line = doc.add_sketch_line(1, 2, 4, 6)
        original_length = math.hypot(3, 4)
        doc.move_sketch_entity(line.id, 5, -2)
        moved = doc.get_feature(line.id).parameters
        self.assertEqual((moved["start_x"], moved["start_y"],
                          moved["end_x"], moved["end_y"]), (6.0, 0.0, 9.0, 4.0))
        self.assertAlmostEqual(math.hypot(moved["end_x"]-moved["start_x"],
                                          moved["end_y"]-moved["start_y"]), original_length)
        self.assertTrue(doc.undo())
        self.assertEqual(doc.get_feature(line.id).parameters["start_x"], 1.0)

        circle = doc.add_sketch_circle(3, center_x=2, center_y=4)
        doc.add_dimension_constraint(circle.id, "center_x", 2)
        with self.assertRaisesRegex(ValueError, "تعارض"):
            doc.move_sketch_entity(circle.id, 1, 0)
        doc.move_sketch_entity(circle.id, 0, 3)
        self.assertEqual((doc.get_feature(circle.id).parameters["center_x"],
                          doc.get_feature(circle.id).parameters["center_y"]), (2.0, 7.0))

    def test_symmetric_circle_constraint_mirrors_center_and_radius(self):
        doc = Document()
        first = doc.add_sketch_circle(2, center_x=7, center_y=3)
        second = doc.add_sketch_circle(5, center_x=4, center_y=3)
        constraint = doc.add_symmetric_constraint(first.id, second.id, "vertical")
        p = doc.get_feature(first.id).parameters
        self.assertEqual((p["center_x"], p["center_y"], p["x"]), (-4.0, 3.0, 5.0))
        self.assertEqual(constraint["kind"], "symmetric")
        self.assertTrue(doc.undo())
        self.assertEqual(doc.get_feature(first.id).parameters["center_x"], 7.0)
        self.assertTrue(doc.redo())
        self.assertEqual(doc.get_feature(first.id).constraints[-1]["axis"], "vertical")
        with self.assertRaisesRegex(ValueError, "از قبل"):
            doc.add_symmetric_constraint(first.id, second.id, "vertical")
        with self.assertRaises(ValueError):
            doc.add_symmetric_constraint(first.id, second.id, "diagonal")

    def test_circle_diameter_constraint_drives_radius_and_round_trips(self):
        doc = Document()
        circle = doc.add_sketch_circle(5, center_x=2, center_y=3)
        constraint = doc.add_dimension_constraint(circle.id, "diameter", 24)
        self.assertEqual(circle.parameters["x"], 12.0)
        self.assertEqual(constraint["value"], 24.0)
        self.assertTrue(doc.sketch_constraint_status(circle.id)["under_constrained"])
        with self.assertRaisesRegex(ValueError, "از قبل"):
            doc.add_dimension_constraint(circle.id, "radius", 12)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "diameter.fcd"
            doc.save(path)
            loaded = Document.load(path)
            loaded_circle = loaded.get_feature(circle.id)
            self.assertEqual(loaded_circle.parameters["x"], 12.0)
            self.assertEqual(loaded_circle.constraints[0]["dimension"], "diameter")
        self.assertTrue(doc.undo())
        self.assertEqual(doc.get_feature(circle.id).parameters["x"], 5.0)
        self.assertTrue(doc.redo())
        self.assertEqual(doc.get_feature(circle.id).parameters["x"], 12.0)
        self.assertEqual(doc.sketch_constraint_status(circle.id)["constrained"], 1)

    def test_circle_diameter_constraint_validates_values_and_sketch_status(self):
        doc = Document()
        circle = doc.add_sketch_circle(5)
        self.assertEqual(doc.sketch_constraint_status(circle.id),
                         {"constrained": 0, "required": 4, "remaining": 4,
                          "fully_constrained": False, "under_constrained": True,
                          "over_constrained": False, "conflicts": []})
        for value in (0, -2, float("nan"), float("inf")):
            with self.assertRaises(ValueError):
                doc.add_dimension_constraint(circle.id, "diameter", value)
        doc.add_dimension_constraint(circle.id, "diameter", 10)
        with self.assertRaises(ValueError):
            doc.add_dimension_constraint(circle.id, "radius", 5)
        rectangle = doc.add_sketch_rectangle(10, 8)
        self.assertTrue(doc.sketch_constraint_status(rectangle.id)["under_constrained"])

    def test_fillet_and_chamfer_can_store_selected_edge_indices(self):
        doc = Document()
        sketch = doc.add_sketch_rectangle(40, 30)
        doc.add_extrude(sketch.id, 20)
        fillet = doc.add_fillet(2.0, [1, 3])
        self.assertEqual(fillet.parameters["edge_indices"], [1, 3])
        chamfer = doc.add_chamfer(1.0, [2])
        self.assertEqual(chamfer.parameters["edge_indices"], [2])
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "selected-edges.fcd"
            doc.save(path)
            loaded = Document.load(path)
            self.assertEqual(loaded.features[-2].parameters["edge_indices"], [1, 3])
            self.assertEqual(loaded.features[-1].parameters["edge_indices"], [2])

    def test_edge_selection_rejects_empty_duplicate_and_nonpositive_indices(self):
        doc = Document()
        sketch = doc.add_sketch_rectangle(20, 20)
        doc.add_extrude(sketch.id, 10)
        for indices in ([], [0], [1, 1], [1.5]):
            with self.assertRaises(ValueError):
                doc.add_fillet(1.0, indices)
            with self.assertRaises(ValueError):
                doc.add_chamfer(1.0, indices)


    def test_sketch_edit_keeps_legacy_zero_z_compatible(self):
        doc = Document()
        sketch = doc.add_sketch_rectangle(20, 10)
        doc.update_feature(sketch.id, {"x": 24, "y": 12, "z": 0})
        self.assertEqual(sketch.parameters["z"], 0.0)
        self.assertEqual((sketch.parameters["x"], sketch.parameters["y"]), (24.0, 12.0))
        before = doc._state()
        with self.assertRaises(ValueError):
            doc.update_feature(sketch.id, {"z": 2})
        self.assertEqual(doc._state(), before)

    def test_direct_feature_edits_cover_supported_parameters(self):
        doc = Document()
        box = doc.add_box(10, 12, 14)
        doc.update_feature(box.id, {"x": 20})
        self.assertEqual(box.parameters["x"], 20.0)

        sketch = doc.add_sketch_rectangle(20, 10)
        pad = doc.add_extrude(sketch.id, 8)
        doc.update_feature(pad.id, {"z": 16})
        self.assertEqual(pad.parameters["z"], 16.0)

        cut_sketch = doc.add_sketch_rectangle(4, 3)
        pocket = doc.add_pocket(cut_sketch.id, 2)
        doc.update_feature(pocket.id, {"x": 6, "y": 5, "z": 4})
        self.assertEqual((pocket.parameters["x"], pocket.parameters["y"], pocket.parameters["z"]), (6.0, 5.0, 4.0))
        self.assertEqual(len(pocket.profile), 4)

        doc.update_feature(pad.id, {"z": 18})
        self.assertEqual(pocket.parameters["base_top_z"], 18.0)

    def test_direct_feature_edits_validate_values_and_unknown_parameters_atomically(self):
        doc = Document()
        box = doc.add_box(10, 10, 10)
        before = doc._state()
        for invalid in ({"x": 0}, {"x": float("nan")}, {"x": float("inf")}, {"unknown": 2}):
            with self.assertRaises(ValueError):
                doc.update_feature(box.id, invalid)
            self.assertEqual(doc._state(), before)

        sketch = doc.add_sketch_rectangle(10, 10)
        pad = doc.add_extrude(sketch.id, 5)
        pattern = doc.add_linear_pattern(3, 10)
        with self.assertRaises(ValueError):
            doc.update_feature(pattern.id, {"count": 2.5})
        mirror = doc.add_mirror()
        with self.assertRaises(ValueError):
            doc.update_feature(mirror.id, {"plane": "AB"})
        doc.update_feature(mirror.id, {"plane": "XZ", "offset": -12})
        self.assertEqual(mirror.parameters, {"plane": "XZ", "offset": -12.0})

    def test_direct_feature_edit_rebuilds_exact_geometry(self):
        from farsicad.kernel import OpenCascadeKernel
        doc = Document("Direct feature edit rebuild")
        sketch = doc.add_sketch_rectangle(20, 12)
        pad = doc.add_extrude(sketch.id, 8)
        doc.update_feature(pad.id, {"z": 15})
        kernel = OpenCascadeKernel()
        shapes = kernel.rebuild_document(doc)
        self.assertEqual(len(shapes), 1)
        self.assertTrue(kernel._Analyzer(shapes[0]).IsValid())
        vertices, _ = kernel.tessellate(shapes[0])
        self.assertAlmostEqual(max(point[2] for point in vertices), 15.0, delta=0.1)


    def test_direct_modifier_edits_rebuild_exact_geometry_and_undo(self):
        from farsicad.kernel import OpenCascadeKernel

        def shape_signature(document):
            kernel = OpenCascadeKernel()
            shapes = kernel.rebuild_document(document)
            self.assertEqual(len(shapes), 1)
            shape = shapes[0]
            self.assertTrue(kernel._Analyzer(shape).IsValid())
            properties = kernel._GProps()
            kernel._VolumeProperties(shape, properties)
            vertices, triangles = kernel.tessellate(shape)
            bounds = tuple(round(value, 4) for value in (
                min(point[axis] for point in vertices) for axis in range(3)
            )) + tuple(round(value, 4) for value in (
                max(point[axis] for point in vertices) for axis in range(3)
            ))
            return (round(properties.Mass(), 5), bounds, len(vertices), len(triangles))

        # Fillet and Chamfer edits must change exact solid volume or boundary.
        for operation, initial, changed, parameter in (
            ("fillet", 1.0, 2.0, "radius"),
            ("chamfer", 1.0, 2.0, "distance"),
        ):
            doc = Document()
            sketch = doc.add_sketch_rectangle(30, 20)
            doc.add_extrude(sketch.id, 12)
            feature = doc.add_fillet(initial) if operation == "fillet" else doc.add_chamfer(initial)
            before = shape_signature(doc)
            doc.update_feature(feature.id, {parameter: changed})
            after = shape_signature(doc)
            self.assertNotEqual(after, before, operation)
            self.assertTrue(doc.undo())
            self.assertEqual(shape_signature(doc), before)

        # Pattern count/spacing and mirror plane/offset must affect rebuilt geometry.
        doc = Document()
        sketch = doc.add_sketch_rectangle(10, 8)
        doc.add_extrude(sketch.id, 6)
        pattern = doc.add_linear_pattern(2, 20)
        before = shape_signature(doc)
        doc.update_feature(pattern.id, {"count": 3, "spacing": 30})
        after = shape_signature(doc)
        self.assertNotEqual(after, before)
        self.assertTrue(doc.undo())
        self.assertEqual(shape_signature(doc), before)

        doc = Document()
        sketch = doc.add_sketch_rectangle(10, 8)
        doc.add_extrude(sketch.id, 6)
        mirror = doc.add_mirror("YZ", 0)
        before = shape_signature(doc)
        doc.update_feature(mirror.id, {"plane": "XZ", "offset": 15})
        after = shape_signature(doc)
        self.assertNotEqual(after, before)
        self.assertTrue(doc.undo())
        self.assertEqual(shape_signature(doc), before)

    def test_direct_revolve_source_edit_rebuilds_valid_solid_and_undo(self):
        from farsicad.kernel import OpenCascadeKernel
        doc = Document()
        sketch = doc.add_sketch_rectangle(20, 12)
        revolve = doc.add_revolve(sketch.id)
        kernel = OpenCascadeKernel()
        original = kernel.rebuild_document(doc)[0]
        self.assertTrue(kernel._Analyzer(original).IsValid())
        doc.update_feature(sketch.id, {"x": 28, "y": 18})
        updated = kernel.rebuild_document(doc)[0]
        self.assertTrue(kernel._Analyzer(updated).IsValid())
        self.assertNotEqual(original, updated)
        self.assertTrue(doc.undo())
        restored = kernel.rebuild_document(doc)[0]
        self.assertTrue(kernel._Analyzer(restored).IsValid())
        self.assertAlmostEqual(doc.get_feature(revolve.id).parameters["axis_x"], -10.0)

    def test_pocket_and_hole_accept_all_matching_pad_planes(self):
        from farsicad.kernel import OpenCascadeKernel
        for plane in ("XY", "XZ", "YZ"):
            with self.subTest(plane=plane):
                doc = Document()
                base = doc.add_sketch_rectangle(40, 30, plane=plane)
                doc.add_extrude(base.id, 20)
                profile = doc.add_sketch_rectangle(8, 6, plane=plane)
                pocket = doc.add_pocket(profile.id, 5)
                self.assertEqual(pocket.parameters["plane"], plane)
                self.assertEqual(pocket.parameters["base_top_offset"], 20.0)
                shapes = OpenCascadeKernel().rebuild_document(doc)
                self.assertEqual(len(shapes), 1)
                self.assertTrue(OpenCascadeKernel()._Analyzer(shapes[0]).IsValid())

                doc = Document()
                base = doc.add_sketch_rectangle(40, 30, plane=plane)
                doc.add_extrude(base.id, 20)
                circle = doc.add_sketch_circle(3, plane=plane)
                hole = doc.add_hole(circle.id, 5)
                self.assertEqual(hole.parameters["plane"], plane)
                shapes = OpenCascadeKernel().rebuild_document(doc)
                self.assertEqual(len(shapes), 1)
                self.assertTrue(OpenCascadeKernel()._Analyzer(shapes[0]).IsValid())

    def test_pocket_and_hole_reject_mismatched_base_plane(self):
        doc = Document()
        base = doc.add_sketch_rectangle(40, 30, plane="XZ")
        doc.add_extrude(base.id, 20)
        wrong = doc.add_sketch_rectangle(8, 6, plane="XY")
        with self.assertRaisesRegex(ValueError, "یکسان"):
            doc.add_pocket(wrong.id, 5)
        circle = doc.add_sketch_circle(3, plane="XY")
        with self.assertRaisesRegex(ValueError, "یکسان"):
            doc.add_hole(circle.id, 5)

    def test_fillet_and_chamfer_store_topology_references(self):
        doc = Document()
        base = doc.add_sketch_rectangle(20, 20)
        doc.add_extrude(base.id, 10)
        refs = ["edge-reference-a"]
        fillet = doc.add_fillet(1.0, edge_references=refs)
        self.assertEqual(fillet.parameters["edge_references"], refs)
        chamfer = doc.add_chamfer(0.5, edge_references=refs)
        self.assertEqual(chamfer.parameters["edge_references"], refs)
        with self.assertRaisesRegex(ValueError, "هر دو"):
            doc.add_fillet(1.0, edge_indices=[1], edge_references=refs)
        with self.assertRaises(ValueError):
            doc.add_chamfer(1.0, edge_references=["duplicate", "duplicate"])


    def test_mirror_feature_persists_plane_and_offset(self):
        doc = Document("Mirror options")
        sketch = doc.add_sketch_rectangle(10, 8)
        doc.add_extrude(sketch.id, 6)
        feature = doc.add_mirror("XZ", 12.5)
        self.assertEqual(feature.parameters, {"plane": "XZ", "offset": 12.5})
        self.assertIn("XZ", feature.name)
        with self.assertRaises(ValueError):
            doc.add_mirror("AB")
        with self.assertRaises(ValueError):
            doc.add_mirror("XY", float("nan"))



    def test_edge_modifiers_can_target_imported_step_bodies(self):
        doc = Document()
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "assembly.step"
            source.write_bytes(b"STEP payload")
            imported = doc.add_imported_step(source)
            for operation in (doc.add_fillet, doc.add_chamfer):
                feature = operation(
                    1.0, edge_references=["edge-ref"],
                    target_id=imported.id, target_body_index=2,
                )
                self.assertEqual(feature.target_id, imported.id)
                self.assertEqual(feature.parameters["target_body_index"], 2)
                self.assertEqual(feature.parameters["edge_references"], ["edge-ref"])
                self.assertTrue(doc.undo())

    def test_edge_modifier_body_target_validation(self):
        doc = Document()
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "part.step"
            source.write_bytes(b"STEP payload")
            imported = doc.add_imported_step(source)
            for invalid in (-1, True, 1.5, "1"):
                with self.assertRaises(ValueError):
                    doc.add_fillet(1.0, target_id=imported.id, target_body_index=invalid)
            sketch = doc.add_sketch_rectangle(10, 10)
            with self.assertRaisesRegex(ValueError, "بدنه قابل ویرایش"):
                doc.add_chamfer(1.0, target_id=sketch.id)

    def test_pattern_and_mirror_can_target_individual_imported_step_bodies(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "two_bodies.step"
            source.write_bytes(b"STEP payload")
            doc = Document("Imported body transforms")
            imported = doc.add_imported_step(source)
            pattern = doc.add_linear_pattern(3, 25.0, target_id=imported.id,
                                             target_body_index=1)
            self.assertEqual(pattern.target_id, imported.id)
            self.assertEqual(pattern.parameters["target_body_index"], 1)
            mirror = doc.add_mirror("XY", 12.0, target_id=imported.id,
                                    target_body_index=0)
            self.assertEqual(mirror.target_id, imported.id)
            self.assertEqual(mirror.parameters["target_body_index"], 0)

            for invalid in (-1, True, 1.5):
                with self.assertRaises(ValueError):
                    doc.add_mirror(target_id=imported.id, target_body_index=invalid)

    def test_material_assignment_persists_validates_and_supports_undo(self):
        doc = Document("Material assignment")
        box = doc.add_box(10, 20, 30)
        doc.set_material(box.id, material="steel")
        self.assertEqual(box.parameters["material"], "steel")
        self.assertNotIn("density_kg_m3", box.parameters)
        self.assertTrue(doc.undo())
        self.assertNotIn("material", doc.get_feature(box.id).parameters)
        self.assertTrue(doc.redo())
        self.assertEqual(doc.get_feature(box.id).parameters["material"], "steel")

        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "material.fcd"
            doc.save(path)
            loaded = Document.load(path)
            self.assertEqual(loaded.get_feature(box.id).parameters["material"], "steel")

        doc.set_material(box.id, density_kg_m3=2700)
        self.assertEqual(doc.get_feature(box.id).parameters["density_kg_m3"], 2700.0)
        self.assertNotIn("material", doc.get_feature(box.id).parameters)
        for kwargs in ({"material": "unknown"}, {"density_kg_m3": 0},
                       {"density_kg_m3": float("nan")},
                       {"material": "steel", "density_kg_m3": 7850}):
            with self.assertRaises(ValueError):
                doc.set_material(box.id, **kwargs)

    def test_material_assignment_rejects_non_solid_features(self):
        doc = Document()
        sketch = doc.add_sketch_rectangle(10, 10)
        with self.assertRaisesRegex(ValueError, "تولیدکننده حجم"):
            doc.set_material(sketch.id, material="steel")

    def test_document_mass_report_uses_feature_provenance_and_mixed_materials(self):
        from farsicad.kernel import OpenCascadeKernel
        doc = Document("Material-aware document report")
        steel_box = doc.add_box(10, 10, 10)
        doc.set_material(steel_box.id, material="steel")
        aluminum_box = doc.add_box(20, 10, 10)
        doc.set_material(aluminum_box.id, material="aluminum")
        report = OpenCascadeKernel().document_mass_properties(doc)
        self.assertEqual(report["body_count"], 2)
        self.assertTrue(report["mass_assigned"])
        self.assertEqual(report["unassigned_body_count"], 0)
        self.assertEqual([body["feature_id"] for body in report["bodies"]], [steel_box.id, aluminum_box.id])
        self.assertEqual([body["body_index"] for body in report["bodies"]], [0, 0])
        steel_mass = 1000.0e-9 * 7850.0
        aluminum_mass = 2000.0e-9 * 2700.0
        self.assertAlmostEqual(report["mass_kg"], steel_mass + aluminum_mass)
        # add_box currently creates each primitive centered at the global origin;
        # material changes affect mass weighting, not geometric placement.
        self.assertAlmostEqual(report["center_of_mass_mm"][0], 0.0, places=7)
        self.assertAlmostEqual(report["center_of_mass_mm"][1], 0.0, places=7)
        self.assertAlmostEqual(report["center_of_mass_mm"][2], 0.0, places=7)


    def test_imported_step_bodies_support_individual_material_assignments(self):
        from farsicad.kernel import OpenCascadeKernel
        source_kernel = OpenCascadeKernel()
        source = Document("STEP source with multiple bodies")
        source.add_box(10, 10, 10)
        source.add_box(20, 10, 10)
        with tempfile.TemporaryDirectory() as folder:
            step_path = Path(folder) / "two_bodies.step"
            source_kernel.export_step(source, step_path)
            imported_doc = Document("Material assignment per STEP body")
            imported = imported_doc.add_imported_step(step_path)
            imported_doc.set_material(imported.id, material="steel", body_index=0)
            imported_doc.set_material(imported.id, material="aluminum", body_index=1)
            report = OpenCascadeKernel().document_mass_properties(imported_doc)
        self.assertEqual(report["body_count"], 2)
        self.assertTrue(report["mass_assigned"])
        self.assertEqual([body["body_index"] for body in report["bodies"]], [0, 1])
        self.assertEqual([body["material"] for body in report["bodies"]],
                         ["فولاد کربنی", "آلومینیوم"])
        expected = 1000.0e-9 * 7850.0 + 2000.0e-9 * 2700.0
        self.assertAlmostEqual(report["mass_kg"], expected)

    def test_step_body_materials_persist_support_undo_redo_and_fallback(self):
        from farsicad.kernel import OpenCascadeKernel

        source_kernel = OpenCascadeKernel()
        source = Document("STEP source for material persistence")
        source.add_box(10, 10, 10)
        source.add_box(20, 10, 10)
        with tempfile.TemporaryDirectory() as folder:
            step_path = Path(folder) / "two_bodies.step"
            source_kernel.export_step(source, step_path)

            doc = Document("STEP body material persistence")
            imported = doc.add_imported_step(step_path)
            doc.set_material(imported.id, material="steel")
            doc.set_material(imported.id, material="aluminum", body_index=1)

            self.assertEqual(imported.parameters["body_materials"],
                             {"1": {"material": "aluminum"}})
            kernel = OpenCascadeKernel()
            report = kernel.document_mass_properties(doc)
            self.assertEqual([body["material"] for body in report["bodies"]],
                             ["فولاد کربنی", "آلومینیوم"])

            self.assertTrue(doc.undo())
            restored = doc.get_feature(imported.id)
            self.assertNotIn("body_materials", restored.parameters)
            fallback_report = kernel.document_mass_properties(doc)
            self.assertEqual([body["material"] for body in fallback_report["bodies"]],
                             ["فولاد کربنی", "فولاد کربنی"])

            self.assertTrue(doc.redo())
            redone_report = kernel.document_mass_properties(doc)
            self.assertEqual([body["material"] for body in redone_report["bodies"]],
                             ["فولاد کربنی", "آلومینیوم"])

            saved = Path(folder) / "materials.fcd"
            doc.save(saved)
            loaded = Document.load(saved)
            loaded_feature = loaded.get_feature(imported.id)
            self.assertEqual(loaded_feature.parameters["body_materials"],
                             {"1": {"material": "aluminum"}})
            loaded_report = kernel.document_mass_properties(loaded)
            self.assertEqual([body["material"] for body in loaded_report["bodies"]],
                             ["فولاد کربنی", "آلومینیوم"])
            self.assertAlmostEqual(loaded_report["mass_kg"],
                                   1000.0e-9 * 7850.0 + 2000.0e-9 * 2700.0)

    def test_step_body_material_density_and_clear_fallback(self):
        from farsicad.kernel import OpenCascadeKernel
        source_kernel = OpenCascadeKernel()
        source = Document("STEP source for body density")
        source.add_box(10, 10, 10)
        source.add_box(20, 10, 10)
        with tempfile.TemporaryDirectory() as folder:
            step_path = Path(folder) / "two_bodies.step"
            source_kernel.export_step(source, step_path)
            doc = Document("STEP body density and clear")
            imported = doc.add_imported_step(step_path)
            doc.set_material(imported.id, density_kg_m3=1000.0)
            doc.set_material(imported.id, density_kg_m3=2700.0, body_index=1)
            kernel = OpenCascadeKernel()
            report = kernel.document_mass_properties(doc)
            self.assertAlmostEqual(report["mass_kg"], 1000.0e-9 * 1000.0 + 2000.0e-9 * 2700.0)

            # Clearing the body-specific override restores feature-level density.
            doc.set_material(imported.id, body_index=1)
            self.assertEqual(imported.parameters["body_materials"], {})
            cleared_report = kernel.document_mass_properties(doc)
            self.assertAlmostEqual(cleared_report["mass_kg"], 3000.0e-9 * 1000.0)

    def test_step_body_material_assignment_rejects_out_of_range_index_in_report(self):
        from farsicad.kernel import OpenCascadeKernel
        source_kernel = OpenCascadeKernel()
        source = Document("STEP source for body index validation")
        source.add_box(10, 10, 10)
        source.add_box(20, 10, 10)
        with tempfile.TemporaryDirectory() as folder:
            step_path = Path(folder) / "two_bodies.step"
            source_kernel.export_step(source, step_path)
            doc = Document("STEP body index validation")
            imported = doc.add_imported_step(step_path)
            doc.set_material(imported.id, material="steel", body_index=2)
            with self.assertRaisesRegex(ValueError, "شماره بدنه.*وجود ندارد"):
                OpenCascadeKernel().document_mass_properties(doc)

    def test_body_material_index_is_only_valid_for_imported_step(self):
        doc = Document("Body material validation")
        box = doc.add_box(10, 10, 10)
        with self.assertRaises(ValueError):
            doc.set_material(box.id, material="steel", body_index=0)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "part.step"
            path.write_bytes(b"STEP payload")
            imported = doc.add_imported_step(path)
            for invalid in (-1, True, 1.5, "0"):
                with self.assertRaises(ValueError):
                    doc.set_material(imported.id, material="steel", body_index=invalid)

    def test_document_mass_report_handles_unassigned_bodies_without_guessing_mass(self):
        from farsicad.kernel import OpenCascadeKernel
        doc = Document("Partially assigned materials")
        assigned = doc.add_box(10, 10, 10)
        doc.set_material(assigned.id, density_kg_m3=1000)
        doc.add_box(20, 10, 10)
        report = OpenCascadeKernel().document_mass_properties(doc)
        self.assertEqual(report["body_count"], 2)
        self.assertFalse(report["mass_assigned"])
        self.assertEqual(report["unassigned_body_count"], 1)
        self.assertNotIn("mass_kg", report)
        self.assertNotIn("center_of_mass_mm", report)
        self.assertIn("mass_kg", report["bodies"][0])
        self.assertNotIn("mass_kg", report["bodies"][1])


    def test_step_body_material_report_rejects_malformed_assignments(self):
        from farsicad.kernel import OpenCascadeKernel
        source_kernel = OpenCascadeKernel()
        source = Document("STEP source for invalid material assignments")
        source.add_box(10, 10, 10)
        with tempfile.TemporaryDirectory() as folder:
            step_path = Path(folder) / "one_body.step"
            source_kernel.export_step(source, step_path)
            cases = (
                ({"0": None}, "تعریف ماده"),
                ({"0": {"material": "steel", "density_kg_m3": 7850}}, "فقط یک ماده"),
                ({"0": {"material": "steel", "unexpected": True}}, "فقط یک ماده"),
            )
            for assignment, message in cases:
                with self.subTest(assignment=assignment):
                    doc = Document("Invalid STEP body material assignment")
                    imported = doc.add_imported_step(step_path)
                    imported.parameters["body_materials"] = assignment
                    with self.assertRaisesRegex(ValueError, message):
                        OpenCascadeKernel().document_mass_properties(doc)


    def test_origin_constrained_sketch_rejects_drag_without_mutating_model_or_history(self):
        doc = Document("Origin constrained sketch drag")
        sketch = doc.add_sketch_rectangle(40.0, 20.0)
        pad = doc.add_extrude(sketch.id, 12.0)
        constraint = doc.add_origin_constraint(sketch.id)
        before_features = doc._state()
        before_pad_profile = list(doc.get_feature(pad.id).profile)
        before_undo = list(doc._undo)
        before_redo = list(doc._redo)

        with self.assertRaisesRegex(ValueError, "قید مبدأ"):
            doc.translate_sketch(sketch.id, 5.0, -3.0)

        self.assertEqual(doc._state(), before_features)
        self.assertEqual(doc._undo, before_undo)
        self.assertEqual(doc._redo, before_redo)
        self.assertEqual(doc.get_feature(sketch.id).constraints[0]["id"], constraint["id"])
        self.assertEqual(doc.get_feature(sketch.id).parameters["center_x"], 0.0)
        self.assertEqual(doc.get_feature(sketch.id).parameters["center_y"], 0.0)
        self.assertEqual(doc.get_feature(pad.id).profile, before_pad_profile)


    def test_offset_rectangle_creates_independent_closed_profile_and_supports_undo_redo(self):
        doc = Document()
        source = doc.add_sketch_rectangle(40.0, 20.0)
        offset = doc.offset_sketch(source.id, 5.0)
        self.assertEqual(offset.kind, "sketch_polygon")
        self.assertEqual(len(offset.profile), 4)
        self.assertAlmostEqual(max(p[0] for p in offset.profile)-min(p[0] for p in offset.profile), 50.0)
        self.assertAlmostEqual(max(p[1] for p in offset.profile)-min(p[1] for p in offset.profile), 30.0)
        self.assertIsNone(offset.source_id)
        self.assertTrue(doc.undo())
        with self.assertRaises(KeyError):
            doc.get_feature(offset.id)
        self.assertTrue(doc.redo())
        self.assertEqual(doc.get_feature(offset.id).profile, offset.profile)

    def test_offset_circle_and_polygon_geometry(self):
        doc = Document()
        circle = doc.add_sketch_circle(10.0)
        expanded = doc.offset_sketch(circle.id, 2.5)
        self.assertAlmostEqual(expanded.parameters["x"], 12.5)
        polygon = doc.add_sketch_polygon(6, 20.0)
        inward = doc.offset_sketch(polygon.id, -2.0)
        self.assertEqual(len(inward.profile), 6)
        original_area = abs(sum(polygon.profile[i][0]*polygon.profile[(i+1)%6][1] -
                                polygon.profile[(i+1)%6][0]*polygon.profile[i][1] for i in range(6)))
        offset_area = abs(sum(inward.profile[i][0]*inward.profile[(i+1)%6][1] -
                              inward.profile[(i+1)%6][0]*inward.profile[i][1] for i in range(6)))
        self.assertLess(offset_area, original_area)

    def test_offset_rejects_open_sketch_zero_distance_and_collapsed_circle(self):
        doc = Document()
        line = doc.add_sketch_line(0.0, 0.0, 10.0, 0.0)
        circle = doc.add_sketch_circle(3.0)
        before = len(doc.features)
        with self.assertRaises(ValueError):
            doc.offset_sketch(line.id, 2.0)
        with self.assertRaises(ValueError):
            doc.offset_sketch(circle.id, 0.0)
        with self.assertRaises(ValueError):
            doc.offset_sketch(circle.id, -4.0)
        self.assertEqual(len(doc.features), before)

    def test_parallel_line_relation_preserves_length_and_supports_undo_redo(self):
        doc = Document()
        first = doc.add_sketch_line(0, 0, 3, 4)
        second = doc.add_sketch_line(2, 2, 8, 2)
        constraint = doc.add_line_relation_constraint(first.id, second.id, "parallel")
        p = doc.get_feature(first.id).parameters
        self.assertAlmostEqual(math.hypot(p["end_x"]-p["start_x"], p["end_y"]-p["start_y"]), 5.0)
        self.assertAlmostEqual(p["end_y"], p["start_y"])
        self.assertEqual(doc.get_feature(first.id).constraints[-1]["target_id"], second.id)
        self.assertTrue(doc.undo())
        self.assertEqual(doc.get_feature(first.id).parameters["end_y"], 4.0)
        self.assertTrue(doc.redo())
        self.assertEqual(doc.get_feature(first.id).constraints[-1]["id"], constraint["id"])

    def test_perpendicular_relation_and_invalid_pair_validation(self):
        doc = Document()
        first = doc.add_sketch_line(0, 0, 4, 0)
        second = doc.add_sketch_line(1, 1, 1, 6)
        original = dict(first.parameters)
        doc.add_line_relation_constraint(first.id, second.id, "perpendicular")
        p = doc.get_feature(first.id).parameters
        dx, dy = p["end_x"]-p["start_x"], p["end_y"]-p["start_y"]
        second_dx, second_dy = 1-1, 6-1
        self.assertAlmostEqual(dx*second_dx + dy*second_dy, 0.0)
        self.assertAlmostEqual(math.hypot(dx, dy), 4.0)
        self.assertTrue(doc.undo())
        self.assertEqual(doc.get_feature(first.id).parameters, original)
        self.assertTrue(doc.redo())
        p = doc.get_feature(first.id).parameters
        dx, dy = p["end_x"]-p["start_x"], p["end_y"]-p["start_y"]
        self.assertAlmostEqual(dx*second_dx + dy*second_dy, 0.0)
        with self.assertRaisesRegex(ValueError, "از قبل"):
            doc.add_line_relation_constraint(first.id, second.id, "perpendicular")
        with self.assertRaises(ValueError):
            doc.add_line_relation_constraint(first.id, first.id, "parallel")
        other = doc.add_sketch_line(0, 0, 0, 3, plane="XZ")
        with self.assertRaisesRegex(ValueError, "یک صفحه"):
            doc.add_line_relation_constraint(first.id, other.id, "parallel")
        with self.assertRaises(ValueError):
            doc.add_line_relation_constraint(first.id, second.id, "diagonal")
        different_level = doc.add_sketch_line(0, 0, 3, 0, elevation=2.0)
        with self.assertRaisesRegex(ValueError, "یک صفحه"):
            doc.add_line_relation_constraint(first.id, different_level.id, "parallel")
        non_line = doc.add_sketch_circle(2.0)
        with self.assertRaisesRegex(ValueError, "دو خط"):
            doc.add_line_relation_constraint(first.id, non_line.id, "parallel")

    def test_concentric_circle_relation_preserves_radii_and_supports_undo_redo(self):
        doc = Document()
        first = doc.add_sketch_circle(3.0, center_x=1.0, center_y=2.0)
        second = doc.add_sketch_circle(5.0, center_x=8.0, center_y=-4.0)
        constraint = doc.add_sketch_relation_constraint(first.id, second.id, "concentric")
        p = doc.get_feature(first.id).parameters
        self.assertEqual((p["center_x"], p["center_y"]), (8.0, -4.0))
        self.assertEqual(p["x"], 3.0)
        self.assertEqual(constraint["target_id"], second.id)
        self.assertTrue(doc.undo())
        self.assertEqual(doc.get_feature(first.id).parameters["center_x"], 1.0)
        self.assertTrue(doc.redo())
        self.assertEqual(doc.get_feature(first.id).constraints[-1]["id"], constraint["id"])

    def test_equal_relation_supports_lines_and_circles(self):
        doc = Document()
        first = doc.add_sketch_line(0, 0, 3, 4)
        second = doc.add_sketch_line(10, 10, 10, 18)
        doc.add_sketch_relation_constraint(first.id, second.id, "equal")
        p = doc.get_feature(first.id).parameters
        self.assertAlmostEqual(math.hypot(p["end_x"]-p["start_x"], p["end_y"]-p["start_y"]), 5.0)
        a = doc.add_sketch_circle(2.0, center_x=1.0)
        b = doc.add_sketch_circle(6.0, center_x=9.0)
        doc.add_sketch_relation_constraint(a.id, b.id, "equal")
        self.assertEqual(doc.get_feature(a.id).parameters["x"], 6.0)
        with self.assertRaisesRegex(ValueError, "از قبل"):
            doc.add_sketch_relation_constraint(a.id, b.id, "equal")

    def test_tangent_circle_relation_and_validation(self):
        doc = Document()
        first = doc.add_sketch_circle(2.0, center_x=1.0, center_y=0.0)
        second = doc.add_sketch_circle(3.0, center_x=10.0, center_y=0.0)
        constraint = doc.add_sketch_relation_constraint(first.id, second.id, "tangent")
        p = doc.get_feature(first.id).parameters
        self.assertAlmostEqual(math.hypot(p["center_x"]-10.0, p["center_y"]), 5.0)
        self.assertEqual(constraint["kind"], "tangent")
        with self.assertRaises(ValueError):
            doc.add_sketch_relation_constraint(first.id, first.id, "tangent")
        line = doc.add_sketch_line(0, 0, 4, 0)
        with self.assertRaisesRegex(ValueError, "فقط بین دو دایره"):
            doc.add_sketch_relation_constraint(line.id, second.id, "tangent")
        other = doc.add_sketch_circle(1.0, plane="XZ")
        with self.assertRaisesRegex(ValueError, "یک صفحه"):
            doc.add_sketch_relation_constraint(first.id, other.id, "concentric")

    def test_coincident_constraint_joins_selected_line_endpoints_and_undo_redo(self):
        doc = Document()
        first = doc.add_sketch_line(0, 0, 3, 0)
        second = doc.add_sketch_line(10, 5, 10, 9)
        constraint = doc.add_coincident_constraint(first.id, "end", second.id, "start")
        p = doc.get_feature(first.id).parameters
        self.assertEqual((p["end_x"], p["end_y"]), (10.0, 5.0))
        self.assertEqual(constraint["kind"], "coincident")
        self.assertTrue(doc.undo())
        self.assertEqual(doc.get_feature(first.id).parameters["end_x"], 3.0)
        self.assertTrue(doc.redo())
        self.assertEqual(doc.get_feature(first.id).constraints[-1]["id"], constraint["id"])
        with self.assertRaisesRegex(ValueError, "از قبل"):
            doc.add_coincident_constraint(first.id, "end", second.id, "start")

    def test_coincident_constraint_rejects_invalid_or_zero_length_pairs(self):
        doc = Document()
        first = doc.add_sketch_line(0, 0, 3, 0)
        other_plane = doc.add_sketch_line(0, 0, 0, 2, plane="XZ")
        with self.assertRaisesRegex(ValueError, "یک صفحه"):
            doc.add_coincident_constraint(first.id, "start", other_plane.id, "start")
        with self.assertRaises(ValueError):
            doc.add_coincident_constraint(first.id, "start", first.id, "end")
        with self.assertRaises(ValueError):
            doc.add_coincident_constraint(first.id, "middle", other_plane.id, "start")
        target = doc.add_sketch_line(3, 0, 3, 3)
        with self.assertRaisesRegex(ValueError, "طول صفر"):
            doc.add_coincident_constraint(first.id, "start", target.id, "start")

    def test_line_angle_constraint_preserves_length_and_supports_undo_redo(self):
        doc = Document()
        line = doc.add_sketch_line(1, 2, 4, 6)
        constraint = doc.add_line_angle_constraint(line.id, 90)
        p = doc.get_feature(line.id).parameters
        self.assertAlmostEqual(math.hypot(p["end_x"]-1, p["end_y"]-2), 5.0)
        self.assertAlmostEqual(p["end_x"], 1.0)
        self.assertAlmostEqual(p["end_y"], 7.0)
        self.assertEqual(constraint["value_degrees"], 90.0)
        self.assertTrue(doc.undo())
        self.assertEqual(doc.get_feature(line.id).parameters["end_x"], 4.0)
        self.assertTrue(doc.redo())
        self.assertEqual(doc.get_feature(line.id).constraints[-1]["kind"], "angle")
        with self.assertRaisesRegex(ValueError, "از قبل"):
            doc.add_line_angle_constraint(line.id, 45)
        with self.assertRaises(ValueError):
            doc.add_line_angle_constraint(line.id, float("nan"))

    def test_line_length_constraint_preserves_direction_and_supports_undo_redo(self):
        doc = Document()
        line = doc.add_sketch_line(2, 3, 5, 7)
        constraint = doc.add_line_length_constraint(line.id, 10)
        p = doc.get_feature(line.id).parameters
        self.assertAlmostEqual(math.hypot(p["end_x"]-2, p["end_y"]-3), 10.0)
        self.assertAlmostEqual((p["end_y"]-3)/(p["end_x"]-2), 4/3)
        self.assertEqual(constraint["value"], 10.0)
        self.assertTrue(doc.undo())
        self.assertAlmostEqual(doc.get_feature(line.id).parameters["end_x"], 5.0)
        self.assertTrue(doc.redo())
        self.assertEqual(doc.get_feature(line.id).constraints[-1]["kind"], "length")
        with self.assertRaisesRegex(ValueError, "از قبل"):
            doc.add_line_length_constraint(line.id, 5)
        with self.assertRaises(ValueError):
            doc.add_line_length_constraint(line.id, 0)

    def test_horizontal_line_constraint_updates_geometry_and_undo_redo(self):
        doc = Document()
        line = doc.add_sketch_line(1.0, 2.0, 8.0, 9.0)
        constraint = doc.add_line_orientation_constraint(line.id, "horizontal")
        updated = doc.get_feature(line.id)
        self.assertEqual(updated.parameters["end_y"], 2.0)
        self.assertEqual(updated.constraints[-1]["kind"], "horizontal")
        self.assertTrue(doc.undo())
        self.assertEqual(doc.get_feature(line.id).parameters["end_y"], 9.0)
        self.assertTrue(doc.redo())
        self.assertEqual(doc.get_feature(line.id).constraints[-1]["id"], constraint["id"])

    def test_vertical_line_constraint_updates_geometry_and_validates_duplicates(self):
        doc = Document()
        line = doc.add_sketch_line(-3.0, 4.0, 7.0, 12.0, plane="XZ")
        doc.add_line_orientation_constraint(line.id, "vertical")
        updated = doc.get_feature(line.id)
        self.assertEqual(updated.parameters["end_x"], -3.0)
        with self.assertRaisesRegex(ValueError, "از قبل"):
            doc.add_line_orientation_constraint(line.id, "vertical")
        with self.assertRaises(ValueError):
            doc.add_line_orientation_constraint(line.id, "diagonal")
        with self.assertRaises(ValueError):
            doc.add_line_orientation_constraint(doc.add_sketch_circle(5).id, "horizontal")



if __name__ == "__main__":
    unittest.main()
