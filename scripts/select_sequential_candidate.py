#!/usr/bin/env python3
"""Apply the pre-outcome, within-model sequential selection rule to both rounds."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODELS = {'gemma-4-e4b-it-qat-w4a16-ct', 'gemma-4-12b-it-qat-w4a16-ct'}
POLICIES = {'fixed', 'official_prompt', 'staged_history', 'staged_compact'}


def rank_rounds(rounds, task_ids):
    models = [manifest['plan']['model'] for _, manifest in rounds]
    if len(models) != 2 or set(models) != MODELS:
        raise ValueError('Complete both registered E4B and 12B rounds before selection')
    environments = {analysis['environment_sha256'] for analysis, _ in rounds}
    if len(environments) != 1:
        raise ValueError('Both model rounds must use the qualified common environment')
    counts = {}
    eligible = []
    for analysis, manifest in rounds:
        plan = manifest['plan']
        model = plan['model']
        if not analysis['review_complete'] or plan['per_task_seconds'] != 240 or plan['seed'] != 42 or plan['max_tool_calls'] != 40:
            raise ValueError('Require complete reviews and registered sampling/resource budgets')
        if set(plan['policies']) != POLICIES or {t['instance_id'] for t in plan['tasks']} != task_ids:
            raise ValueError('Do not select across different policies or development issues')
        counts[model] = {}
        rows_by_policy = {}
        if len(analysis['rows']) != len(task_ids) * len(POLICIES):
            raise ValueError('Unexpected or missing assigned trials')
        for policy in sorted(POLICIES):
            rows = [r for r in analysis['rows'] if r['policy'] == policy]
            if len(rows) != len(task_ids) or {r['instance_id'] for r in rows} != task_ids:
                raise ValueError('Every policy must run all six original development issues')
            if any(r['status'] not in {'accepted', 'rejected', 'agent_no_patch'} or not r['reviewed'] for r in rows):
                raise ValueError('Resolve infrastructure and review gaps before selection')
            counts[model][policy] = sum(r['status'] == 'accepted' for r in rows)
            rows_by_policy[policy] = rows
        strongest = max(counts[model][p] for p in ['fixed', 'official_prompt'])
        for candidate in ['staged_history', 'staged_compact']:
            accepted = counts[model][candidate]
            if accepted <= strongest:
                continue
            times = [r.get('agent_phase_seconds_including_setup') for r in rows_by_policy[candidate]]
            if not all(isinstance(t, (int, float)) and t > 0 for t in times):
                raise ValueError('Registered timing tie-break requires complete phase measurements')
            eligible.append({'model': model, 'candidate': candidate, 'accepted': accepted,
                             'margin_over_strongest_control': accepted - strongest,
                             'total_agent_seconds_including_setup': sum(times)})
    eligible.sort(key=lambda r: (-r['accepted'], -r['margin_over_strongest_control'],
                                 r['total_agent_seconds_including_setup'], r['candidate'], r['model']))
    return {'development_counts': counts, 'eligible_ranked': eligible,
            'selected': eligible[0] if eligible else None,
            'interpretation': 'Exploratory architecture selection across both preregistered model rounds. Eligibility is a strict within-model PASS improvement over both controls. Never attribute a base-model change to architecture; no new-task advantage is inferred here.'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--round', nargs=2, action='append', metavar=('ANALYSIS', 'MANIFEST'), required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError('Preserve the earlier selection record')
    rounds = []
    sources = []
    for analysis_name, manifest_name in args.round:
        analysis_path, manifest_path = Path(analysis_name), Path(manifest_name)
        analysis, manifest = json.loads(analysis_path.read_text()), json.loads(manifest_path.read_text())
        sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
        if analysis['manifest_sha256'] != sha(manifest_path):
            raise ValueError('Analysis is not bound to the supplied manifest')
        rounds.append((analysis, manifest))
        sources.append({'model': manifest['plan']['model'], 'analysis': str(analysis_path),
                        'analysis_sha256': sha(analysis_path), 'manifest': str(manifest_path),
                        'manifest_sha256': sha(manifest_path)})
    original = json.loads((ROOT / 'configs/architecture_v1.json').read_text())
    result = rank_rounds(rounds, {t['instance_id'] for t in original['development_tasks']})
    result.update(created_utc=datetime.now(timezone.utc).isoformat(), sources=sources)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
