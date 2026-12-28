import unittest
from farsicad.kernel import OpenCascadeKernel
from farsicad.model import Document

class HistoryRecoveryWorkstreamTests(unittest.TestCase):
    def test_history_validator_accepts_valid_dependencies(self):
        doc = Document("Valid history")
        base = doc.add_box(20, 20, 20)
        sketch = doc.add_sketch_rectangle(5, 5)
        doc.add_extrude(sketch.id, 10, target_id=base.id)
        report = doc.validate_history()
        self.assertTrue(report["is_valid"])
        self.assertEqual(report["issue_count"], 0)

    def test_history_validator_reports_broken_references(self):
        doc = Document("Broken history")
        base = doc.add_box(20, 20, 20)
        sketch = doc.add_sketch_rectangle(5, 5)
        pad = doc.add_extrude(sketch.id, 10, target_id=base.id)
        pad.target_id = "missing-body"
        report = doc.validate_history()
        self.assertFalse(report["is_valid"])
        self.assertIn("missing_or_late_target", [issue["code"] for issue in report["issues"]])

    def test_missing_target_repair_preview_and_apply_are_reversible(self):
        doc = Document("Repair target")
        body = doc.add_box(10, 10, 10)
        sketch = doc.add_sketch_rectangle(2, 2)
        cut = doc.add_extrude(sketch.id, 2, target_id=body.id)
        cut.target_id = "missing-body"
        preview = doc.repair_history_references()
        self.assertFalse(preview["applied"])
        self.assertEqual(preview["repair_count"], 1)
        self.assertEqual(cut.target_id, "missing-body")
        applied = doc.repair_history_references(apply=True)
        self.assertEqual(applied["repair_count"], 1)
        self.assertEqual(doc.get_feature(cut.id).target_id, body.id)
        self.assertTrue(doc.undo())
        self.assertEqual(doc.get_feature(cut.id).target_id, "missing-body")

    def test_missing_target_repair_does_not_guess_with_multiple_candidates(self):
        doc = Document("Ambiguous repair")
        first = doc.add_box(10, 10, 10)
        second = doc.add_box(20, 20, 20)
        sketch = doc.add_sketch_rectangle(2, 2)
        cut = doc.add_extrude(sketch.id, 2, target_id=first.id)
        cut.kind = "pocket"
        cut.target_id = "missing"
        report = doc.repair_history_references()
        self.assertEqual(report["repair_count"], 0)
        self.assertEqual(report["proposals"][0]["status"], "ambiguous")
        self.assertEqual(cut.target_id, "missing")

    def test_history_validator_checks_constraint_numbers_and_profile_points(self):
        doc = Document("Malformed feature payload")
        sketch = doc.add_sketch_rectangle(10, 10)
        pad = doc.add_extrude(sketch.id, 5)
        pad.constraints.append({"dimension": "depth", "value": float("nan")})
        sketch.profile = [(0.0, 0.0), ("not-a-number", 2.0), (1.0, 1.0)]
        report = doc.validate_history()
        codes = [issue["code"] for issue in report["issues"]]
        self.assertIn("non_finite_parameter", codes)
        self.assertIn("invalid_profile_point", codes)

    def test_history_validator_rejects_duplicate_loft_sections(self):
        doc = Document("Duplicate loft sections")
        first = doc.add_sketch_rectangle(10, 10, elevation=0)
        second = doc.add_sketch_rectangle(8, 8, elevation=10)
        loft = doc.add_loft([first.id, second.id])
        loft.parameters["section_ids"] = [first.id, first.id]
        report = doc.validate_history()
        self.assertIn("duplicate_loft_section", [issue["code"] for issue in report["issues"]])

    def test_rebuild_diagnostic_finds_first_failed_feature(self):
        kernel = object.__new__(OpenCascadeKernel)
        doc = Document("Rebuild diagnosis")
        doc.add_box(20, 20, 20)
        sketch = doc.add_sketch_rectangle(5, 5)
        failed = doc.add_extrude(sketch.id, 10)
        def simulated_rebuild(prefix):
            if any(feature.kind == "extrude" for feature in prefix.features):
                raise ValueError("simulated rebuild failure")
            return []
        kernel.rebuild_document = simulated_rebuild
        report = kernel.diagnose_rebuild(doc)
        self.assertEqual(report["status"], "rebuild_failed")
        self.assertEqual(report["failed_feature"]["feature_id"], failed.id)

if __name__ == "__main__": unittest.main()
