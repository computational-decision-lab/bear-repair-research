#!/usr/bin/env python3
"""Wait for an existing GPU slot, then launch exactly one frozen development run.

This reads session states only, never primary-cohort repair outcomes. It is an
ordinary foreground process, not a scheduler or a duplicate retry policy.
"""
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
PRIMARY = ["colinwangasia/gemma-bear-reserved23-s0-20261112",
           "colinwangasia/gemma-bear-reserved23-s1-20261112"]


def states():
    from kagglesdk.kernels.types.kernels_api_service import ApiGetKernelSessionStatusRequest
    result = {}
    with client() as api:
        for kernel in PRIMARY:
            request = ApiGetKernelSessionStatusRequest()
            request.user_name, request.kernel_slug = kernel.split('/', 1)
            record = json.loads(str(api.kernels.kernels_api_client.get_kernel_session_status(request)))
            result[kernel] = record['status']
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cutoff-utc', required=True)
    args = parser.parse_args()
    cutoff = datetime.fromisoformat(args.cutoff_utc.replace('Z', '+00:00'))
    directory = ROOT / 'kaggle/assertion_contract_development_v1'
    launch = ROOT / 'results/evidence_contract_v1/development_v1_launch.json'
    preflight = json.loads((ROOT / 'results/evidence_contract_v1/preflight_v1_verified.json').read_text())
    assert preflight['all_five_built_policies_match_remote']
    assert preflight['environment_matches_qualification']
    staged = json.loads((directory / 'asset_hashes.json').read_text())
    assert hashlib.sha256((directory / 'experiment.py').read_bytes()).hexdigest() == staged['script_sha256']
    assert staged['plan_sha256'] == hashlib.sha256(
        (ROOT / 'configs/architecture_contract_development_v1.json').read_bytes()).hexdigest()
    assert len(staged['plan']['tasks']) * len(staged['plan']['policies']) == 30
    # Exclusive creation prevents two copies of this monitor from launching.
    lock = ROOT / 'results/evidence_contract_v1/development_v1_monitor_lock.json'
    with lock.open('x') as handle:
        json.dump({'started_utc': datetime.now(timezone.utc).isoformat(),
                   'cutoff_utc': cutoff.isoformat(), 'stage_sha256': staged['script_sha256'],
                   'policy': 'At most one added GPU after a primary session is confirmed terminal; no outcome inspection.'}, handle)
    terminal = {'COMPLETE', 'ERROR', 'CANCELLED', 'FAILED'}
    while not launch.exists():
        now = datetime.now(timezone.utc)
        if now >= cutoff:
            print(json.dumps({'stopped': 'Insufficient deadline buffer; no GPU launched',
                              'utc': now.isoformat()}), flush=True)
            return
        try:
            observed = states()
        except Exception as exc:
            # Unknown state is never permission to create another GPU session.
            print(json.dumps({'utc': now.isoformat(), 'state_lookup_error': type(exc).__name__,
                              'action': 'Continue waiting; no launch'}), flush=True)
            time.sleep(45)
            continue
        print(json.dumps({'utc': now.isoformat(), 'primary_session_states': observed}), flush=True)
        if all(s in terminal | {'RUNNING', 'QUEUED'} for s in observed.values()) and any(
                s in terminal for s in observed.values()):
            admission = ROOT / 'results/evidence_contract_v1/development_v1_gpu_admission.json'
            with admission.open('x') as handle:
                json.dump({'checked_utc': now.isoformat(), 'primary_session_states': observed,
                           'maximum_active_gpu_sessions_after_launch': 2,
                           'inspected_primary_repair_outcomes': False}, handle, indent=2)
            subprocess.run([sys.executable, str(ROOT / 'scripts/kaggle_experiment.py'), 'push',
                            str(directory), '--record', str(launch)], cwd=ROOT, check=True)
            return
        time.sleep(45)
    print(json.dumps({'stopped': 'Launch record already exists; no duplicate push'}), flush=True)


if __name__ == '__main__':
    main()
