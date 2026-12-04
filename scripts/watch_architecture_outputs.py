#!/usr/bin/env python3
"""Collect a single authorized private run after a confirmed launch/completion.

This foreground watcher never launches or retries GPU work, inspects no repair
outcomes for selection, and never marks manual review complete.
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import time

from fetch_competition import client
from fetch_kernel_output import fetch
from check_architecture_identity import inspect


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--launch-record', type=Path, required=True)
    parser.add_argument('--staged', type=Path, required=True)
    parser.add_argument('--destination', type=Path, required=True)
    parser.add_argument('--qualification', type=Path, required=True)
    parser.add_argument('--identity-output', type=Path, required=True)
    parser.add_argument('--stop-utc', required=True)
    args = parser.parse_args()
    stop = datetime.fromisoformat(args.stop_utc.replace('Z', '+00:00'))
    lock = args.identity_output.with_suffix('.watch_lock.json')
    with lock.open('x') as handle:
        json.dump({'started_utc': datetime.now(timezone.utc).isoformat(),
                   'launch_record': str(args.launch_record), 'stop_utc': args.stop_utc,
                   'policy': 'Read status, then download and check artifact identity only. No GPU push or review labels.'}, handle)
    if args.identity_output.exists():
        raise FileExistsError('Preserve earlier identity verification')
    while datetime.now(timezone.utc) < stop:
        if not args.launch_record.is_file():
            time.sleep(45)
            continue
        launch = json.loads(args.launch_record.read_text())['response']
        if launch.get('error') or not launch.get('versionNumber'):
            print('Launch did not succeed; no retry or GPU work', flush=True)
            return
        kernel = launch['ref'].removeprefix('/code/')
        try:
            from kagglesdk.kernels.types.kernels_api_service import ApiGetKernelSessionStatusRequest
            with client() as api:
                request = ApiGetKernelSessionStatusRequest()
                request.user_name, request.kernel_slug = kernel.split('/', 1)
                status = json.loads(str(api.kernels.kernels_api_client.get_kernel_session_status(request)))
        except Exception as exc:
            print(json.dumps({'status_read_error': type(exc).__name__,
                              'action': 'Wait; never infer completion'}), flush=True)
            time.sleep(45)
            continue
        print(json.dumps({'utc': datetime.now(timezone.utc).isoformat(),
                          'kernel': kernel, 'status': status['status']}), flush=True)
        if status['status'] in {'COMPLETE', 'ERROR', 'CANCELLED', 'FAILED'}:
            fetch(kernel, args.destination, ['*'])
            record = inspect(args.destination, args.staged, args.qualification)
            record.update(kernel=kernel, kernel_terminal_status=status['status'],
                          outcome_review_complete=False)
            with args.identity_output.open('x') as handle:
                json.dump(record, handle, indent=2)
            print(json.dumps({'all_assigned_artifacts_identical': True,
                              'outcome_review_complete': False}), flush=True)
            return
        time.sleep(45)
    print(json.dumps({'utc': datetime.now(timezone.utc).isoformat(),
                      'stopped': 'Collection deadline reached; no completion or efficacy claim.'}), flush=True)


if __name__ == '__main__':
    main()
