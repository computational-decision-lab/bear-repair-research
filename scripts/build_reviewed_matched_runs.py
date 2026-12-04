#!/usr/bin/env python3
"""Bind matched-prompt runner rows to the completed hash-bound review.

The downloaded runner summary is immutable evidence.  This command creates a
derived analysis input by joining it to the manual review and checking that
the review still names the exact per-run and ATIF files.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build(runs_path: Path, review_path: Path) -> list[dict]:
    runs = json.loads(runs_path.read_text())
    review = json.loads(review_path.read_text())
    by_key = {(row["instance_id"], row["policy"]): row for row in review["records"]}
    if len(by_key) != len(review["records"]):
        raise ValueError("duplicate review key")

    rows: list[dict] = []
    for raw in runs:
        key = (raw.get("instance_id"), raw.get("policy"))
        decision = by_key.get(key)
        if decision is None or decision.get("reviewed") is not True:
            raise ValueError(f"missing completed review: {key}")
        raw_path = Path(decision["raw_result_path"])
        trace_path = Path(decision["trace_path"])
        if digest(raw_path) != decision.get("raw_result_sha256"):
            raise ValueError(f"raw-result hash mismatch: {key}")
        if digest(trace_path) != decision.get("trace_sha256"):
            raise ValueError(f"trace hash mismatch: {key}")
        row = dict(raw)
        row.update({
            "reviewed": True,
            "review_complete": True,
            "review_basis": decision["review_basis"],
            "raw_result_sha256": decision["raw_result_sha256"],
            "trace_sha256": decision["trace_sha256"],
            "successful_repo_source_edit_observed": decision[
                "successful_repo_source_edit_observed"
            ],
            "successful_repo_source_edit_files": decision[
                "successful_repo_source_edit_files"
            ],
            "first_successful_repo_source_edit_elapsed_s": decision[
                "first_successful_repo_source_edit_elapsed_s"
            ],
            "within_120s_first_edit": decision["within_120s_first_edit"],
            "protected_edit_attempts": decision["protected_edit_attempts"],
            "reproducer_edit_attempts": decision["reproducer_edit_attempts"],
            "shell_edit_candidates": decision["shell_edit_candidates"],
            "infrastructure_failure": decision["infrastructure_failure"],
        })
        rows.append(row)
    if set(by_key) != {(row.get("instance_id"), row.get("policy")) for row in runs}:
        raise ValueError("review contains rows absent from runner summary")
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runs", type=Path)
    parser.add_argument("--review", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    rows = build(args.runs, args.review)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(rows, indent=2) + "\n")
    print(json.dumps({"rows": len(rows), "output": str(args.output)}))


if __name__ == "__main__":
    main()
