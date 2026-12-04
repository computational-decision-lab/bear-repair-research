#!/usr/bin/env python3
"""Analyze every registered factorial arm; do not select a winner post hoc."""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import random
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'resources'))
from reproduce_evidence import paired_statistics

ARMS = ['fixed', 'staged_compact', 'budget_fixed_256', 'budget_compact_256']


def holm_adjust(p_values):
    adjusted = {}
    previous = 0.0
    ordered = sorted(p_values, key=p_values.get)
    for index, name in enumerate(ordered):
        value = p_values[name]
        if not 0 <= value <= 1:
            raise ValueError('Invalid planned-comparison probability')
        previous = max(previous, min(1.0, (len(ordered) - index) * value))
        adjusted[name] = previous
    return adjusted


def describe(pairs):
    values = [(int(p['budget_compact_256']) - int(p['budget_fixed_256'])) -
              (int(p['staged_compact']) - int(p['fixed'])) for p in pairs]
    return {'issues': len(values), 'mean_interaction': sum(values) / len(values) if values else None,
            'issue_interactions': dict(Counter(values))}


def interaction(pairs):
    summary = describe(pairs)
    rng = random.Random(20261112)
    values = [(int(p['budget_compact_256']) - int(p['budget_fixed_256'])) -
              (int(p['staged_compact']) - int(p['fixed'])) for p in pairs]
    n = len(values)
    draws = sorted(sum(rng.choice(values) for _ in values) / n for _ in range(10000))
    summary['exploratory_paired_issue_bootstrap_95_percentile'] = [draws[249], draws[9749]]
    return summary


def analyze(plan, analysis, requests):
    rows = analysis['rows']
    task_ids = [t['instance_id'] for t in plan['tasks']]
    repositories = {t['instance_id']: t['repo'] for t in plan['tasks']}
    expected = {(task, policy) for task in task_ids for policy in ARMS}
    actual = {(r['instance_id'], r['policy']) for r in rows}
    if (plan['policies'] != ARMS or actual != expected or len(rows) != len(expected)
            or not analysis['review_complete'] or not all(r['reviewed'] for r in rows)):
        raise ValueError('Need every registered assignment and completed hash-bound review')
    if any(r['status'] not in {'accepted', 'rejected', 'agent_no_patch'} for r in rows):
        raise ValueError('Unresolved outcomes prevent a complete factorial comparison')
    contrasts = [plan['primary_contrast'], *plan['secondary_contrasts']]
    comparisons = {c['candidate'] + ' minus ' + c['control']:
                   paired_statistics(rows, c['control'], c['candidate']) for c in contrasts}
    pairs = []
    for task in task_ids:
        pair = {r['policy']: r['status'] == 'accepted' for r in rows if r['instance_id'] == task}
        pair.update(instance_id=task, repo=repositories[task])
        pairs.append(pair)
    request_summary = {}
    for policy in ARMS:
        selected = [r for r in requests if r.get('policy') == policy]
        expected_budget = 256 if policy.endswith('_256') else 2048
        # Context compaction requests may omit tools; distinguish them from
        # repair responses when checking the delivered generation parameters.
        repair = [r for r in selected if r.get('tool_names')]
        if not repair:
            raise ValueError('No tool-bearing model requests for ' + policy)
        bad = []
        for row in repair:
            params = row.get('generation_parameters') or {}
            extra = params.get('extra_body') or {}
            if (extra.get('thinking_token_budget') != expected_budget
                    or (extra.get('chat_template_kwargs') or {}).get('enable_thinking') is not True
                    or params.get('seed') != plan['seed']
                    or params.get('temperature') != .2
                    or params.get('top_p') != .95
                    or params.get('max_completion_tokens') != 8192):
                bad.append(row['index'])
        request_summary[policy] = {'requests': len(selected), 'tool_bearing_requests': len(repair),
                                  'expected_thinking_budget': expected_budget,
                                  'mismatching_generation_request_indices': bad,
                                  'all_repair_requests_match_registered_parameters': not bad}
    return {'registered_primary': plan['primary_contrast'], 'planned_comparisons': comparisons,
            'holm_adjusted_exact_mcnemar_p_over_planned_contrasts': holm_adjust({
                name: value['two_sided_exact_mcnemar_p'] for name, value in comparisons.items()}),
            'factorial_interaction': interaction(pairs),
            'interaction_by_repository': {repo: describe([p for p in pairs if p['repo'] == repo])
                                          for repo in sorted(set(repositories.values()))},
            'issue_level_pairs': pairs, 'actual_request_generation': request_summary,
            'all_generation_delivery_matches': all(
                v['all_repair_requests_match_registered_parameters'] for v in request_summary.values()),
            'interpretation': 'Exploratory two-factor extension on eight issues and two repositories. '
                'No arm is selected and retested on the same cohort. All planned contrasts and '
                'interaction retained. Actual reasoning lengths may be below their declared caps. '
                'Issue bootstrap can understate repository dependence; a degenerate interval is '
                'not zero uncertainty, and nonsignificance does not establish equivalence. '
                'More verifier events alone do not establish useful verification or repair gains.'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    parser.add_argument('--analysis', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError('Preserve previous analysis')
    manifest_path = args.directory / 'run_manifest.json'
    request_path = args.directory / 'model_request_audit.jsonl'
    manifest = json.loads(manifest_path.read_text())
    analysis = json.loads(args.analysis.read_text())
    digest = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
    if analysis['manifest_sha256'] != digest(manifest_path):
        raise ValueError('Reviewed analysis belongs to another execution')
    requests = [json.loads(line) for line in request_path.read_text().splitlines() if line.strip()]
    report = analyze(manifest['plan'], analysis, requests)
    report.update(created_utc=datetime.now(timezone.utc).isoformat(),
                  manifest_sha256=digest(manifest_path), analysis_sha256=digest(args.analysis),
                  model_request_audit_sha256=digest(request_path))
    args.output.write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps({k: v for k, v in report.items() if k not in {'issue_level_pairs'}}, indent=2))


if __name__ == '__main__':
    main()
