#!/usr/bin/env python3
"""Analyze the frozen matched-prompt experiment without recoding outcomes."""
from __future__ import annotations

import argparse
from collections import Counter
import json
import math
from pathlib import Path
import random


VALID = {'accepted', 'rejected', 'agent_no_patch'}
POLICIES = ('matched_control', 'early_patch_matched')


def exact_mcnemar(control_only: int, candidate_only: int) -> float:
    discordant = control_only + candidate_only
    if discordant == 0:
        return 1.0
    lower_tail = sum(math.comb(discordant, i) for i in range(min(control_only, candidate_only) + 1)) / 2 ** discordant
    return min(1.0, 2.0 * lower_tail)


def analyze(rows: list[dict], plan: dict, qualification: dict) -> dict:
    grouped = {}
    for row in rows:
        key = (row.get('instance_id'), row.get('policy'))
        if key in grouped:
            raise ValueError(f'Duplicate trial: {key}')
        grouped[key] = row
    counts = {policy: dict(Counter(row.get('status') for row in rows if row.get('policy') == policy))
              for policy in POLICIES}
    valid_pairs = []
    excluded = {}
    expected_environment = qualification.get('environment_sha256')
    for task in plan['tasks']:
        instance_id = task['instance_id']
        qualification_row = qualification.get('tasks', {}).get(instance_id, {})
        if not qualification_row.get('eligible') or not qualification_row.get('negative_control_valid'):
            excluded[instance_id] = 'task_qualification_missing_or_invalid'
            continue
        control = grouped.get((instance_id, 'matched_control'))
        candidate = grouped.get((instance_id, 'early_patch_matched'))
        if not control or not candidate:
            excluded[instance_id] = 'missing_policy_run'
            continue
        if any(row.get('status') not in VALID for row in (control, candidate)):
            excluded[instance_id] = 'infrastructure_or_verification_status'
            continue
        if not all(row.get('reviewed') is True for row in (control, candidate)):
            excluded[instance_id] = 'manual_patch_review_incomplete'
            continue
        if expected_environment and any(row.get('environment_sha256') != expected_environment for row in (control, candidate)):
            excluded[instance_id] = 'environment_fingerprint_mismatch'
            continue
        if any(row.get('status') == 'accepted' and not row.get('patch_chars') for row in (control, candidate)):
            excluded[instance_id] = 'accepted_empty_patch_requires_review'
            continue
        valid_pairs.append({
            'instance_id': instance_id,
            'control_accepted': control['status'] == 'accepted',
            'candidate_accepted': candidate['status'] == 'accepted',
            'control_no_patch': control['status'] == 'agent_no_patch',
            'candidate_no_patch': candidate['status'] == 'agent_no_patch',
        })

    result = {
        'schema_version': 'bear_matched_prompt_analysis_v1',
        'plan_schema_version': plan.get('schema_version'),
        'policy_outcomes': counts,
        'valid_paired_tasks': valid_pairs,
        'excluded_tasks': excluded,
        'scope': 'Single-seed mechanism pilot; complete pairs only; not a competition score or generalization estimate.',
    }
    if not valid_pairs:
        result['repair_comparison'] = None
        result['interpretation'] = 'No complete valid pairs; no repair-rate comparison is available.'
        return result

    accepted_discordance = Counter((pair['control_accepted'], pair['candidate_accepted']) for pair in valid_pairs)
    no_patch_discordance = Counter((pair['control_no_patch'], pair['candidate_no_patch']) for pair in valid_pairs)
    accepted_deltas = [int(pair['candidate_accepted']) - int(pair['control_accepted']) for pair in valid_pairs]
    no_patch_deltas = [int(pair['candidate_no_patch']) - int(pair['control_no_patch']) for pair in valid_pairs]
    bootstrap = plan.get('bootstrap', {'seed': 20261117, 'replicates': 10000})
    rng = random.Random(bootstrap['seed'])
    accepted_draws = sorted(sum(rng.choice(accepted_deltas) for _ in accepted_deltas) / len(accepted_deltas)
                            for _ in range(bootstrap['replicates']))
    no_patch_draws = sorted(sum(rng.choice(no_patch_deltas) for _ in no_patch_deltas) / len(no_patch_deltas)
                            for _ in range(bootstrap['replicates']))
    lo = int(0.025 * (len(accepted_draws) - 1))
    hi = int(0.975 * (len(accepted_draws) - 1))
    result['repair_comparison'] = {
        'complete_pairs': len(valid_pairs),
        'control_accepted': sum(pair['control_accepted'] for pair in valid_pairs),
        'candidate_accepted': sum(pair['candidate_accepted'] for pair in valid_pairs),
        'both_accepted': accepted_discordance[(True, True)],
        'neither_accepted': accepted_discordance[(False, False)],
        'control_only': accepted_discordance[(True, False)],
        'candidate_only': accepted_discordance[(False, True)],
        'candidate_minus_control_acceptance': sum(accepted_deltas) / len(accepted_deltas),
        'exact_two_sided_mcnemar_p': exact_mcnemar(accepted_discordance[(True, False)], accepted_discordance[(False, True)]),
        'exploratory_issue_bootstrap_acceptance_95_percentile': [accepted_draws[lo], accepted_draws[hi]],
        'control_no_patch': sum(pair['control_no_patch'] for pair in valid_pairs),
        'candidate_no_patch': sum(pair['candidate_no_patch'] for pair in valid_pairs),
        'candidate_minus_control_no_patch': sum(no_patch_deltas) / len(no_patch_deltas),
        'exploratory_issue_bootstrap_no_patch_95_percentile': [no_patch_draws[lo], no_patch_draws[hi]],
    }
    result['interpretation'] = (
        'Report this as a matched prompt mechanism result. The harness does not enforce the deadline; '
        'first-edit timing is an observed mediator. A small single-seed paired difference does not establish '
        'a general repair advantage or equivalence.'
    )
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('runs', type=Path)
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--qualification', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    report = analyze(json.loads(args.runs.read_text()), json.loads(args.plan.read_text()),
                     json.loads(args.qualification.read_text()))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps(report, indent=2))
