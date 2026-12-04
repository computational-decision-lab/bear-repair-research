#!/usr/bin/env python3
"""Freeze development/search and untouched evaluation task IDs without labels."""
from __future__ import annotations
import hashlib
import json
from pathlib import Path
import time

ROOT = Path(__file__).resolve().parents[1]


def main():
    destination = ROOT / 'configs/architecture_v1.json'
    if destination.exists():
        raise FileExistsError('The protocol already exists; create a new version instead')
    original = json.loads((ROOT / 'configs/pilot.json').read_text())
    tasks = [json.loads(s) for s in (ROOT / 'data/official/tasks.jsonl').read_text().splitlines() if s.strip()]
    excluded = {x['instance_id'] for x in original['tasks']} | {'fastapi_15661'}
    heldout = []
    for repo in sorted({x['repo'] for x in original['tasks']}):
        candidates = [x for x in tasks if x['repo'] == repo and x['instance_id'] not in excluded]
        candidates.sort(key=lambda x: hashlib.sha256(('BEAR-architecture-holdout-v1|' + x['instance_id']).encode()).hexdigest())
        heldout.extend({k: x[k] for k in ['instance_id', 'repo', 'base_commit']} for x in candidates[:4])
    record = {
        'created_utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
        'model': original['model'], 'seed': 42, 'per_task_seconds': 240, 'max_tool_calls': 40,
        'development_tasks': original['tasks'], 'heldout_tasks': heldout,
        'heldout_selection': 'First four per repository by SHA256(BEAR-architecture-holdout-v1|instance_id), excluding original pilot and inspected fastapi_15661. Uses IDs/repositories only.',
        'development_candidates': ['fixed', 'concise', 'transaction', 'active'],
        'primary_endpoint': 'Qualified external test acceptance with a nonempty source patch; agent-induced syntax/import faults are failures.',
        'selection_rule': 'Development PASS count, then fewer empty/invalid patches, then lower measured agent time. Include all candidates and failures in the report.',
        'heldout_rule': 'Freeze the selected candidate implementation before running it and the fixed control on heldout. Never tune against heldout outcomes or reuse these tasks as confirmatory after tuning.',
        'advantage_rule': 'A positive heldout paired difference is an observed advantage only. A general or statistically supported advantage requires a suitably precise interval and additional repositories/seeds; do not equate nonsignificance with equivalence.',
        'multiplicity': 'Development is exploratory architecture search, not a confirmatory test. Record every tried revision and all new holdout allocations.',
        'statistical_analysis': 'Paired bootstrap and exact two-sided McNemar; descriptive repository strata. Single-seed selected issues do not establish population generalization.',
        'infra_rule': 'Keep all raw outcomes. Exclude unresolved infrastructure/qualification errors from matched comparison; retry zero-call infrastructure faults with identical assets and label sensitivity results.',
        'timing': 'Report actual agent time from trace timestamps separately from external verification and setup.',
        'budget': 'At most 4 candidates x 6 development tasks in round 1; then the selected candidate and fixed baseline on 12 untouched tasks. More rounds require a new logged protocol and fresh evaluation set.',
    }
    destination.write_text(json.dumps(record, indent=2) + '\n')
    result = {'protocol_sha256': hashlib.sha256(destination.read_bytes()).hexdigest(), 'created_utc': record['created_utc'], 'heldout_ids': [x['instance_id'] for x in heldout]}
    path = ROOT / 'results/architecture_v1/protocol_freeze.json'
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result))


if __name__ == '__main__':
    main()
