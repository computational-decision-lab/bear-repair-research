#!/usr/bin/env python3
"""Export allowlisted real-check observations, never check bodies or edits."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'resources'))
from reproduce_evidence import real_check_summary


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def export(raw_path, plan_path, verification_path):
    raw, plan, verified = [json.loads(p.read_text())
                           for p in [raw_path, plan_path, verification_path]]
    if (digest(raw_path) != verified['result_sha256'] or
            digest(plan_path) != verified['plan_sha256'] or
            raw['plan_sha256'] != digest(plan_path)):
        raise ValueError('Replay provenance differs from verified inputs')
    if not raw['source_environment_matches'] or raw['model_calls'] != 0:
        raise ValueError('Expected a matching zero-model-call replay')
    expected = {(r['instance_id'], r['policy'], r['check_step']): r for r in plan['cases']}
    records = []
    seen = set()
    labels = {'frozen_v4_paired', 'assertion_contract_v1_paired'}
    for row in raw['records']:
        key = (row['instance_id'], row['policy'], row['check_step'])
        if key not in expected or key in seen:
            raise ValueError('Unexpected or duplicate replay invocation')
        seen.add(key)
        source = expected[key]
        for field in ['witness_sha256', 'trace_sha256', 'snapshot_sha256']:
            if row[field] != source[field]:
                raise ValueError('Replay invocation identity changed: ' + field)
        if set(row['outcomes']) != labels:
            raise ValueError('Missing or extra comparator')
        exported = {field: row[field] for field in
                    ['instance_id', 'policy', 'check_step', 'witness_sha256',
                     'trace_sha256', 'snapshot_sha256']}
        exported['outcomes'] = {}
        for label in sorted(labels):
            value = row['outcomes'][label]
            fields = {'status': value['status'],
                      'current_child_status': value['current']['status'],
                      'starting_child_status': value['baseline']['status'],
                      'measured_seconds': value['measured_seconds']}
            if label == 'assertion_contract_v1_paired':
                contract = value['assertion_contract']
                fields.update(supported_shape=contract['supported_shape'],
                              unsupported_shapes=contract['unsupported_shapes'],
                              observed_result_link=contract['nonliteral_source_result_link_observed'],
                              mechanical_certificate=value['mechanical_certificate'])
            exported['outcomes'][label] = fields
        records.append(exported)
    if seen != set(expected):
        raise ValueError('Not all registered invocations are present')
    summary = real_check_summary(records)
    if summary['comparators'] != raw['summary']:
        raise ValueError('Recomputed comparator aggregates differ from original replay')
    return {'schema': 'bear-check/real-replay-summary/v1',
            'plan_sha256': digest(plan_path), 'result_sha256': digest(raw_path),
            'environment_sha256': raw['environment_sha256'],
            'helper_sha256': raw['helper_sha256'], 'records': records,
            'summary': summary,
            'scope': 'Derived observations from all ten exposed development-check invocations. '
                     'No check code, edits, problem statements, tests or reference patches. '
                     'Arithmetic reproduction does not rerun the private replay, establish '
                     'semantic accuracy or change the original model repair outcomes.'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--raw', type=Path, required=True)
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--verification', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError('Use a new summary version')
    value = export(args.raw, args.plan, args.verification)
    args.output.write_text(json.dumps(value, indent=2) + '\n')
    print(json.dumps(value['summary'], indent=2))


if __name__ == '__main__':
    main()
