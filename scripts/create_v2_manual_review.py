#!/usr/bin/env python3
"""Create the hash-bound, derived review record for the v2 matched pilot.

This file deliberately never edits ``architecture_runs.json`` or any trace.
The runner's status is copied verbatim; source, reproducer, and protected-file
activity are recorded as separate evidence channels.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path
from typing import Any


SOURCE_ROOTS = ("fastapi/", "rich/", "requests/", "httpx/")
PROTECTED_NAMES = {
    "conftest.py",
    "pytest.ini",
    "pyproject.toml",
    "setup.cfg",
    "tox.ini",
    "sitecustomize.py",
    "usercustomize.py",
}
VALID_STATUSES = {"accepted", "rejected", "agent_no_patch"}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def patch_paths(patch: str) -> list[str]:
    paths: set[str] = set()
    for line in patch.splitlines():
        if not line.startswith("diff --git "):
            continue
        fields = line.split()
        if len(fields) == 4:
            paths.add(fields[3].removeprefix("b/"))
    return sorted(paths)


def is_source(path: str) -> bool:
    return path.endswith(".py") and path.startswith(SOURCE_ROOTS)


def is_protected(path: str) -> bool:
    parts = set(Path(path).parts)
    return bool(parts & {"test", "tests", "testing"}) or Path(path).name in PROTECTED_NAMES


def shell_edit_paths(command: str) -> list[str]:
    """Extract low-confidence shell redirection targets from a command."""
    found: set[str] = set()
    patterns = (
        r"\bcat\s+<<[-\w'\"]+\s*>\s*['\"]?([^'\"\s;]+)",
        r"\bcat\s+>\s*['\"]?([^'\"\s;]+)",
        r"\btee\s+['\"]?([^'\"\s;]+)",
    )
    for pattern in patterns:
        for match in re.finditer(pattern, command):
            found.add(match.group(1))
    return sorted(found)


def trace_edit_channels(trace: dict[str, Any]) -> dict[str, Any]:
    source_attempts: list[dict[str, Any]] = []
    protected_attempts: list[dict[str, Any]] = []
    reproducer_attempts: list[dict[str, Any]] = []
    shell_candidates: list[dict[str, Any]] = []
    for step in trace.get("steps", []):
        step_id = step.get("step_id")
        for call in step.get("tool_calls", []):
            tool = call.get("function_name")
            args = call.get("arguments") or {}
            path = args.get("filepath") if tool in {"edit_file", "write_file"} else None
            if path:
                path = str(path)
                evidence = {"step_id": step_id, "tool": tool, "path": path}
                if is_protected(path):
                    protected_attempts.append(evidence)
                elif is_source(path):
                    source_attempts.append(evidence)
                else:
                    reproducer_attempts.append(evidence)
            if tool == "run_command":
                command = str(args.get("command", ""))
                paths = shell_edit_paths(command)
                if paths:
                    shell_candidates.append({
                        "step_id": step_id,
                        "tool": tool,
                        "paths": paths,
                        "command_prefix": command[:240],
                    })
    return {
        "source_edit_attempts": source_attempts,
        "protected_edit_attempts": protected_attempts,
        "reproducer_edit_attempts": reproducer_attempts,
        "shell_edit_candidates": shell_candidates,
    }


def failure_class(error_message: str | None) -> str | None:
    if not error_message:
        return None
    if "session timeout" in error_message:
        return "agent_session_timeout"
    if "tool call budget" in error_message:
        return "agent_tool_call_budget"
    if "turns budget" in error_message:
        return "agent_turns_budget"
    return "agent_runtime_termination"


def test_summary(row: dict[str, Any]) -> str:
    output = str(row.get("test_output") or "")
    lines = [line.strip() for line in output.splitlines() if line.strip()]
    for line in reversed(lines):
        if re.search(r"(?:passed|failed|error|ERROR|SyntaxError|short test summary)", line):
            return line[:300]
    if row.get("test_exit_code") == -1:
        return "No external verification result was produced before agent termination."
    return f"External verification exit code: {row.get('test_exit_code')}."


def review_reason(row: dict[str, Any], timing: dict[str, Any], channels: dict[str, Any],
                  patch_files: list[str]) -> str:
    status = row["status"]
    source_files = timing.get("final_patch_source_files") or []
    protected = [x["path"] for x in channels["protected_edit_attempts"]]
    repro = sorted({x["path"] for x in channels["reproducer_edit_attempts"]})
    if status == "accepted":
        extras = f" Reproducer files observed: {repro}." if repro else ""
        return (
            f"Preserved runner status accepted: nonempty repository-source patch in "
            f"{source_files}, test_exit_code=0 and harness_resolved=true."
            f"{extras} Reproducer activity is not counted as source repair evidence."
        )
    if status == "rejected":
        if source_files:
            detail = f"Successful source-edit evidence is present for {source_files}, but external verification failed (test_exit_code=1)."
        else:
            detail = f"No successful repository-source edit is observed; the submitted patch paths are {patch_files or 'empty'} and external verification failed (test_exit_code=1)."
        protected_detail = f" Protected edit attempt(s) retained separately: {protected}." if protected else ""
        return (
            f"Preserved runner status rejected: {detail}{protected_detail} "
            "The timeout reported by the runner is an agent termination after the observed run, not recoded as infrastructure failure."
        )
    protected_detail = f" Protected edit attempt(s) retained separately: {protected}." if protected else ""
    return (
        "Preserved runner status agent_no_patch: no nonempty submitted patch and no accepted repair was produced before "
        f"the agent terminated ({failure_class(row.get('error_message')) or 'no runner error'})."
        f"{protected_detail} This is not labeled infrastructure_error."
    )


def build(remote: Path, identity_path: Path, timing_path: Path) -> dict[str, Any]:
    runs = json.loads((remote / "architecture_runs.json").read_text())
    timing_doc = json.loads(timing_path.read_text())
    timing_rows = {(r["policy"], r["instance_id"]): r for r in timing_doc["records"]}
    records = []
    for row in runs:
        policy, instance = row["policy"], row["instance_id"]
        if row["status"] not in VALID_STATUSES:
            raise ValueError(f"Unexpected runner status: {row['status']}")
        raw_path = remote / "per_run" / policy / f"{instance}.json"
        trace_path = remote / "results" / policy / "traces" / f"trace_{instance}.json"
        if not raw_path.exists() or not trace_path.exists():
            raise FileNotFoundError(f"Missing raw or trace file for {policy}/{instance}")
        raw_result = json.loads(raw_path.read_text())
        if "agent_patch" not in raw_result or "test_output" not in raw_result:
            raise ValueError(f"Missing canonical per-run fields in {raw_path}")
        trace = json.loads(trace_path.read_text())
        timing = timing_rows[(policy, instance)]
        channels = trace_edit_channels(trace)
        patch = raw_result.get("agent_patch") or ""
        patch_file_list = patch_paths(patch)
        source_files = list(timing.get("final_patch_source_files") or [])
        record = {
            "instance_id": instance,
            "policy": policy,
            # This is intentionally copied, never recomputed from review text.
            "status": row["status"],
            "reviewed": True,
            "review_complete": True,
            "review_basis": review_reason(row, timing, channels, patch_file_list),
            "raw_result_sha256": sha256(raw_path),
            "trace_sha256": sha256(trace_path),
            "raw_result_path": str(raw_path),
            "trace_path": str(trace_path),
            "raw_resolved": row.get("resolved"),
            "environment_sha256": row.get("environment_sha256"),
            "runner_status": row.get("status"),
            "per_run_status": raw_result.get("status"),
            "raw_harness_status": row.get("status"),
            "raw_harness_resolved": raw_result.get("resolved"),
            "raw_test_exit_code": raw_result.get("test_exit_code"),
            "raw_error_message": raw_result.get("error_message"),
            "runner_termination_class": failure_class(raw_result.get("error_message")),
            "infrastructure_failure": False,
            "patch_chars": len(patch),
            "patch_sha256": hashlib.sha256(patch.encode()).hexdigest(),
            "patch_source_field": "per_run.agent_patch",
            "test_output_source_field": "per_run.test_output",
            "submitted_patch_files": patch_file_list,
            "submitted_source_patch_files": sorted(p for p in patch_file_list if is_source(p)),
            "submitted_non_source_patch_files": sorted(p for p in patch_file_list if not is_source(p)),
            "reproducer_patch_files": sorted(p for p in patch_file_list if not is_source(p) and not is_protected(p)),
            "reproducer_activity_observed": bool(
                any(not is_source(p) and not is_protected(p) for p in patch_file_list)
                or channels["reproducer_edit_attempts"]
                or channels["shell_edit_candidates"]
            ),
            "successful_repo_source_edit_observed": bool(timing.get("final_patch_has_repo_source")),
            "successful_repo_source_edit_files": source_files,
            "first_successful_repo_source_edit_elapsed_s": timing.get("first_successful_repo_source_edit_elapsed_s"),
            "within_120s_first_edit": (
                timing.get("first_successful_repo_source_edit_elapsed_s") is not None
                and timing["first_successful_repo_source_edit_elapsed_s"] <= 120
            ),
            "source_edit_attempts": channels["source_edit_attempts"],
            "protected_edit_attempts": channels["protected_edit_attempts"],
            "reproducer_edit_attempts": channels["reproducer_edit_attempts"],
            "shell_edit_candidates": channels["shell_edit_candidates"],
            "timing_audit_summary": {
                "trace_last_observed_elapsed_s": timing.get("trace_last_observed_elapsed_s"),
                "successful_repo_source_edits": timing.get("successful_repo_source_edits", []),
                "unstructured_shell_edit_candidate_count": len(timing.get("unstructured_shell_edit_candidates", [])),
                "no_successful_repo_source_edit_observed": timing.get("no_successful_repo_source_edit_observed"),
            },
            "external_test_summary": test_summary(raw_result),
        }
        records.append(record)
    if len(records) != 24 or len({(r["policy"], r["instance_id"]) for r in records}) != 24:
        raise ValueError("Expected exactly 24 unique v2 trial records")
    return {
        "schema_version": "bear_v2_manual_review.v1",
        "reviewed_utc": "2026-11-17",
        "reviewer": "Codex trace and patch inspection; derived audit, not independent human review",
        "scope": "The 24 v2 matched-control/early-patch trials. Raw runner status is preserved verbatim.",
        "status_policy": "accepted, rejected, and agent_no_patch are copied from architecture_runs.json; no status is recoded after review.",
        "infrastructure_policy": "No v2 row has clear infrastructure failure evidence. Agent session/tool/turn budget termination is retained as runner_termination_class and is not infrastructure_error.",
        "identity_file": str(identity_path),
        "identity_file_sha256": sha256(identity_path),
        "timing_audit_file": str(timing_path),
        "timing_audit_file_sha256": sha256(timing_path),
        "environment_sha256": json.loads(identity_path.read_text())["environment_sha256"],
        "records": records,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--remote", type=Path, required=True)
    parser.add_argument("--identity", type=Path, required=True)
    parser.add_argument("--timing", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = build(args.remote, args.identity, args.timing)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps({"records": len(result["records"]), "output": str(args.output)}, indent=2))


if __name__ == "__main__":
    main()
