#!/usr/bin/env python3
"""Split a frozen cohort before inference, retaining one aggregate endpoint."""
import argparse
import hashlib
import json
from pathlib import Path


def shard_plan(plan, plan_sha256, count):
    if not plan.get('frozen_selection') or count < 1 or count > len(plan['tasks']):
        raise ValueError('Require a selected/frozen cohort and a valid shard count')
    ids = [t['instance_id'] for t in plan['tasks']]
    if len(set(ids)) != len(ids):
        raise ValueError('Duplicate cohort task')
    return [{**plan, 'tasks': plan['tasks'][index::count],
             'cohort_shard': {'index': index, 'count': count,
                              'full_plan_sha256': plan_sha256, 'full_plan': plan,
                              'allocation': 'Task index modulo shard count, fixed before inference. All shards form one cohort; never select a winning batch.'}}
            for index in range(count)]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('plan', type=Path)
    parser.add_argument('destination', type=Path)
    parser.add_argument('--count', type=int, default=2)
    args = parser.parse_args()
    if args.destination.exists():
        raise FileExistsError('Preserve previous shard allocation')
    raw = args.plan.read_bytes()
    plans = shard_plan(json.loads(raw), hashlib.sha256(raw).hexdigest(), args.count)
    args.destination.mkdir(parents=True)
    for index, plan in enumerate(plans):
        path = args.destination / f'shard_{index}.json'
        path.write_text(json.dumps(plan, indent=2) + '\n')
    print(json.dumps({'shards': len(plans), 'task_counts': [len(p['tasks']) for p in plans],
                      'endpoint': 'All tasks and policies jointly, after complete shard collection.'}))


if __name__ == '__main__':
    main()
