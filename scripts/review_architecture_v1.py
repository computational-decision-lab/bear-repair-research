#!/usr/bin/env python3
"""Create a hash-bound manual review of the architecture_next_v1 pilot.

The raw runner records and traces are inputs only.  This script writes a
derived review and a paired analysis; it never edits the raw artifacts.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def diff_paths(patch: str) -> list[str]:
    paths = []
    for line in patch.splitlines():
        if line.startswith("diff --git a/"):
            fields = line.split()
            if len(fields) >= 4:
                path = fields[2][2:]
                if path not in paths:
                    paths.append(path)
    return paths


def is_source_path(repo: str, path: str) -> bool:
    repo = repo.rsplit("/", 1)[-1]
    if repo == "fastapi":
        return path.startswith("fastapi/")
    if repo == "rich":
        return path.startswith("rich/")
    if repo == "httpx":
        return path.startswith("src/httpx/")
    if repo == "requests":
        return path.startswith("requests/")
    return False


def load_timing(path: Path) -> dict[tuple[str, str], dict]:
    data = json.loads(path.read_text())
    return {(row["policy"], row["instance_id"]): row for row in data["records"]}


def review_row(row: dict, timing: dict[tuple[str, str], dict], raw_path: Path,
               trace_root: Path) -> dict:
    repo = row.get("repo", "")
    patch = row.get("agent_patch") or ""
    paths = diff_paths(patch)
    source_paths = [p for p in paths if is_source_path(repo, p)]
    non_source_paths = [p for p in paths if p not in source_paths]
    trace = timing[(row["policy"], row["instance_id"])]
    trace_path = Path(trace["trace_path"])
    if not trace_path.is_absolute():
        trace_path = Path.cwd() / trace_path
    # The timing audit already hashes the exact raw file and trace bytes.
    if sha256(raw_path) != trace["raw_result_sha256"]:
        raise ValueError(f"raw hash mismatch: {raw_path}")
    if sha256(trace_path) != trace["trace_file_sha256"]:
        raise ValueError(f"trace hash mismatch: {trace_path}")

    runner_status = row.get("status")
    test_exit = row.get("test_exit_code")
    source_patch = bool(source_paths)
    external_acceptance = bool(row.get("resolved")) and test_exit == 0
    if runner_status == "agent_no_patch":
        review_status = "agent_no_patch"
    elif external_acceptance and source_patch:
        review_status = "accepted"
    else:
        review_status = "rejected"

    return {
        "policy": row["policy"],
        "instance_id": row["instance_id"],
        "repo": repo,
        "runner_status": runner_status,
        "review_status": review_status,
        "resolved": bool(row.get("resolved")),
        "test_exit_code": test_exit,
        "external_acceptance": external_acceptance,
        "agent_patch_nonempty": bool(patch),
        "all_diff_paths": paths,
        "repository_source_paths": source_paths,
        "non_source_paths": non_source_paths,
        "source_patch_observed": source_patch,
        "protected_or_reproducer_only": bool(non_source_paths) and not source_patch,
        "runner_error_message": row.get("error_message"),
        "agent_timeout_reported": "timeout" in (row.get("error_message") or "").lower(),
        "patch_chars": len(patch),
        "raw_result_path": str(raw_path),
        "trace_path": str(trace_path),
        "raw_result_sha256": trace["raw_result_sha256"],
        "trace_sha256": trace["trace_file_sha256"],
        "first_successful_repo_source_edit_elapsed_s": trace.get("first_successful_repo_source_edit_elapsed_s"),
        "first_source_edit_under_120s": (
            trace.get("first_successful_repo_source_edit_elapsed_s") is not None
            and trace["first_successful_repo_source_edit_elapsed_s"] <= 120
        ),
        "unstructured_shell_edit_candidates": trace.get("unstructured_shell_edit_candidates", []),
        "no_successful_repo_source_edit_observed": trace.get("no_successful_repo_source_edit_observed"),
        "evidence_note": (
            "Native source edit paths are strong trace evidence. A missing observed edit is not proof that no "
            "bytes changed; generic shell edits remain low-confidence candidates and are not counted."
        ),
    }


def paired(review_rows: list[dict]) -> dict:
    grouped = {(r["policy"], r["instance_id"]): r for r in review_rows}
    tasks = sorted({r["instance_id"] for r in review_rows})
    pairs = []
    for task in tasks:
        control = grouped[("fixed", task)]
        candidate = grouped[("early_patch", task)]
        pairs.append({
            "instance_id": task,
            "control_accepted": control["review_status"] == "accepted",
            "candidate_accepted": candidate["review_status"] == "accepted",
            "control_no_patch": control["review_status"] == "agent_no_patch",
            "candidate_no_patch": candidate["review_status"] == "agent_no_patch",
            "control_source_patch_observed": control["source_patch_observed"],
            "candidate_source_patch_observed": candidate["source_patch_observed"],
        })
    both = sum(p["control_accepted"] and p["candidate_accepted"] for p in pairs)
    control_only = sum(p["control_accepted"] and not p["candidate_accepted"] for p in pairs)
    candidate_only = sum(p["candidate_accepted"] and not p["control_accepted"] for p in pairs)
    neither = sum(not p["control_accepted"] and not p["candidate_accepted"] for p in pairs)
    control_no_patch = sum(p["control_no_patch"] for p in pairs)
    candidate_no_patch = sum(p["candidate_no_patch"] for p in pairs)
    return {
        "paired_tasks": len(pairs),
        "control_accepted": sum(p["control_accepted"] for p in pairs),
        "candidate_accepted": sum(p["candidate_accepted"] for p in pairs),
        "both_accepted": both,
        "control_only": control_only,
        "candidate_only": candidate_only,
        "neither_accepted": neither,
        "exact_two_sided_mcnemar_p": 1.0 if control_only + candidate_only == 0 else None,
        "control_no_patch": control_no_patch,
        "candidate_no_patch": candidate_no_patch,
        "candidate_minus_control_no_patch": (candidate_no_patch - control_no_patch) / len(pairs),
        "control_source_patch_observed": sum(p["control_source_patch_observed"] for p in pairs),
        "candidate_source_patch_observed": sum(p["candidate_source_patch_observed"] for p in pairs),
        "pairs": pairs,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path("."))
    args = parser.parse_args()
    root = args.root.resolve()
    raw_dir = root / "results/architecture_next_v1_remote"
    runs_path = raw_dir / "architecture_runs.json"
    timing_path = root / "results/architecture_next_v1_trace_timing_20261117.json"
    identity_path = root / "results/architecture_next_v1_identity_20261117_v2.json"
    config_path = root / "configs/architecture_next_v1.json"
    rows = json.loads(runs_path.read_text())
    timing = load_timing(timing_path)
    reviewed = []
    for row in rows:
        raw_path = raw_dir / "per_run" / row["policy"] / f"{row['instance_id']}.json"
        raw_row = json.loads(raw_path.read_text())
        # The compact runner summary omits repo/patch fields.  Merge the
        # byte-bound per-run record while retaining its normalized status.
        merged = dict(raw_row)
        merged.update(row)
        merged["repo"] = raw_row.get("repo", row.get("repo", ""))
        merged["agent_patch"] = raw_row.get("agent_patch", row.get("agent_patch", ""))
        reviewed.append(review_row(merged, timing, raw_path, raw_dir / "results"))

    counts = {}
    for policy in ("fixed", "early_patch"):
        counts[policy] = {}
        for status in ("accepted", "rejected", "agent_no_patch"):
            counts[policy][status] = sum(
                r["review_status"] == status and r["policy"] == policy for r in reviewed
            )
    timing_summary = {}
    for policy in ("fixed", "early_patch"):
        selected = [r for r in reviewed if r["policy"] == policy]
        observed = [r for r in selected if r["first_successful_repo_source_edit_elapsed_s"] is not None]
        timing_summary[policy] = {
            "runs": len(selected),
            "observed_source_edits": len(observed),
            "under_120s": sum(r["first_source_edit_under_120s"] for r in observed),
            "over_120s": sum(not r["first_source_edit_under_120s"] for r in observed),
            "no_observed_source_edit": sum(r["first_successful_repo_source_edit_elapsed_s"] is None for r in selected),
        }

    review = {
        "schema_version": "architecture_next_v1_manual_review_v1",
        "created_utc": "2026-11-17T00:00:00Z",
        "scope": "Hash-bound review of the 12-task single-seed v1 joint intervention pilot.",
        "intervention": "Prompt, tools, and skills were changed together; this review cannot attribute any outcome to one component.",
        "protocol_note": "The frozen config retains status=pre_registered_not_launched as a protocol artifact; the remote run manifest and per-run records are the execution evidence reviewed here.",
        "raw_artifacts": {
            "config": {"path": str(config_path.relative_to(root)), "sha256": sha256(config_path)},
            "architecture_runs": {"path": str(runs_path.relative_to(root)), "sha256": sha256(runs_path)},
            "identity": {"path": str(identity_path.relative_to(root)), "sha256": sha256(identity_path)},
            "trace_timing": {"path": str(timing_path.relative_to(root)), "sha256": sha256(timing_path)},
            "environment_sha256": json.loads(identity_path.read_text())["environment_sha256"],
            "identity_all_frozen_assets_match": json.loads(identity_path.read_text())["all_frozen_assets_match"],
            "identity_all_assigned_raw_and_trace_files_present": json.loads(identity_path.read_text())["all_assigned_raw_and_trace_files_present"],
        },
        "classification_rule": "Accepted requires resolved=true, test_exit_code=0, and at least one repository-source diff path. Runner agent_no_patch is retained as agent_no_patch. All other runs are rejected; protected/reproducer-only edits are explicitly marked.",
        "policy_counts": counts,
        "timing_summary": timing_summary,
        "records": sorted(reviewed, key=lambda r: (r["instance_id"], r["policy"])),
    }
    analysis = {
        "schema_version": "architecture_next_v1_manual_review_analysis_v1",
        "review_sha256": None,
        "scope": "Single-seed, 12-task exploratory joint intervention; not a competition score or generalization estimate.",
        "interpretation": "The joint early_patch intervention does not show a repair-rate advantage over fixed: both accept exactly one paired task, the same task. Its observed no-patch count is one higher, and first-edit timing is only a mediator because the harness did not enforce the deadline.",
        "paired_comparison": paired(reviewed),
        "timing_summary": timing_summary,
        "limitations": [
            "Prompt, tool, and skill changes are confounded in the early_patch arm; no component-level attribution is possible.",
            "The cohort is a single seed and only twelve tasks, with repository imbalance and no Requests task.",
            "The 120-second deadline was prompt-enforced rather than independently enforced by the harness.",
            "Observed source edits are trace evidence; absence of an observed edit is not proof of no byte change.",
            "External acceptance is based on the recorded test exit and repository-source patch evidence, with protected or reproducer files excluded from the source-patch criterion.",
        ],
    }
    out_review = root / "results/architecture_next_v1_manual_review_20261117.json"
    out_analysis = root / "results/architecture_next_v1_manual_analysis_20261117.json"
    out_review.write_text(json.dumps(review, indent=2) + "\n")
    analysis["review_sha256"] = sha256(out_review)
    out_analysis.write_text(json.dumps(analysis, indent=2) + "\n")
    print(json.dumps({"review": str(out_review), "analysis": str(out_analysis), "review_sha256": analysis["review_sha256"]}, indent=2))


if __name__ == "__main__":
    main()
