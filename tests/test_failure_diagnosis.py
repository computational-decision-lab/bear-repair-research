"""Guard failure mechanism attribution and trace provenance."""

import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from diagnose_reserved23_failures_v1 import build_report, classify


def row(status: str, reason: str, patch_files=None):
    return {
        "instance_id": "rich_3067",
        "policy": "fixed",
        "status": status,
        "patch_files": patch_files or [],
        "decision": {"reason": reason},
        "screen": {},
    }


class FailureDiagnosisTests(unittest.TestCase):
    def test_scratch_syntax_error_does_not_override_accepted_endpoint(self):
        mechanism, _ = classify(
            row("accepted", "External checks pass; retained debug_regex.py contains invalid syntax."),
            {"agent_patch": "diff --git a/rich/markup.py b/rich/markup.py"},
            {"steps": []},
        )
        self.assertEqual(mechanism, "accepted_endpoint")

    def test_agent_induced_source_syntax_error_is_a_repair_failure(self):
        mechanism, evidence = classify(
            row(
                "rejected",
                "Independent import fails with SyntaxError in the edited source; agent-induced failure.",
                ["fastapi/sse.py"],
            ),
            {"agent_patch": "diff --git a/fastapi/sse.py b/fastapi/sse.py"},
            {"steps": []},
        )
        self.assertEqual(mechanism, "agent_induced_source_breakage")
        self.assertIn("source_import_or_syntax_failure_reported", evidence)

    def test_report_binds_each_record_to_raw_result_and_trace_hash(self):
        root = Path(__file__).resolve().parents[1]
        report = build_report(root / "results/architecture_v1/reserved23_failure_mechanisms_test.json")
        try:
            self.assertEqual(len(report["records"]), 92)
            first = report["records"][0]
            raw = root / first["raw_result_path"]
            trace = root / first["trace_path"]
            self.assertEqual(first["raw_result_sha256"], hashlib.sha256(raw.read_bytes()).hexdigest())
            self.assertEqual(first["trace_sha256"], hashlib.sha256(trace.read_bytes()).hexdigest())
        finally:
            (root / "results/architecture_v1/reserved23_failure_mechanisms_test.json").unlink()


if __name__ == "__main__":
    unittest.main()
