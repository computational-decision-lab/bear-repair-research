#!/usr/bin/env python3
"""Derive a hash-bound failure mechanism report for the reserved-23 round.

This script only reads the frozen review and run artifacts.  It writes a new
versioned report and refuses to overwrite an existing report.  The labels are
mechanism diagnoses, not new repair outcomes: the reviewed endpoint remains
the authoritative PASS/FAIL decision.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "architecture_reserved23_v1"
REVIEW = ROOT / "results" / "architecture_v1" / "reserved23_reviewed_analysis_v1.json"
DEFAULT_OUTPUT = (
    ROOT / "results" / "architecture_v1" / "reserved23_failure_mechanisms_v1.json"
)

BREAKAGE_RE = re.compile(
    r"syntaxerror|nameerror|undefined variable|invalid syntax|import fails|"
    r"docstring-corrupting|literal backslash-n|agent-induced",
    re.IGNORECASE,
)
NO_SOURCE_RE = re.compile(
    r"only a scratch|scratch .* remains|fake .* fixture|empty patch|no source patch|"
    r"unrelated .* fallback|reproduction\.py|reproduce[_.]|arbitrary-types scratch",
    re.IGNORECASE,
)
SEMANTIC_RE = re.compile(
    r"independent .*fail|independent check fails|wording|canonical|removes an existing|"
    r"does not .*fix|still fails|requirement fails|descriptor|unicode|content-type",
    re.IGNORECASE,
)


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_json(path: Path) -> Any:
    with path.open() as handle:
        return json.load(handle)


def tool_calls(trace: dict[str, Any]) -> list[dict[str, Any]]:
    calls: list[dict[str, Any]] = []
    for step in trace.get("steps", []):
        for call in step.get("tool_calls", []) or []:
            calls.append(call)
    return calls


def source_patch_present(instance_id: str, patch_files: list[str]) -> bool:
    repo = instance_id.split("_", 1)[0]
    prefixes = {
        "fastapi": ("fastapi/",),
        "requests": ("src/requests/", "requests/"),
        "rich": ("rich/",),
    }
    return any(
        any(str(filename).startswith(prefix) for prefix in prefixes[repo])
        for filename in patch_files
    )


def classify(row: dict[str, Any], raw: dict[str, Any], trace: dict[str, Any]) -> tuple[str, list[str]]:
    """Assign one primary mechanism and orthogonal evidence flags."""
    reason = str(row.get("decision", {}).get("reason", ""))
    status = row["status"]
    patch_files = list(row.get("patch_files", []))
    screen = row.get("screen", {})
    raw_patch = str(raw.get("agent_patch", ""))
    source_patch = source_patch_present(row["instance_id"], patch_files)

    if status == "agent_no_patch":
        primary = "no_patch_before_budget"
    elif status == "rejected" and BREAKAGE_RE.search(reason):
        primary = "agent_induced_source_breakage"
    elif status == "rejected" and not source_patch:
        primary = "no_source_fix_or_localization_failure"
    elif status == "rejected" and SEMANTIC_RE.search(reason):
        primary = "semantic_or_contract_mismatch"
    elif status == "rejected":
        primary = "unresolved_repair"
    else:
        primary = "accepted_endpoint"

    evidence: list[str] = []
    if status == "agent_no_patch" or not raw_patch.strip():
        evidence.append("no_nonempty_agent_patch")
    if not source_patch and status != "accepted":
        evidence.append("no_repository_source_file_in_reviewed_patch")
    if BREAKAGE_RE.search(reason):
        evidence.append("source_import_or_syntax_failure_reported")
    if NO_SOURCE_RE.search(reason):
        evidence.append("scratch_fixture_or_nonfix_artifact")
    if SEMANTIC_RE.search(reason):
        evidence.append("independent_contract_check_failure")
    if screen.get("tool_error_observations"):
        evidence.append("tool_error_observed")
    if int(screen.get("repeated_identical_call_arguments", 0)) >= 10:
        evidence.append("high_repetition_signal_ge_10")
    elif int(screen.get("repeated_identical_call_arguments", 0)) >= 3:
        evidence.append("repetition_signal_ge_3")
    if screen.get("protected_file_edit_attempts"):
        evidence.append("protected_file_edit_attempt_observed")
    if "scratch" in reason.lower() or "print" in reason.lower() or "local" in reason.lower():
        evidence.append("weak_or_nonindependent_local_validation")
    return primary, sorted(set(evidence))


def build_report(output: Path) -> dict[str, Any]:
    if output.exists():
        raise FileExistsError(f"Refusing to overwrite existing report: {output}")
    review = load_json(REVIEW)
    rows = review["details"]
    if len(rows) != 92:
        raise ValueError(f"Expected 92 reviewed assignments, found {len(rows)}")

    records: list[dict[str, Any]] = []
    for row in rows:
        policy = row["policy"]
        instance_id = row["instance_id"]
        raw_path = DATA / "per_run" / policy / f"{instance_id}.json"
        trace_path = DATA / "results" / policy / "traces" / f"trace_{instance_id}.json"
        raw = load_json(raw_path)
        trace = load_json(trace_path)
        raw_hash = sha256(raw_path)
        trace_hash = sha256(trace_path)
        if raw_hash != row["raw_result_sha256"] or trace_hash != row["trace_sha256"]:
            raise ValueError(f"Review hash mismatch for {policy}/{instance_id}")
        primary, evidence = classify(row, raw, trace)
        calls = tool_calls(trace)
        counts = Counter(str(c.get("function_name", "unknown")) for c in calls)
        screen = row.get("screen", {})
        records.append(
            {
                "instance_id": instance_id,
                "policy": policy,
                "repo": raw.get("repo"),
                "status": row["status"],
                "primary_mechanism": primary,
                "evidence_flags": evidence,
                "reason": row.get("decision", {}).get("reason", ""),
                "patch_files": row.get("patch_files", []),
                "source_patch_present": source_patch_present(
                    instance_id, list(row.get("patch_files", []))
                ),
                "duration_seconds": raw.get("duration_seconds"),
                "agent_phase_seconds_including_setup": raw.get(
                    "agent_phase_metrics", {}
                ).get("seconds_including_setup_and_cleanup"),
                "tool_calls": len(calls),
                "tool_name_counts": dict(sorted(counts.items())),
                "repeated_identical_call_arguments": screen.get(
                    "repeated_identical_call_arguments", 0
                ),
                "tool_error_count": len(screen.get("tool_error_observations", [])),
                "protected_file_edit_attempt_count": len(
                    screen.get("protected_file_edit_attempts", [])
                ),
                "raw_result_sha256": raw_hash,
                "trace_sha256": trace_hash,
                "raw_result_path": str(raw_path.relative_to(ROOT)),
                "trace_path": str(trace_path.relative_to(ROOT)),
            }
        )

    by_policy: dict[str, Any] = {}
    for policy in sorted({r["policy"] for r in records}):
        cohort = [r for r in records if r["policy"] == policy]
        by_policy[policy] = {
            "n": len(cohort),
            "outcomes": dict(sorted(Counter(r["status"] for r in cohort).items())),
            "primary_dispositions": dict(
                sorted(Counter(r["primary_mechanism"] for r in cohort).items())
            ),
            "failure_primary_mechanisms": dict(
                sorted(
                    Counter(
                        r["primary_mechanism"]
                        for r in cohort
                        if r["status"] != "accepted"
                    ).items()
                )
            ),
            "failure_evidence_flags": dict(
                sorted(
                    Counter(
                        flag
                        for r in cohort
                        if r["status"] != "accepted"
                        for flag in r["evidence_flags"]
                    ).items()
                )
            ),
            "mean_tool_calls": round(
                sum(r["tool_calls"] for r in cohort) / len(cohort), 3
            ),
            "mean_duration_seconds": round(
                sum(float(r["duration_seconds"] or 0) for r in cohort) / len(cohort), 3
            ),
            "mean_failure_duration_seconds": round(
                sum(float(r["duration_seconds"] or 0) for r in cohort if r["status"] != "accepted")
                / max(1, sum(r["status"] != "accepted" for r in cohort)),
                3,
            ),
        }

    all_failures = [r for r in records if r["status"] != "accepted"]
    status_mechanism_crosstab: dict[str, dict[str, int]] = {}
    for status in sorted({r["status"] for r in records}):
        status_mechanism_crosstab[status] = dict(
            sorted(
                Counter(
                    r["primary_mechanism"] for r in records if r["status"] == status
                ).items()
            )
        )
    phase_path = ROOT / "results" / "architecture_v1" / "reserved23_phase_budget_v1.json"
    phase = load_json(phase_path)
    report = {
        "schema_version": "reserved23_failure_mechanisms.v1",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "scope": {
            "assignments": len(records),
            "tasks": len({r["instance_id"] for r in records}),
            "policies": sorted({r["policy"] for r in records}),
            "review_source": str(REVIEW.relative_to(ROOT)),
            "review_source_sha256": sha256(REVIEW),
            "manifest_sha256": sha256(DATA / "run_manifest.json"),
            "phase_budget_sha256": sha256(phase_path),
        },
        "interpretation": {
            "primary_mechanism_is_diagnostic": True,
            "endpoint_rule": "The reviewed status remains authoritative; these labels do not recode PASS/FAIL.",
            "taxonomy_note": "accepted_endpoint is an endpoint disposition, not a failure mechanism; consult status_by_primary_mechanism for the cross-tabulation.",
            "no_patch_before_budget": "agent_no_patch assignments are grouped by observed delivered outcome; timeouts and search loops require a future intervention to establish causality.",
            "source_patch_rule": "A patch file counts as repository source only when it is under the task repository's source prefix; scratch files and fixtures are not fixes.",
            "hash_rule": "Every record binds the reviewed decision to the exact per-run result and ATIF trace bytes by SHA-256.",
            "coverage_caveat": "This is a 23-task repeated-policy development cohort. It diagnoses observed mechanisms; it does not estimate hidden-task generalization.",
        },
        "overall": {
            "outcomes": dict(sorted(Counter(r["status"] for r in records).items())),
            "primary_dispositions": dict(sorted(Counter(r["primary_mechanism"] for r in records).items())),
            "status_by_primary_mechanism": status_mechanism_crosstab,
            "failure_primary_mechanisms": dict(sorted(Counter(r["primary_mechanism"] for r in all_failures).items())),
            "failure_evidence_flags": dict(sorted(Counter(flag for r in all_failures for flag in r["evidence_flags"]).items())),
            "failure_records": len(all_failures),
            "source_breakage_rate_among_failures": round(sum(r["primary_mechanism"] == "agent_induced_source_breakage" for r in all_failures) / len(all_failures), 4),
            "no_patch_rate_among_failures": round(sum(r["primary_mechanism"] == "no_patch_before_budget" for r in all_failures) / len(all_failures), 4),
        },
        "by_policy": by_policy,
        "staged_verification_activation": {
            policy: {
                "assigned": values["assigned"],
                "verifier_observed": values["verifier_observed"],
                "no_verifier_and_session_timeout": values[
                    "no_verifier_and_session_timeout"
                ],
                "median_remaining_at_first_observed_verifier_event_s": values[
                    "median_remaining_at_first_observed_verifier_event_s"
                ],
            }
            for policy, values in phase["summary"].items()
            if policy in {"staged_history", "staged_compact"}
        },
        "records": records,
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2, sort_keys=False) + "\n")
    return report


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT.with_name("reserved23_failure_mechanisms_v3.json"),
    )
    args = parser.parse_args()
    report = build_report(args.output)
    print(json.dumps({"output": str(args.output), "records": len(report["records"])}))


if __name__ == "__main__":
    main()
