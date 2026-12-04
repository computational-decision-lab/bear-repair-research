#!/usr/bin/env python3
"""Expose actual witness-helper calls and child outcomes from frozen traces."""
from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

from workflow_activation import decoded, joined_calls

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'data/architecture_witness_v2'
REVIEWS = ROOT / 'results/architecture_v1/manual_witness_v2_review_v2.json'
OUTPUT = ROOT / 'results/architecture_v1/witness_v2_execution_analysis_v4.json'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def nested_json(value):
    """Decode the harness JSON envelope and its command stdout payload."""
    value = decoded(value)
    if not isinstance(value, dict):
        return {}
    stdout = value.get('stdout')
    if isinstance(stdout, str):
        parsed = decoded(stdout)
        if isinstance(parsed, dict):
            return parsed
    return value


def main():
    if OUTPUT.exists():
        raise FileExistsError('Preserve earlier execution analyses')
    manifest_path = DATA / 'run_manifest.json'
    manifest = json.loads(manifest_path.read_text())
    review = json.loads(REVIEWS.read_text())
    decisions = {(row['instance_id'], row['policy']): row for row in review['records']}
    records, aggregate = [], {}
    for policy in manifest['plan']['policies']:
        policy_rows = []
        for task in manifest['plan']['tasks']:
            instance = task['instance_id']
            trace_path = DATA / 'results' / policy / 'traces' / ('trace_' + instance + '.json')
            raw_path = DATA / 'per_run' / policy / (instance + '.json')
            trace, raw = json.loads(trace_path.read_text()), json.loads(raw_path.read_text())
            calls, unmatched = joined_calls(trace)
            installs, checks, status_queries = [], [], []
            for call in calls:
                observation = decoded(call.get('observation'))
                observation = observation if isinstance(observation, dict) else {}
                if call['function_name'] == 'run_skill_script' and call.get('arguments', {}).get('file_path') == 'scripts/install.py':
                    installs.append({'step_id': call['step_id'], 'status': observation.get('status'),
                                     'error_type': observation.get('error_type')})
                command = (call.get('arguments') or {}).get('command', '')
                if call['function_name'] == 'run_command' and 'bear_witness.py' in command:
                    is_check = 'bear_witness.py check' in command
                    is_status = 'bear_witness.py status' in command
                    if not (is_check or is_status):
                        continue
                    diagnostic = nested_json(observation)
                    entry = {'step_id': call['step_id'], 'command_kind': 'check' if is_check else 'status',
                             'tool_status': observation.get('status'),
                             'tool_exit_code': observation.get('exit_code'),
                             'diagnostic_status': diagnostic.get('status'),
                             'seconds': diagnostic.get('seconds'),
                             'current_child_status': (diagnostic.get('current') or {}).get('status'),
                             'current_source_function_site_count': (diagnostic.get('current') or {}).get('source_function_site_count'),
                             'baseline_child_status': (diagnostic.get('baseline') or {}).get('status'),
                             'baseline_failure_kind': diagnostic.get('baseline_failure_kind'),
                             'source_stable': diagnostic.get('source_stable_during_check')}
                    (checks if is_check else status_queries).append(entry)
            decision = decisions[(instance, policy)]
            row = {'instance_id': instance, 'policy': policy,
                   'external_status': decision['status'],
                   'raw_result_sha256': decision['raw_result_sha256'],
                   'trace_sha256': decision['trace_sha256'],
                   'tool_calls': len(calls), 'unmatched_observations': unmatched,
                   'installer_calls': installs, 'helper_check_calls': checks,
                   'helper_status_queries': status_queries,
                   'agent_phase_seconds_including_setup': (raw.get('agent_phase_metrics') or {}).get('seconds_including_setup_and_cleanup')}
            policy_rows.append(row)
            records.append(row)
        check_statuses = Counter(entry.get('current_child_status') or entry.get('diagnostic_status') or 'unparsed'
                                 for row in policy_rows for entry in row['helper_check_calls'])
        aggregate[policy] = {
            'assigned': len(policy_rows),
            'successful_installer_calls': sum(entry['status'] == 'success' for row in policy_rows for entry in row['installer_calls']),
            'assignments_with_helper_checks': sum(bool(row['helper_check_calls']) for row in policy_rows),
            'helper_check_invocations': sum(len(row['helper_check_calls']) for row in policy_rows),
            'helper_child_statuses': dict(check_statuses),
            'status_only_queries': sum(len(row['helper_status_queries']) for row in policy_rows),
            'externally_accepted': sum(row['external_status'] == 'accepted' for row in policy_rows),
            'total_agent_seconds_including_setup': sum(row['agent_phase_seconds_including_setup'] or 0 for row in policy_rows),
        }
    result = {'created_utc': datetime.now(timezone.utc).isoformat(),
              'manifest_sha256': sha(manifest_path), 'review_sha256': sha(REVIEWS),
              'environment_sha256': manifest['environment_sha256'],
              'all_assigned_traces_reviewed': len(records) == len(manifest['plan']['tasks']) * len(manifest['plan']['policies']),
              'supersedes': {'path': 'results/architecture_v1/witness_v2_execution_analysis_v3.json',
                             'sha256': sha(OUTPUT.with_name('witness_v2_execution_analysis_v3.json')),
                             'reason': 'The v3 status-query pattern required an extra space before the helper filename and missed calls written as python /tmp/bear_witness.py status. Check counts and outcome decisions are unchanged; status-only queries are now included.'},
              'aggregates': aggregate, 'records': records,
              'interpretation': 'The original helper frequently reports disconnected_check when its child actually timed out or rejected an invalid check. Retain child outcomes; outer labels are not semantic evidence. Installing or invoking a helper does not establish source-sensitive verification or repair benefit.'}
    OUTPUT.write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps({'aggregates': aggregate, 'records': len(records),
                      'all_assigned_traces_reviewed': result['all_assigned_traces_reviewed']}, indent=2))


if __name__ == '__main__':
    main()
