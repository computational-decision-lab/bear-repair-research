#!/usr/bin/env python3
"""Use the registered schedule-only fallback if the first window expires."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time

from run_budget_after_primary import statuses, PRIMARY

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / 'results/architecture_v1'


def main():
    stop = datetime.fromisoformat('2026-11-12T17:00:00+00:00')
    stage = ROOT / 'kaggle/budget_factorial_v2_schedule'
    verification = json.loads((BASE / 'budget_factorial_v2_schedule_verified.json').read_text())
    if not verification['all_nonplan_source_assets_byte_identical_to_preflighted_v1']:
        raise ValueError('Fallback has not matched the preflighted method')
    if hashlib.sha256((stage / 'experiment.py').read_bytes()).hexdigest() != verification['new_script_sha256']:
        raise ValueError('Frozen fallback changed')
    launch = BASE / 'budget_factorial_v2_schedule_launch.json'
    with (BASE / 'budget_factorial_v2_schedule_monitor_lock.json').open('x') as handle:
        json.dump({'started_utc': datetime.now(timezone.utc).isoformat(),
                   'stop_utc': stop.isoformat(), 'policy': 'Only if original window expired without launch; wait both primary terminal; maximum two GPUs.'}, handle)
    terminal = {'COMPLETE', 'ERROR', 'CANCELLED', 'FAILED'}
    while datetime.now(timezone.utc) < stop:
        if (BASE / 'budget_factorial_v1_launch.json').exists() or launch.exists():
            print('A budget study already has a launch record; no fallback or retry', flush=True)
            return
        if not (BASE / 'budget_factorial_v1_not_launched.json').exists():
            time.sleep(45)
            continue
        try:
            primary = statuses(PRIMARY)
            if not all(state in terminal for state in primary.values()):
                time.sleep(45)
                continue
            contract_path = ROOT / 'results/evidence_contract_v1/development_v1_launch.json'
            if not contract_path.exists():
                time.sleep(45)
                continue
            contract = json.loads(contract_path.read_text())['response']
            if contract.get('error') or not contract.get('versionNumber'):
                raise ValueError('Unresolved other GPU launch')
            other = statuses([contract['ref'].removeprefix('/code/')])
            if not all(state in terminal | {'RUNNING', 'QUEUED'} for state in other.values()):
                raise ValueError('Unknown other GPU state')
        except Exception as exc:
            print(json.dumps({'status_error': type(exc).__name__, 'action': 'Wait; no launch'}), flush=True)
            time.sleep(45)
            continue
        with (BASE / 'budget_factorial_v2_schedule_gpu_admission.json').open('x') as handle:
            json.dump({'checked_utc': datetime.now(timezone.utc).isoformat(),
                       'primary_states': primary, 'other_gpu_state': other,
                       'v1_did_not_launch': True, 'maximum_active_gpu_sessions_after_launch': 2,
                       'repair_outcomes_used_for_admission': False}, handle, indent=2)
        subprocess.run([sys.executable, str(ROOT / 'scripts/kaggle_experiment.py'), 'push',
                        str(stage), '--record', str(launch)], cwd=ROOT, check=True)
        return
    record = {'checked_utc': datetime.now(timezone.utc).isoformat(),
              'reason': 'Neither launch window provided safe admission; no fallback launched.'}
    with (BASE / 'budget_factorial_v2_schedule_not_launched.json').open('x') as handle:
        json.dump(record, handle, indent=2)
    print(json.dumps(record), flush=True)


if __name__ == '__main__':
    main()
