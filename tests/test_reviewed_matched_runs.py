import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from scripts.build_reviewed_matched_runs import build


class ReviewedMatchedRunsTests(unittest.TestCase):
    def test_binds_review_and_preserves_patch_payload_fields(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            raw_path = root / "run.json"
            trace_path = root / "trace.json"
            runs_path = root / "runs.json"
            review_path = root / "review.json"
            raw_path.write_text(json.dumps({"instance_id": "rich_1", "policy": "matched_control",
                                            "status": "rejected", "agent_patch": "diff --git a/rich/a.py b/rich/a.py\n"}))
            trace_path.write_text("{}")
            runs_path.write_text(json.dumps([{"instance_id": "rich_1", "policy": "matched_control",
                                              "status": "rejected", "patch_chars": 33}]))
            review_path.write_text(json.dumps({"records": [{
                "instance_id": "rich_1", "policy": "matched_control", "reviewed": True,
                "review_complete": True, "review_basis": "checked",
                "raw_result_path": str(raw_path), "trace_path": str(trace_path),
                "raw_result_sha256": hashlib.sha256(raw_path.read_bytes()).hexdigest(),
                "trace_sha256": hashlib.sha256(trace_path.read_bytes()).hexdigest(),
                "successful_repo_source_edit_observed": False,
                "successful_repo_source_edit_files": [],
                "first_successful_repo_source_edit_elapsed_s": None,
                "within_120s_first_edit": False, "protected_edit_attempts": [],
                "reproducer_edit_attempts": [], "shell_edit_candidates": [],
                "infrastructure_failure": False,
            }]}))

            rows = build(runs_path, review_path)

            self.assertEqual(rows[0]["patch_chars"], 33)
            self.assertEqual(rows[0]["raw_result_sha256"], hashlib.sha256(raw_path.read_bytes()).hexdigest())
            self.assertTrue(rows[0]["reviewed"])

    def test_rejects_changed_raw_bytes_after_review(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            raw_path = root / "run.json"
            trace_path = root / "trace.json"
            runs_path = root / "runs.json"
            review_path = root / "review.json"
            raw_path.write_text("{}")
            trace_path.write_text("{}")
            runs_path.write_text(json.dumps([{"instance_id": "rich_1", "policy": "matched_control"}]))
            review_path.write_text(json.dumps({"records": [{
                "instance_id": "rich_1", "policy": "matched_control", "reviewed": True,
                "raw_result_path": str(raw_path), "trace_path": str(trace_path),
                "raw_result_sha256": "wrong", "trace_sha256": hashlib.sha256(trace_path.read_bytes()).hexdigest(),
            }]}))

            with self.assertRaisesRegex(ValueError, "raw-result hash mismatch"):
                build(runs_path, review_path)


if __name__ == "__main__":
    unittest.main()
