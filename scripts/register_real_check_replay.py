#!/usr/bin/env python3
"""Freeze every observed helper check from one completed development round.

All source traces and script shapes were already available for development.
This is retrospective diagnostic replay, never untouched repair evaluation.
"""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re

from workflow_activation import decoded, joined_calls

ROOT = Path(__file__).resolve().parents[1]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def heredoc(command):
    header = re.search(r"cat\s*<<\s*(['\"])(\w+)\1\s*>\s*/tmp/bear_repro\.py\s*\n", command)
    if not header:
        return None
    rest = command[header.end():]
    ending = re.search(r'^' + re.escape(header.group(2)) + r'\s*$', rest, re.M)
    if ending is None:
        raise ValueError('Unterminated known witness heredoc')
    return rest[:ending.start()]


def main():
    directory = ROOT / 'data/real_check_replay_v1'
    plan_path = ROOT / 'configs/real_check_replay_v1.json'
    if directory.exists() or plan_path.exists():
        raise FileExistsError('Preserve earlier replay registration')
    data = ROOT / 'data/architecture_witness_v2'
    manifest_path = data / 'run_manifest.json'
    manifest = json.loads(manifest_path.read_text())
    cases = []
    for policy in ['witness_current', 'witness_paired']:
        for task in manifest['plan']['tasks']:
            instance = task['instance_id']
            trace_path = data / 'results' / policy / 'traces' / ('trace_' + instance + '.json')
            trace = json.loads(trace_path.read_text())
            calls, unmatched = joined_calls(trace)
            if unmatched:
                raise ValueError('Ambiguous source trace')
            witness, write_step, edits = None, None, []
            for call in calls:
                observation = decoded(call.get('observation')) or {}
                if not isinstance(observation, dict):
                    observation = {}
                args = call.get('arguments') or {}
                if call['function_name'] == 'edit_file' and observation.get('status') == 'ok':
                    edits.append({key: args[key] for key in ['filepath', 'old_string', 'new_string']}
                                 | {'allow_multiple': args.get('allow_multiple', False), 'step_id': call['step_id']})
                if call['function_name'] != 'run_command':
                    continue
                command = args.get('command', '')
                candidate = heredoc(command)
                if candidate is not None and observation.get('status') == 'ok' and observation.get('exit_code') == 0:
                    witness, write_step = candidate, call['step_id']
                if re.search(r'\bpython(?:3)?\s+/tmp/bear_witness\.py\s+check\s+/tmp/bear_repro\.py\b', command):
                    if witness is None:
                        raise ValueError('Cannot reconstruct original script')
                    snapshot = 'snapshots/' + instance + '.tgz'
                    cases.append({'instance_id': instance, 'policy': policy, 'check_step': call['step_id'],
                        'witness_write_step': write_step, 'witness': witness,
                        'witness_sha256': hashlib.sha256(witness.encode()).hexdigest(),
                        'trace_sha256': sha(trace_path), 'snapshot': snapshot,
                        'snapshot_sha256': manifest['task_input_hashes'][instance][snapshot]['sha256'],
                        'successful_native_edits_before_check': list(edits),
                        'original_tool_exit_code': observation.get('exit_code')})
    if len(cases) != 10:
        raise ValueError('Expected all ten original helper invocations, no exclusions')
    directory.mkdir(parents=True)
    capsule = directory / 'private_capsule.json'
    capsule.write_text(json.dumps({'cases': cases}, indent=2) + '\n')
    plan = {'registered_utc': datetime.now(timezone.utc).isoformat(),
        'study': 'Retrospective diagnostic replay of every helper invocation in the frozen source-witness development round',
        'cases': [{key: value for key, value in row.items() if key not in
                   {'witness', 'successful_native_edits_before_check'}} for row in cases],
        'case_count': len(cases), 'independent_issue_count': len({r['instance_id'] for r in cases}),
        'source_manifest_sha256': sha(manifest_path), 'private_capsule_sha256': sha(capsule),
        'environment_sha256': manifest['environment_sha256'],
        'source_reconstruction': 'Snapshot baseline plus only successful native edit_file calls observed before each check. Known quoted witness heredocs are parsed; no recorded shell commands are replayed. Source scripts/trace shapes were already inspected.',
        'selection': 'All ten original helper checks; includes invalid checks, repeated scripts and every failure. Not held-out or model-independent checks.',
        'comparators': ['frozen_v4_paired', 'assertion_contract_v1_paired'],
        'reported': ['current and starting child status', 'source-call observations', 'static supported-shape coverage',
                     'partial assertion linkage', 'diagnostic certificate', 'cost', 'reconstruction completeness'],
        'limits': 'Zero model calls. Retrospective replay does not recover original timing, change delivered original results, establish repair gains or measure semantic diagnostic accuracy. Identical repeated witnesses are retained but not independent. No original shell command, reference patch or acceptance label is executed/used.',
        'distribution': 'Private capsule contains original generated scripts and edits; public-ready resources use aggregates and hashes only.'}
    plan_path.write_text(json.dumps(plan, indent=2) + '\n')
    print(json.dumps({'plan': str(plan_path), 'plan_sha256': sha(plan_path),
        'cases': len(cases), 'issues': plan['independent_issue_count'],
        'unique_scripts': len({r['witness_sha256'] for r in cases}), 'capsule': str(capsule)}, indent=2))


if __name__ == '__main__':
    main()
