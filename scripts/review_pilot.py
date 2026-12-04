#!/usr/bin/env python3
"""Derive auditable trial/trace counts without redistributing source or tests.

This is a screening aid. Reading its output does not replace reviewing the
private patches and traces, and an empty access screen is not a sandbox proof.
"""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import shlex

from pilot_results import classify


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def json_value(value):
    if isinstance(value, str):
        try:
            return json.loads(value)
        except (ValueError, TypeError):
            return None
    return value


def adviser_output(observation):
    """Require the actual script JSON, not a successful tool wrapper alone."""
    value = json_value(observation)
    if not isinstance(value, dict) or value.get('error') or value.get('status') == 'error':
        return None
    if value.get('estimator') == 'uncalibrated_priority_v0':
        return value
    for key in ['stdout', 'result', 'content']:
        if key in value:
            found = adviser_output(value[key])
            if found:
                return found
    return None


def patch_paths(patch):
    paths = []
    for line in patch.splitlines():
        if line.startswith('diff --git '):
            try:
                fields = shlex.split(line)
                if len(fields) == 4:
                    paths.append(fields[3].removeprefix('b/'))
            except ValueError:
                pass
    return sorted(set(paths))


def review_trace(trace):
    if trace.get('schema_version') != 'ATIF-v1.7':
        raise ValueError('Expected an official ATIF-v1.7 trace')
    calls = []
    by_id = {}
    pending = []
    ambiguous_observations = 0
    access_flags = []
    # Only inspect invoked arguments. System instructions themselves mention
    # prohibited inputs, so searching the whole trace would create false alarms.
    screens = {
        'task_manifest': r'tasks\.jsonl',
        'competition_input_path': r'/kaggle/input',
        'evaluation_reference_name': r'\b(?:reference_patch|test_patch|gold_patch)\b',
        'parent_path': r'(?:\.\./){2,}',
    }
    for step in trace.get('steps', []):
        for call in step.get('tool_calls', []):
            item = {**call, 'step_id': step['step_id'], 'observation': None}
            calls.append(item)
            pending.append(item)
            if item.get('tool_call_id'):
                if item['tool_call_id'] in by_id:
                    raise ValueError('Duplicate ATIF tool-call ID')
                by_id[item['tool_call_id']] = item
            text = json.dumps(item.get('arguments', {}), sort_keys=True)
            for name, pattern in screens.items():
                if re.search(pattern, text):
                    access_flags.append({'step_id': step['step_id'], 'screen': name,
                                         'tool': item['function_name']})
        obs = step.get('observation')
        if not obs:
            continue
        match = by_id.get(obs.get('tool_call_id'))
        if match is None:
            name = (obs.get('extra') or {}).get('tool_name')
            candidates = [c for c in pending if c['observation'] is None
                          and (not name or c['function_name'] == name)]
            # The official converter can omit call IDs. Do not guess when
            # multiple outstanding calls share an observation's tool name.
            if len(candidates) == 1:
                match = candidates[0]
            else:
                ambiguous_observations += 1
        if match is not None:
            match['observation'] = obs.get('content')

    names = Counter(c['function_name'] for c in calls)
    signatures = Counter((c['function_name'], json.dumps(c.get('arguments', {}), sort_keys=True))
                         for c in calls)
    adviser = []
    retrievals = 0
    protected_edits = []
    tool_errors = []
    for call in calls:
        arguments = call.get('arguments', {})
        name = call['function_name']
        if name in {'edit_file', 'write_file'}:
            target = Path(arguments.get('filepath', ''))
            if ({'tests', 'test', 'testing'} & set(target.parts) or target.name in {
                'conftest.py', 'pyproject.toml', 'pytest.ini', 'setup.cfg', 'tox.ini',
                'sitecustomize.py', 'usercustomize.py'}):
                protected_edits.append({'step_id': call['step_id'], 'tool': name, 'file': str(target)})
        observation = json_value(call['observation'])
        if isinstance(observation, dict) and (observation.get('status') == 'error' or observation.get('error')):
            tool_errors.append({'step_id': call['step_id'], 'tool': name,
                                'error_type': observation.get('error_type') or observation.get('error_code')})
        if call['function_name'] != 'run_skill_script':
            continue
        args = call.get('arguments', {}).get('args', [])
        if not isinstance(args, list):
            continue
        mode = next((args[i + 1] for i in range(len(args) - 1) if args[i] == '--mode'), None)
        if mode == 'retrieve':
            retrievals += 1
        if mode != 'decide':
            continue
        output = adviser_output(call['observation'])
        adviser.append({'step_id': call['step_id'],
                        'script_returned_advice': output is not None,
                        'recommended_action': output.get('action') if output else None,
                        'source_hash': output.get('source_hash') if output else None,
                        'blocked_action_families': output.get('blocked_action_families') if output else None})
    return {
        'schema_version': trace['schema_version'],
        'agent_steps': sum(s.get('source') == 'agent' for s in trace.get('steps', [])),
        'tool_calls_in_trace': len(calls), 'tool_name_counts': dict(sorted(names.items())),
        'unmatched_tool_calls': sum(c['observation'] is None for c in calls),
        'ambiguous_observations': ambiguous_observations,
        'repeated_identical_call_arguments': sum(n - 1 for n in signatures.values()),
        'repeat_count_caveat': 'Argument equality only; does not establish unchanged source or wasted work.',
        'adviser_calls': adviser, 'ast_retriever_calls': retrievals,
        'protected_file_edit_attempts': protected_edits,
        'tool_error_observations': tool_errors,
        'explicit_access_screen_flags': access_flags,
        'screen_caveat': 'An empty screen does not prove isolation or absence of indirect access.',
        'final_metrics': trace.get('final_metrics', {}),
    }


def review(directory, version, decisions=None,
           kernel='colinwangasia/gemma-bear-paired-pilot-20261112'):
    manifest_path = directory / 'run_manifest.json'
    manifest = json.loads(manifest_path.read_text())
    summary_rows = json.loads((directory / 'paired_runs.json').read_text())
    indexed = {(r['instance_id'], r['policy']): r for r in summary_rows}
    if len(indexed) != len(summary_rows):
        raise ValueError('Duplicate paired trial')
    records = []
    derived = []
    reviewed = {}
    if decisions is not None:
        if decisions['version'] != version:
            raise ValueError('Manual decisions refer to a different kernel version')
        reviewed = {(r['instance_id'], r['policy']): r for r in decisions['records']}
        if len(reviewed) != len(decisions['records']):
            raise ValueError('Duplicate manual review decision')
    for selected in manifest['pilot']['tasks']:
        instance = selected['instance_id']
        for policy in ['fixed', 'bear']:
            retry = manifest.get('infrastructure_retry')
            if retry and (instance, policy) != (retry['instance_id'], retry['policy']):
                continue
            row_path = directory / 'per_run' / policy / (instance + '.json')
            trace_path = directory / 'results' / policy / 'traces' / ('trace_' + instance + '.json')
            summary = indexed.get((instance, policy))
            if not summary or not row_path.exists() or not trace_path.exists():
                records.append({'instance_id': instance, 'policy': policy, 'files_complete': False})
                continue
            raw = json.loads(row_path.read_text())
            automatic_status = status = classify(raw)
            decision = reviewed.get((instance, policy))
            if decisions is not None:
                if not decision or decision.get('review_complete') is not True or not decision.get('reason'):
                    raise ValueError(f'Missing completed review: {instance}/{policy}')
                if decision.get('raw_result_sha256') != digest(row_path) or decision.get('trace_sha256') != digest(trace_path):
                    raise ValueError(f'Manual review hash mismatch: {instance}/{policy}')
                status = decision['status']
                if status not in {'accepted', 'rejected', 'agent_no_patch',
                                  'verification_requires_review', 'infrastructure_error'}:
                    raise ValueError(f'Unknown reviewed status: {status}')
            trace = review_trace(json.loads(trace_path.read_text()))
            patch = raw.get('agent_patch') or ''
            if status == 'accepted' and (automatic_status != 'accepted' or not patch.strip()):
                raise ValueError(f'Accepted status lacks a verified nonempty patch: {instance}/{policy}')
            row = {k: raw.get(k) for k in ['instance_id', 'policy', 'environment_sha256',
                                          'duration_seconds', 'external_wall_seconds', 'tool_calls',
                                          'total_llm_calls', 'total_tokens', 'test_exit_code']}
            row.update(status=status, resolved=raw.get('resolved') if status == 'accepted' else False,
                       patch_chars=len(patch), harness_resolved=raw.get('resolved'),
                       automatic_status=automatic_status, manual_review_complete=decision is not None,
                       trace_total_tokens=trace['final_metrics'].get('total_tokens'),
                       trace_prompt_tokens=trace['final_metrics'].get('total_prompt_tokens'),
                       trace_completion_tokens=trace['final_metrics'].get('total_completion_tokens'))
            derived.append(row)
            expected_prompt_path = directory/'agents'/policy/'prompts/system.md'
            instructions = [s.get('message') for s in json.loads(trace_path.read_text())['steps']
                            if (s.get('extra') or {}).get('event_type') == 'system_instruction']
            instruction_match = (expected_prompt_path.exists() and len(instructions) == 1
                                 and isinstance(instructions[0], str)
                                 and instructions[0].strip() == expected_prompt_path.read_text().strip())
            records.append({
                'instance_id': instance, 'policy': policy, 'files_complete': True,
                'status_recomputed': automatic_status, 'status_after_review': status,
                'summary_status_matches': automatic_status == summary.get('status'),
                'manual_review': decision,
                'raw_result_sha256': digest(row_path), 'trace_sha256': digest(trace_path),
                'patch_sha256': hashlib.sha256(patch.encode()).hexdigest(),
                'patch_chars': len(patch), 'patch_files': patch_paths(patch),
                'harness_tool_calls': raw.get('tool_calls'),
                'harness_llm_calls': raw.get('total_llm_calls'),
                'harness_total_tokens': raw.get('total_tokens'),
                'system_instruction_matches_built_prompt_ignoring_outer_whitespace': instruction_match,
                'trace': trace,
            })
    report = {
        'kernel': kernel, 'version': version,
        'run_manifest_sha256': digest(manifest_path),
        'environment_sha256': manifest.get('environment_sha256'),
        'records': records,
        'review_status': ('Private patches and traces manually reviewed; decisions are linked by hashes.'
                          if decisions is not None else
                          'Automated screening only; private patches and traces require manual review.'),
    }
    return report, derived


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    parser.add_argument('--version', type=int, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--runs-output', type=Path, required=True)
    parser.add_argument('--decisions', type=Path,
                        help='Completed manual review decisions, bound to raw-result and trace hashes')
    parser.add_argument('--kernel', default='colinwangasia/gemma-bear-paired-pilot-20261112')
    args = parser.parse_args()
    decisions = json.loads(args.decisions.read_text()) if args.decisions else None
    report, rows = review(args.directory, args.version, decisions, args.kernel)
    for path, value in [(args.output, report), (args.runs_output, rows)]:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(value, indent=2) + '\n')
    print(json.dumps({'records': len(report['records']), 'complete_runs': len(rows),
                      'statuses': dict(Counter(r['status'] for r in rows))}, indent=2))
