#!/usr/bin/env python3
"""Analyze all registered compute arms only after complete identity/review."""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
sys.path.insert(0, str(ROOT / 'resources'))
from analyze_budget_factorial import holm_adjust
from reproduce_evidence import paired_statistics


def analyze(plan, rows, requests, qualification):
    policies = plan['policies']
    expected = {(task['instance_id'], policy) for task in plan['tasks'] for policy in policies}
    actual = {(row['instance_id'], row['policy']) for row in rows}
    if actual != expected or len(rows) != len(expected):
        raise ValueError('Every assigned compute trial must be retained exactly once')
    if not rows or any(row.get('reviewed') is not True or row.get('review_complete') is not True for row in rows):
        raise ValueError('Every assignment needs a completed hash-bound review')
    if any(row['status'] not in {'accepted', 'rejected', 'agent_no_patch'} for row in rows):
        raise ValueError('Resolve infrastructure/verification status before comparison; preserve all attempts')
    for task in plan['tasks']:
        controls = qualification['tasks'].get(task['instance_id'], {})
        if not controls.get('eligible') or not controls.get('negative_control_valid'):
            raise ValueError('Invalid task qualification: ' + task['instance_id'])
    for row in rows:
        if row.get('environment_sha256') != qualification['environment_sha256']:
            raise ValueError('Environment differs from qualification')
        if row['status'] == 'accepted' and not row.get('submitted_source_patch_files'):
            raise ValueError('An accepted repair must contain a reviewed repository-source patch')

    aggregates = {}
    delivery = {}
    for policy in policies:
        selected = [row for row in rows if row['policy'] == policy]
        counts = Counter(row['status'] for row in selected)
        aggregates[policy] = {'assigned': len(selected), 'outcomes': dict(counts),
                              'repository_source_patches': sum(bool(row.get('submitted_source_patch_files')) for row in selected)}
        observed = [row for row in requests if row.get('policy') == policy]
        repair = [row for row in observed if row.get('tool_names')]
        expected_budget = plan['interventions'][policy]['thinking_budget']
        bad = []
        for row in repair:
            params = row.get('generation_parameters') or {}
            extra = params.get('extra_body') or {}
            if (extra.get('thinking_token_budget') != expected_budget
                    or (extra.get('chat_template_kwargs') or {}).get('enable_thinking') is not True
                    or params.get('seed') != plan['seed']
                    or params.get('temperature') != plan['temperature']
                    or params.get('top_p') != .95 or params.get('max_completion_tokens') != 8192):
                bad.append(row['index'])
        history_counts = [row.get('historical_reasoning_message_count') for row in repair]
        history_observed = bool(repair) and all(isinstance(value, int) and value >= 0 for value in history_counts)
        history_absent = history_observed and all(value == 0 for value in history_counts)
        should_strip = plan['interventions'][policy]['include_thoughts'] is False
        delivery[policy] = {
            'requests': len(observed), 'tool_bearing_requests': len(repair),
            'mismatching_generation_request_indices': bad,
            'generation_matches': bool(repair) and not bad,
            'history_counts_observed': history_observed,
            'requests_with_historical_thoughts': sum(value > 0 for value in history_counts if isinstance(value, int)),
            'history_removal_observed': history_absent if should_strip else None,
            'model_request_seconds': sum(row.get('seconds', 0) for row in observed),
            'prompt_tokens': sum((row.get('usage') or {}).get('prompt_tokens', 0) for row in observed if isinstance(row.get('usage'), dict)),
            'completion_tokens': sum((row.get('usage') or {}).get('completion_tokens', 0) for row in observed if isinstance(row.get('usage'), dict)),
        }
    comparisons = {}
    for contrast in plan['contrasts']:
        name = contrast['candidate'] + ' minus ' + contrast['control']
        stats = paired_statistics(rows, contrast['control'], contrast['candidate'])
        comparisons[name] = {
            'complete_pairs': stats['complete_pairs'],
            'control_accepted': stats['fixed_accepted'],
            'candidate_accepted': stats['bear_accepted'],
            'control_only': stats['fixed_only'], 'candidate_only': stats['bear_only'],
            'both_accepted': stats['both_accepted'], 'neither_accepted': stats['neither_accepted'],
            'candidate_minus_control': stats['difference_bear_minus_fixed'],
            'exploratory_issue_bootstrap_95_percentile': stats['exploratory_paired_bootstrap_95_percentile'],
            'exact_mcnemar_p': stats['two_sided_exact_mcnemar_p'],
        }
    adjusted = holm_adjust({name: result['exact_mcnemar_p'] for name, result in comparisons.items()})
    for name, value in adjusted.items():
        comparisons[name]['holm_adjusted_p'] = value
    return {'aggregates': aggregates, 'planned_comparisons': comparisons, 'actual_delivery': delivery,
            'delivery_consistent': all(result['generation_matches'] and
                (result['history_removal_observed'] is not False) for result in delivery.values()),
            'interpretation': 'Reused single-seed development issues only. All assigned failures and both contrasts retained. '
                'Declared caps are not measured reasoning lengths; delivery and lower latency alone do not establish repair gain. '
                'No hidden-task or architecture-superiority claim is justified by this study.'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    parser.add_argument('--review', type=Path, required=True)
    parser.add_argument('--identity', type=Path, required=True)
    parser.add_argument('--qualification', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    manifest_path = args.directory / 'run_manifest.json'
    manifest = json.loads(manifest_path.read_text())
    identity = json.loads(args.identity.read_text())
    digest = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
    if (not manifest.get('finished_utc') or identity.get('manifest_sha256') != digest(manifest_path)
            or not identity.get('all_frozen_assets_match')
            or not identity.get('all_assigned_raw_and_trace_files_present')):
        raise ValueError('Complete execution and matching frozen identity audit required')
    review = json.loads(args.review.read_text())
    for row in review['records']:
        canonical_raw = args.directory / 'per_run' / row['policy'] / (row['instance_id'] + '.json')
        canonical_trace = args.directory / 'results' / row['policy'] / 'traces' / ('trace_' + row['instance_id'] + '.json')
        if (Path(row['raw_result_path']).resolve() != canonical_raw.resolve()
                or Path(row['trace_path']).resolve() != canonical_trace.resolve()):
            raise ValueError('Review paths belong to another execution')
        for field, hash_field in [('raw_result_path', 'raw_result_sha256'), ('trace_path', 'trace_sha256')]:
            if digest(Path(row[field])) != row[hash_field]:
                raise ValueError('Review evidence changed: ' + row[field])
    requests_path = args.directory / 'model_request_audit.jsonl'
    requests = [json.loads(line) for line in requests_path.read_text().splitlines() if line]
    result = analyze(manifest['plan'], review['records'], requests, json.loads(args.qualification.read_text()))
    result.update(created_utc=datetime.now(timezone.utc).isoformat(), manifest_sha256=digest(manifest_path),
                  review_sha256=digest(args.review), identity_sha256=digest(args.identity),
                  request_audit_sha256=digest(requests_path))
    with args.output.open('x') as handle:
        json.dump(result, handle, indent=2)
        handle.write('\n')
    print(json.dumps({'output': str(args.output), 'delivery_consistent': result['delivery_consistent']}))


if __name__ == '__main__':
    main()
