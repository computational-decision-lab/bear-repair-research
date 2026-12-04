#!/usr/bin/env python3
"""Measure observed phase timing and tokens, retaining all assigned trials."""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import statistics


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def audit(directory):
    manifest_path = directory / 'run_manifest.json'
    manifest = json.loads(manifest_path.read_text())
    records = []
    for policy in manifest['plan']['policies']:
        if policy not in {'staged_history', 'staged_compact', 'budget_compact_256'}:
            continue
        for task in manifest['plan']['tasks']:
            instance = task['instance_id']
            raw_path = directory / 'per_run' / policy / (instance + '.json')
            trace_path = directory / 'results' / policy / 'traces' / ('trace_' + instance + '.json')
            raw, trace = json.loads(raw_path.read_text()), json.loads(trace_path.read_text())
            phases = {}
            for author in ['bear_draft', 'bear_verify']:
                events = [step for step in trace['steps'] if step.get('source') == 'agent'
                          and (step.get('extra') or {}).get('author') == author
                          and (step.get('extra') or {}).get('event_type') != 'system_instruction']
                times = [step['extra']['elapsed_s'] for step in events
                         if isinstance(step.get('extra', {}).get('elapsed_s'), (int, float))]
                metrics = [step['metrics'] for step in events if step.get('metrics')]
                phases[author] = {'observed': bool(events),
                    'first_observed_elapsed_s': min(times) if times else None,
                    'last_observed_elapsed_s': max(times) if times else None,
                    'recorded_prompt_tokens': sum(row.get('prompt_tokens', 0) for row in metrics),
                    'recorded_completion_tokens': sum(row.get('completion_tokens', 0) for row in metrics),
                    'events_with_recorded_metrics': len(metrics)}
            verifier_first = phases['bear_verify']['first_observed_elapsed_s']
            record = {'instance_id': instance, 'policy': policy,
                'raw_result_sha256': digest(raw_path), 'trace_sha256': digest(trace_path),
                'phases': phases,
                'configured_task_seconds': manifest['plan']['per_task_seconds'],
                'remaining_at_first_observed_verifier_event_s': max(0, manifest['plan']['per_task_seconds'] - verifier_first)
                    if verifier_first is not None else None,
                'session_timeout_recorded': 'session timeout' in str(raw.get('error_message') or '').lower(),
                'raw_resolved': raw.get('resolved'),
                'agent_phase_seconds_including_setup': (raw.get('agent_phase_metrics') or {}).get('seconds_including_setup_and_cleanup')}
            records.append(record)
    summary = {}
    for policy in sorted({r['policy'] for r in records}):
        rows = [r for r in records if r['policy'] == policy]
        remaining = [r['remaining_at_first_observed_verifier_event_s'] for r in rows
                     if r['remaining_at_first_observed_verifier_event_s'] is not None]
        summary[policy] = {'assigned': len(rows),
            'draft_observed': sum(r['phases']['bear_draft']['observed'] for r in rows),
            'verifier_observed': sum(r['phases']['bear_verify']['observed'] for r in rows),
            'no_verifier_and_session_timeout': sum(not r['phases']['bear_verify']['observed'] and r['session_timeout_recorded'] for r in rows),
            'median_remaining_at_first_observed_verifier_event_s': statistics.median(remaining) if remaining else None,
            'draft_recorded_completion_tokens': sum(r['phases']['bear_draft']['recorded_completion_tokens'] for r in rows),
            'verify_recorded_completion_tokens': sum(r['phases']['bear_verify']['recorded_completion_tokens'] for r in rows)}
    return {'created_utc': datetime.now(timezone.utc).isoformat(), 'manifest_sha256': digest(manifest_path),
            'summary': summary, 'records': records,
            'interpretation': 'Observed timing and metrics, not counterfactual causality or exact phase start times. First verifier event is after its first completed model response. Missing phase events and session timeouts are consistent with budget exhaustion; they do not isolate its causal mechanism. Model changes are not architecture gains.'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError('Preserve earlier timing audits')
    result = audit(args.directory)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result['summary'], indent=2))


if __name__ == '__main__':
    main()
