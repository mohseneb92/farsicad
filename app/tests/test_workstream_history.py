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
