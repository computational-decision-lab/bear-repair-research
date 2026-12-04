"""Tests for conservative timing extraction from official ATIF traces."""

import json
from pathlib import Path
import sys
import tempfile
import unittest
import hashlib

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from analyze_trace_timing import extract


def native_trace(path="fastapi/routing.py", *, status="ok", call_elapsed=3.0,
                 observation_elapsed=3.4):
    return {
        "schema_version": "ATIF-v1.7",
        "steps": [
            {"step_id": 1, "source": "agent", "tool_calls": [{
                "tool_call_id": "edit-1", "function_name": "write_file",
                "arguments": {"filepath": path, "content": "updated"},
                "extra": {"elapsed_s": call_elapsed},
            }]},
            {"step_id": 2, "source": "tool", "observation": {
                "tool_call_id": "edit-1", "content": json.dumps({"status": status}),
                "extra": {"elapsed_s": observation_elapsed},
            }},
        ],
    }


class TraceTimingTests(unittest.TestCase):
    def test_native_source_edit_reports_completion_observation_and_interval(self):
        result = extract(native_trace(), {"instance_id": "fastapi_123", "agent_patch": ""})
        self.assertEqual(result["first_successful_repo_source_edit_elapsed_s"], 3.4)
        self.assertEqual(result["first_successful_repo_source_edit"]["edit_elapsed_interval_s"], [3.0, 3.4])
        self.assertEqual(result["first_successful_repo_source_edit"]["paths"], ["fastapi/routing.py"])

    def test_scratch_and_test_edits_are_not_repository_source_edits(self):
        for path in ["reproduce_issue.py", "tests/test_routing.py"]:
            with self.subTest(path=path):
                result = extract(native_trace(path), {"instance_id": "fastapi_123", "agent_patch": ""})
                self.assertIsNone(result["first_successful_repo_source_edit_elapsed_s"])
                self.assertTrue(result["no_successful_repo_source_edit_observed"])

    def test_failed_or_unmatched_edit_does_not_count(self):
        result = extract(native_trace(status="error"), {"instance_id": "fastapi_123", "agent_patch": ""})
        self.assertEqual(result["successful_repo_source_edits"], [])
        trace = native_trace()
        trace["steps"].pop()
        result = extract(trace, {"instance_id": "fastapi_123", "agent_patch": ""})
        self.assertEqual(result["successful_repo_source_edits"], [])
        self.assertEqual(result["unmatched_calls"], 1)

    def test_structured_runtime_edit_is_extracted_from_skill_wrapper(self):
        trace = {
            "schema_version": "ATIF-v1.7",
            "steps": [
                {"step_id": 1, "source": "agent", "tool_calls": [{
                    "tool_call_id": "runtime-1", "function_name": "run_skill_script",
                    "arguments": {"skill_name": "bear-runtime", "file_path": "scripts/runtime.py",
                                  "args": {"op": "edit", "path": "src/requests/sessions.py"}},
                    "extra": {"elapsed_s": 10.0},
                }]},
                {"step_id": 2, "source": "tool", "observation": {
                    "tool_call_id": "runtime-1",
                    "content": json.dumps({"status": "success", "stdout": json.dumps({
                        "status": "ok", "changed": True, "path": "src/requests/sessions.py",
                        "execution": {"operation": "edit"},
                    })}),
                    "extra": {"elapsed_s": 10.5},
                }},
            ],
        }
        result = extract(trace, {"instance_id": "requests_123", "agent_patch": ""})
        self.assertEqual(result["first_successful_repo_source_edit_elapsed_s"], 10.5)
        self.assertEqual(result["first_successful_repo_source_edit"]["evidence"], "structured_runtime_edit")

    def test_generic_shell_write_is_flagged_but_not_claimed_as_source_edit(self):
        trace = {
            "schema_version": "ATIF-v1.7",
            "steps": [
                {"step_id": 1, "source": "agent", "tool_calls": [{
                    "tool_call_id": "shell-1", "function_name": "run_command",
                    "arguments": {"command": "cat <<EOF > rich/table.py\\n# patch\\nEOF"},
                    "extra": {"elapsed_s": 2.0},
                }], "observation": {"tool_call_id": "shell-1", "content": "{\"status\":\"ok\"}",
                                    "extra": {"elapsed_s": 2.3}}},
            ],
        }
        result = extract(trace, {"instance_id": "rich_123", "agent_patch": ""})
        self.assertIsNone(result["first_successful_repo_source_edit_elapsed_s"])
        self.assertEqual(result["unstructured_shell_edit_candidates"][0]["step_id"], 1)

        trace["steps"][0]["tool_calls"][0]["arguments"]["command"] = (
            "python3 -c \"open('rich/table.py', 'w').write('x')\""
        )
        result = extract(trace, {"instance_id": "rich_123", "agent_patch": ""})
        self.assertIsNone(result["first_successful_repo_source_edit_elapsed_s"])
        self.assertEqual(result["unstructured_shell_edit_candidates"][0]["step_id"], 1)

    def test_file_hashes_bind_exact_input_bytes_including_whitespace(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            trace_path = root / "trace.json"
            raw_path = root / "per_run.json"
            trace_bytes = b'{ "schema_version": "ATIF-v1.7", "steps": [] }\n'
            raw_bytes = b'{"instance_id":"rich_123","agent_patch":""}\n\n'
            trace_path.write_bytes(trace_bytes)
            raw_path.write_bytes(raw_bytes)
            result = extract(json.loads(trace_bytes), json.loads(raw_bytes),
                             trace_path=trace_path, raw_result_path=raw_path)
            self.assertEqual(result["trace_file_sha256"], hashlib.sha256(trace_bytes).hexdigest())
            self.assertEqual(result["raw_result_sha256"], hashlib.sha256(raw_bytes).hexdigest())

if __name__ == "__main__":
    unittest.main()
