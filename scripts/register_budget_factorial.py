#!/usr/bin/env python3
"""Register fresh task IDs and two factors without reading task contents."""
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    output = ROOT / 'configs/architecture_budget_factorial_v1.json'
    if output.exists():
        raise FileExistsError('Preserve the registered cohort')
    sources = ['configs/architecture_contract_development_v1.json',
               'configs/architecture_contract_independent_v2.json',
               'configs/architecture_reserved23_v1.json']
    plans = [json.loads((ROOT / p).read_text()) for p in sources]
    excluded = {t['instance_id'] for p in plans for t in p['tasks']} | {'fastapi_15661'}
    qualification_path = ROOT / 'results/architecture_v1/public_qualifications_v1.json'
    qualification = json.loads(qualification_path.read_text())
    rows = [json.loads(line) for line in (ROOT / 'data/official/tasks.jsonl').read_text().splitlines() if line.strip()]
    tasks = []
    for repo in ['fastapi/fastapi', 'Textualize/rich']:
        candidates = [r for r in rows if r['repo'] == repo and r['instance_id'] not in excluded
                      and qualification['tasks'].get(r['instance_id'], {}).get('eligible')]
        candidates.sort(key=lambda r: hashlib.sha256(('BEAR-budget-factorial-v1|' + r['instance_id']).encode()).hexdigest())
        if len(candidates) < 4:
            raise ValueError('Insufficient unused qualified task IDs')
        tasks.extend({k: r[k] for k in ['instance_id', 'repo', 'base_commit']} for r in candidates[:4])
    plan = {'created_utc': datetime.now(timezone.utc).isoformat(),
            'model': 'gemma-4-12b-it-qat-w4a16-ct', 'seed': 42,
            'per_task_seconds': 240, 'max_tool_calls': 40, 'max_turns': 60,
            'stage': 'independent_exploratory_budget_factorial_v1',
            'tasks': tasks,
            'policies': ['fixed', 'staged_compact', 'budget_fixed_256', 'budget_compact_256'],
            'factors': {'workflow': ['single_fixed', 'staged_compact'],
                        'per_response_thinking_budget': [2048, 256]},
            'primary_contrast': {'control': 'budget_fixed_256', 'candidate': 'budget_compact_256'},
            'secondary_contrasts': [
                {'control': 'fixed', 'candidate': 'budget_fixed_256'},
                {'control': 'staged_compact', 'candidate': 'budget_compact_256'},
                {'control': 'fixed', 'candidate': 'staged_compact'}],
            'interaction': '(compact256 - fixed256) - (compact2048 - fixed2048), paired per issue; preserve the sign and interval even if unfavorable.',
            'primary_endpoint': plans[0]['primary_endpoint'],
            'infra_rule': plans[0]['infra_rule'],
            'hypothesis': 'Lower per-response reasoning budget may permit useful verification under a fixed wall-clock deadline; activation is distinct from externally accepted repair.',
            'intervention': 'Only thinking_budget differs from the corresponding byte-identical fixed or compact workflow. Same prompts, tools, temperature, seed, output cap, model and deadline. No installation or contract changes.',
            'selection': 'Four qualified unused IDs per represented repository by SHA256(BEAR-budget-factorial-v1|id). Excludes six development issues, all23primary, all8conditional contract expansion, and inspectedfastapi15661. No task description, patch, acceptance label or primary result used in selection.',
            'excluded_ids': sorted(excluded),
            'source_plan_sha256': {p: hashlib.sha256((ROOT / p).read_bytes()).hexdigest() for p in sources},
            'qualification_sha256': hashlib.sha256(qualification_path.read_bytes()).hexdigest(),
            'launch_condition': 'CPU compilation and actual generation fields verified first. Both original primary GPU sessions must be terminal; count the separately queued contract session. At most two GPU sessions. Launch before16:45UTC only with buffer for complete cohort and review. No partial endpoint or outcome-dependent replacement.',
            'secondary_metrics': ['actual phase activation', 'executed checks and submission', 'recorded tokens', 'setup and agent time', 'accepted per observed agent hour', 'protected-test edits'],
            'limitations': 'Eight independent new issues from two repositories, single seed, exploratory extension after earlier architecture search. Per-response thinking_budget is a ceiling, not a guaranteed phase reserve or calibrated controller. No reliable population inference, equivalence or general superiority from small-sample nonsignificance.',
            'reporting': 'Keep all32assignments, including zero activation, invalid patches and negative contrasts. Do not choose the best arm on these outcomes and call the same data held-out confirmation. Include the study in the full search inventory and disclose all four planned contrasts and factorial interaction. Original23primary remains unchanged.',
            'new_task_agent_outcomes_inspected_before_registration': False,
            'primary_cohort_outcomes_inspected_before_registration': False}
    output.write_text(json.dumps(plan, indent=2) + '\n')
    print(json.dumps({'path': str(output), 'sha256': hashlib.sha256(output.read_bytes()).hexdigest(),
                      'tasks': [t['instance_id'] for t in tasks], 'assignments': 32}, indent=2))


if __name__ == '__main__':
    main()
