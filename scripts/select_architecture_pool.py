#!/usr/bin/env python3
"""Apply the pre-outcome scheduling amendment without forcing a winner."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

from select_sequential_candidate import rank_rounds

ROOT = Path(__file__).resolve().parents[1]


def checked_counts(round_data, task_ids, policies, model, environment):
    analysis, manifest = round_data
    plan = manifest['plan']
    if not analysis['review_complete'] or analysis['environment_sha256'] != environment:
        raise ValueError('Complete every registered review in the common qualified environment')
    if (plan['model'] != model or plan['seed'] != 42 or plan['per_task_seconds'] != 240
            or plan['max_tool_calls'] != 40 or set(plan['policies']) != set(policies)
            or {t['instance_id'] for t in plan['tasks']} != task_ids):
        raise ValueError('Model, assigned policies, issues or resource budgets differ from registration')
    if len(analysis['rows']) != len(task_ids)*len(policies):
        raise ValueError('Missing or unexpected assignment')
    counts, times = {}, {}
    for policy in policies:
        rows = [r for r in analysis['rows'] if r['policy'] == policy]
        if len(rows) != len(task_ids) or {r['instance_id'] for r in rows} != task_ids:
            raise ValueError('Every policy must include all development assignments')
        if any(not r['reviewed'] or r['status'] not in {'accepted','rejected','agent_no_patch'} for r in rows):
            raise ValueError('Resolve every review/infrastructure gap before ranking')
        counts[policy] = sum(r['status']=='accepted' for r in rows)
        times[policy] = [r.get('agent_phase_seconds_including_setup') for r in rows]
    return counts, times


def rank_pool(sequential, witness, primed, task_ids):
    # This also refuses a missing/unreviewed second model round.
    seq = rank_rounds(sequential, task_ids)
    environment = sequential[0][0]['environment_sha256']
    if witness is None:
        raise ValueError('The scheduling amendment requires the complete witness round')
    if seq['eligible_ranked'] and primed is not None:
        raise ValueError('Primed launch was conditional on no eligible sequential candidate')
    if not seq['eligible_ranked'] and primed is None:
        raise ValueError('Complete the registered conditional primed fallback before final selection')
    counts, eligible = {'sequential':seq['development_counts']}, []
    for entry in seq['eligible_ranked']:
        eligible.append({**entry, 'round':'sequential', 'controls':['fixed','official_prompt'],
                         'claim_scope':'Within-model staged workflow development result'})
    wc, wt = checked_counts(witness, task_ids,
        ['fixed','official_prompt','witness_current','witness_paired'],
        'gemma-4-12b-it-qat-w4a16-ct', environment)
    counts['witness'] = wc

    def consider(candidate, controls, candidate_times, model, round_name, scope):
        group = counts[round_name]
        strongest = max(group[p] for p in controls)
        if group[candidate] <= strongest:
            return
        if not all(isinstance(t,(int,float)) and t>0 for t in candidate_times):
            raise ValueError('Timing tie-break requires complete positive observed phase times')
        eligible.append({'model':model,'candidate':candidate,'accepted':group[candidate],
            'margin_over_strongest_control':group[candidate]-strongest,
            'total_agent_seconds_including_setup':sum(candidate_times),
            'round':round_name,'controls':controls,'claim_scope':scope})

    consider('witness_paired',['fixed','official_prompt','witness_current'],wt['witness_paired'],
        'gemma-4-12b-it-qat-w4a16-ct','witness','Paired-witness development result; semantic relevance still requires review')
    if wc['witness_current'] >= wc['witness_paired']:
        consider('witness_current',['fixed','official_prompt'],wt['witness_current'],
            'gemma-4-12b-it-qat-w4a16-ct','witness','Engineering result only; no counterfactual-mechanism benefit')
    if primed is not None:
        pc, pt = checked_counts(primed, task_ids,
            ['fixed','official_prompt','guarded','primed_guarded'],
            'gemma-4-e4b-it-qat-w4a16-ct', environment)
        counts['primed'] = pc
        consider('primed_guarded',['fixed','official_prompt','guarded'],pt['primed_guarded'],
            'gemma-4-e4b-it-qat-w4a16-ct','primed','Installed guarded workflow development result')
    eligible.sort(key=lambda r:(-r['accepted'],-r['margin_over_strongest_control'],
        r['total_agent_seconds_including_setup'],r['candidate'],r['model']))
    return {'development_counts':counts,'eligible_ranked':eligible,
        'selected':eligible[0] if eligible else None,
        'interpretation':'Exploratory search under the recorded pre-outcome scheduling amendment. Eligibility is within model; cross-model ranking does not establish architecture causality. No new-task advantage or forced winner.'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--sequential-round',nargs=2,action='append',required=True)
    parser.add_argument('--witness-round',nargs=2,required=True)
    parser.add_argument('--primed-round',nargs=2)
    parser.add_argument('--output',type=Path,required=True)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError('Preserve earlier selection records')
    sources = []
    def load_round(names):
        analysis_path, manifest_path = map(Path,names)
        analysis, manifest = json.loads(analysis_path.read_text()), json.loads(manifest_path.read_text())
        sha = lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
        if analysis['manifest_sha256'] != sha(manifest_path):
            raise ValueError('Analysis/manifest hash mismatch')
        sources.append({'analysis':str(analysis_path),'analysis_sha256':sha(analysis_path),
                        'manifest':str(manifest_path),'manifest_sha256':sha(manifest_path)})
        return analysis, manifest
    sequential = [load_round(names) for names in args.sequential_round]
    witness = load_round(args.witness_round)
    primed = load_round(args.primed_round) if args.primed_round else None
    original = json.loads((ROOT/'configs/architecture_v1.json').read_text())
    result = rank_pool(sequential,witness,primed,{t['instance_id'] for t in original['development_tasks']})
    result.update(created_utc=datetime.now(timezone.utc).isoformat(),sources=sources)
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result,indent=2))


if __name__=='__main__':
    main()
