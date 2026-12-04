#!/usr/bin/env python3
"""Classify harness outcomes without treating infrastructure faults as patches."""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import re


SCORED_STATUSES = {'accepted', 'rejected', 'agent_no_patch'}


def classify(row):
    exit_code = row.get('test_exit_code')
    output = str(row.get('test_output') or '')
    error = str(row.get('error_message') or '')
    collection_failure = re.search(
        r'ERROR collecting|ImportError while importing|ModuleNotFoundError|'
        r'Interrupted:.*errors? during collection|no tests ran|'
        r'\b(?:ujson|orjson) must be installed\b', output, re.I)
    if row.get('resolved') is True:
        if exit_code == 0 and re.search(r'\b[1-9][0-9]* passed\b', output) and not collection_failure:
            return 'accepted'
        return 'verification_requires_review'
    if collection_failure or exit_code in {2, 3, 4, 5}:
        return 'verification_requires_review'
    if exit_code == 0:
        return 'verification_requires_review'
    if exit_code == 1 and re.search(r'\bFAILED\b|\b[1-9][0-9]* failed\b', output):
        return 'rejected'
    if exit_code == -1 and not row.get('agent_patch') and re.search(
        r'^Agent exceeded (?:session timeout|tool call budget|turns budget|maximum allowed LLM turns)', error):
        return 'agent_no_patch'
    if exit_code == -1 and not row.get('agent_patch') and (row.get('total_llm_calls') or 0)>0 and error.startswith('Agent completed execution without calling submit_patch'):
        return 'agent_no_patch'
    return 'infrastructure_error'


def summarize(rows, qualification=None):
    counts = {policy: dict(Counter(r['status'] for r in rows if r['policy'] == policy))
              for policy in ['fixed', 'bear']}
    paired = {}
    for row in rows:
        key = (row['instance_id'], row['policy'])
        if key in paired:
            raise ValueError(f'Duplicate trial: {key}')
        paired[key] = row
    valid = []
    excluded = []
    exclusion_reasons = {}
    for instance_id in sorted({r['instance_id'] for r in rows}):
        fixed = paired.get((instance_id, 'fixed'))
        bear = paired.get((instance_id, 'bear'))
        check = (qualification or {}).get('tasks', {}).get(instance_id, {})
        fingerprint = (qualification or {}).get('environment_sha256')
        reason = None
        if not check.get('eligible'):
            reason = check.get('reason', 'test_qualification_missing')
        elif not fingerprint or not all(r and r.get('environment_sha256') == fingerprint for r in [fixed, bear]):
            reason = 'environment_fingerprint_missing_or_mismatched'
        elif not fixed or not bear or any(r['status'] not in SCORED_STATUSES for r in [fixed, bear]):
            reason = 'incomplete_or_infrastructure_pair'
        elif any(r['status'] == 'accepted' and not r.get('patch_chars', 0) for r in [fixed, bear]):
            reason = 'accepted_empty_patch_requires_review'
        if reason is None:
            valid.append({'instance_id': instance_id, 'fixed': fixed['status'] == 'accepted',
                          'bear': bear['status'] == 'accepted'})
        else:
            excluded.append(instance_id)
            exclusion_reasons[instance_id] = reason
    return {'policy_outcomes': counts, 'valid_paired_tasks': valid,
            'excluded_incomplete_or_infrastructure_pairs': excluded,
            'pair_exclusion_reasons': exclusion_reasons,
            'note': 'Only reviewed complete trials can support repair-performance claims. '
                    'A six-task single-seed pilot cannot establish a general advantage.'}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('runs', type=Path)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--qualification', type=Path, required=True)
    args = parser.parse_args()
    report = summarize(json.loads(args.runs.read_text()), json.loads(args.qualification.read_text()))
    text = json.dumps(report, indent=2) + '\n'
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text)
    print(text)
