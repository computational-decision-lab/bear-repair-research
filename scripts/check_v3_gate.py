#!/usr/bin/env python3
"""Evaluate the frozen v3 launch gate from review-complete v2 artifacts."""
from __future__ import annotations

import argparse
import json
from pathlib import Path


def check(identity: dict, review: dict, analysis: dict) -> dict:
    records = review.get("records", [])
    keys = {(row.get("instance_id"), row.get("policy")) for row in records}
    all_reviewed = len(records) == 24 and len(keys) == 24 and all(
        row.get("reviewed") is True and row.get("review_complete") is True
        for row in records
    )
    identity_ok = (
        identity.get("kernel_terminal_status") == "COMPLETE"
        and identity.get("all_frozen_assets_match") is True
        and identity.get("all_assigned_raw_and_trace_files_present") is True
        and identity.get("environment_matches_qualification") is True
        and identity.get("outcome_review_complete") is False
    )
    comparison = analysis.get("repair_comparison") or {}
    accepted_ok = comparison.get("candidate_accepted", -1) >= comparison.get("control_accepted", 0)
    no_patch_ok = comparison.get("candidate_no_patch", 10**9) < comparison.get("control_no_patch", -1)
    no_infra = not any(row.get("infrastructure_failure") for row in records)
    return {
        "identity_verified": identity_ok,
        "all_12_pairs_reviewed": all_reviewed,
        "no_infrastructure_failures": no_infra,
        "candidate_acceptance_not_lower": accepted_ok,
        "candidate_no_patch_lower": no_patch_ok,
        "eligible": all([identity_ok, all_reviewed, no_infra, accepted_ok, no_patch_ok]),
        "counts": {
            "candidate_accepted": comparison.get("candidate_accepted"),
            "control_accepted": comparison.get("control_accepted"),
            "candidate_no_patch": comparison.get("candidate_no_patch"),
            "control_no_patch": comparison.get("control_no_patch"),
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--identity", type=Path, required=True)
    parser.add_argument("--review", type=Path, required=True)
    parser.add_argument("--analysis", type=Path, required=True)
    args = parser.parse_args()
    result = check(*(json.loads(path.read_text()) for path in (args.identity, args.review, args.analysis)))
    print(json.dumps(result, indent=2))
    if not result["eligible"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
