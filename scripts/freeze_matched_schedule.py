#!/usr/bin/env python3
"""Create a deterministic, repository-blocked paired execution schedule."""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import random


POLICIES = ("matched_control", "early_patch_matched")
POLICY_SEED = 20261118


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def schedule(plan: dict) -> dict:
    tasks = plan["tasks"]
    ids = [task["instance_id"] for task in tasks]
    if len(ids) != len(set(ids)):
        raise ValueError("Duplicate task IDs in frozen plan")
    expected_order = sorted(ids, key=lambda item: hashlib.sha256(item.encode()).hexdigest())
    if ids != expected_order:
        raise ValueError("Task list must be frozen in SHA-256(instance_id) order")

    repos: dict[str, list[dict]] = {}
    for task in tasks:
        repos.setdefault(task["repo"], []).append(task)

    rows = []
    for repo_index, repo in enumerate(sorted(repos)):
        ordered_tasks = sorted(
            repos[repo],
            key=lambda task: hashlib.sha256(task["instance_id"].encode()).hexdigest(),
        )
        orders = [POLICIES, POLICIES[::-1]] * ((len(ordered_tasks) + 1) // 2)
        orders = orders[:len(ordered_tasks)]
        random.Random(POLICY_SEED + repo_index).shuffle(orders)
        for task, order in zip(ordered_tasks, orders, strict=True):
            rows.append({
                "instance_id": task["instance_id"],
                "repo": repo,
                "policy_order": list(order),
            })

    rows_by_id = {row["instance_id"]: row for row in rows}
    ordered_rows = [rows_by_id[task["instance_id"]] for task in tasks]
    counts = {
        repo: Counter(row["policy_order"][0] for row in ordered_rows if row["repo"] == repo)
        for repo in sorted(repos)
    }
    return {
        "schema_version": "bear_matched_schedule_v1",
        "policy_order_seed": POLICY_SEED,
        "randomization": "Within each repository, SHA-256(instance_id)-ordered tasks receive a balanced set of policy-first assignments shuffled with Python random.Random(seed + sorted_repository_index).",
        "policy_first_counts": {repo: dict(counts[repo]) for repo in counts},
        "assignments": ordered_rows,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError("Refusing to overwrite a frozen schedule")
    plan = json.loads(args.plan.read_text())
    result = schedule(plan)
    result["plan_sha256"] = sha256(args.plan)
    result["plan_path"] = str(args.plan)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps({
        "output": str(args.output),
        "assignments": len(result["assignments"]),
        "policy_first_counts": result["policy_first_counts"],
        "plan_sha256": result["plan_sha256"],
    }, indent=2))


if __name__ == "__main__":
    main()
