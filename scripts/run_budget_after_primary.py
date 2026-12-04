#!/usr/bin/env python3
"""Launch the frozen budget study only after both original GPU shards finish."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time

from fetch_competition import client

ROOT = Path(__file__).resolve().parents[1]
PRIMARY = ['colinwangasia/gemma-bear-reserved23-s0-20261112',
           'colinwangasia/gemma-bear-reserved23-s1-20261112']


def statuses(kernels):
    from kagglesdk.kernels.types.kernels_api_service import ApiGetKernelSessionStatusRequest
    observed = {}
    with client() as api:
        for kernel in kernels:
            request = ApiGetKernelSessionStatusRequest()
            request.user_name, request.kernel_slug = kernel.split('/', 1)
            row = json.loads(str(api.kernels.kernels_api_client.get_kernel_session_status(request)))
            observed[kernel] = row['status']
    return observed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cutoff-utc', required=True)
    args = parser.parse_args()
    cutoff = datetime.fromisoformat(args.cutoff_utc.replace('Z', '+00:00'))
    stage = ROOT / 'kaggle/budget_factorial_v1'
    base = ROOT / 'results/architecture_v1'
    launch_path = base / 'budget_factorial_v1_launch.json'
    preflight = json.loads((base / 'budget_factorial_v1_preflight_verified.json').read_text())
    if not preflight['all_four_built_policies_match_gpu_stage'] or not preflight['environment_matches_qualification']:
        raise ValueError('Real CPU preflight has not matched the frozen GPU build')
    staged = json.loads((stage / 'asset_hashes.json').read_text())
    if hashlib.sha256((stage / 'experiment.py').read_bytes()).hexdigest() != staged['script_sha256']:
        raise ValueError('Frozen GPU script changed')
    if staged['plan_sha256'] != hashlib.sha256((ROOT / 'configs/architecture_budget_factorial_v1.json').read_bytes()).hexdigest():
        raise ValueError('Registered cohort changed')
    with (base / 'budget_factorial_v1_monitor_lock.json').open('x') as handle:
        json.dump({'started_utc': datetime.now(timezone.utc).isoformat(),
                   'cutoff_utc': cutoff.isoformat(), 'script_sha256': staged['script_sha256'],
                   'policy': 'Wait both original shards terminal and account for separately queued contract GPU.'}, handle)
    terminal = {'COMPLETE', 'ERROR', 'FAILED', 'CANCELLED'}
    while not launch_path.exists():
        now = datetime.now(timezone.utc)
        if now >= cutoff:
            record = {'utc': now.isoformat(), 'reason': 'No sufficient deadline buffer; no GPU launched.'}
            with (base / 'budget_factorial_v1_not_launched.json').open('x') as handle:
                json.dump(record, handle, indent=2)
            print(json.dumps(record), flush=True)
            return
        try:
            primary = statuses(PRIMARY)
            print(json.dumps({'utc': now.isoformat(), 'primary_states': primary}), flush=True)
            if not all(value in terminal for value in primary.values()):
                time.sleep(45)
                continue
            # The contract monitor can be between its admission and push.
            # Wait for its durable response to avoid racing two launchers.
            contract_path = ROOT / 'results/evidence_contract_v1/development_v1_launch.json'
            if not contract_path.is_file():
                time.sleep(45)
                continue
            contract = json.loads(contract_path.read_text())['response']
            if contract.get('error') or not contract.get('versionNumber'):
                raise ValueError('Contract launch is unresolved; do not infer a free slot')
            slug = contract['ref'].removeprefix('/code/')
            state = statuses([slug])
            if not all(v in terminal | {'RUNNING', 'QUEUED'} for v in state.values()):
                raise ValueError('Unknown state of the separately queued GPU')
        except Exception as exc:
            print(json.dumps({'utc': now.isoformat(), 'status_error': type(exc).__name__,
                              'action': 'No launch; continue waiting'}), flush=True)
            time.sleep(45)
            continue
        with (base / 'budget_factorial_v1_gpu_admission.json').open('x') as handle:
            json.dump({'checked_utc': now.isoformat(), 'primary_states': primary,
                       'other_gpu_state': state, 'maximum_active_gpu_sessions_after_launch': 2,
                       'primary_repair_outcomes_inspected_for_admission': False}, handle, indent=2)
        subprocess.run([sys.executable, str(ROOT / 'scripts/kaggle_experiment.py'), 'push',
                        str(stage), '--record', str(launch_path)], cwd=ROOT, check=True)
        return
    print('Launch record exists; no duplicate push', flush=True)


if __name__ == '__main__':
    main()
