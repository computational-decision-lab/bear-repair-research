#!/usr/bin/env python3
"""Recover one zero-inference infrastructure trial; retain the primary analysis."""
import argparse
import hashlib
import json
from pathlib import Path

from analyze_pilot import analyze


def recover(original, retry_rows, retry_manifest, plan, qualification):
    parent = retry_manifest['infrastructure_retry']
    key = parent['instance_id'], parent['policy']
    if key != ('requests_7433', 'fixed') or len(retry_rows) != 1:
        raise ValueError('Recovery is limited to the single recorded zero-inference trial')
    replaced = [r for r in original if (r['instance_id'], r['policy']) == key]
    if len(replaced) != 1:
        raise ValueError('Original missing trial is absent or duplicated')
    old = replaced[0]
    if old['status'] != 'infrastructure_error' or old['total_llm_calls'] != 0 or old['tool_calls'] != 0:
        raise ValueError('Never replace an observed repair outcome')
    new = retry_rows[0]
    if (new['instance_id'], new['policy']) != key or not new.get('manual_review_complete'):
        raise ValueError('Recovery requires a reviewed result for the planned trial')
    if new['environment_sha256'] != old['environment_sha256']:
        raise ValueError('Recovery environment differs from the original')
    if new['status'] not in {'accepted', 'rejected', 'agent_no_patch'}:
        raise ValueError('Recovery trial still has an unresolved infrastructure/verification fault')
    rows = [r for r in original if (r['instance_id'], r['policy']) != key] + [new]
    result = analyze(rows, plan, qualification)
    return rows, result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('retry_directory', type=Path)
    parser.add_argument('--retry-runs', type=Path, required=True)
    parser.add_argument('--original-runs', type=Path, default=Path('results/pilot/paired_v8.json'))
    parser.add_argument('--plan', type=Path, default=Path('configs/analysis_plan.json'))
    parser.add_argument('--qualification', type=Path, default=Path('results/pilot/test_qualification.json'))
    parser.add_argument('--output-prefix', type=Path, default=Path('results/pilot/recovered_v8'))
    args = parser.parse_args()
    manifest_path = args.retry_directory/'run_manifest.json'
    manifest = json.loads(manifest_path.read_text())
    original_review = json.loads(Path('results/pilot/manual_review_v8.json').read_text())
    planned_parent = next(r for r in original_review['records']
                          if (r['instance_id'], r['policy']) == ('requests_7433', 'fixed'))
    if manifest['infrastructure_retry']['raw_result_sha256'] != planned_parent['raw_result_sha256']:
        raise ValueError('Recovery parent does not match the reviewed zero-inference failure')
    parent_manifest = json.loads(Path('results/pilot/startup_v8.json').read_text())
    for field in ['source_hashes', 'tasks_sha256', 'task_input_hashes', 'model_config_sha256', 'environment_sha256']:
        if manifest[field] != parent_manifest[field]:
            raise ValueError(f'Recovery changed frozen provenance: {field}')
    original = json.loads(args.original_runs.read_text())
    retried = json.loads(args.retry_runs.read_text())
    rows, report = recover(original, retried, manifest, json.loads(args.plan.read_text()),
                           json.loads(args.qualification.read_text()))
    prefix = args.output_prefix
    prefix.parent.mkdir(parents=True, exist_ok=True)
    runs_path = prefix.with_name(prefix.name+'_runs.json')
    analysis_path = prefix.with_name(prefix.name+'_analysis.json')
    runs_path.write_text(json.dumps(rows, indent=2)+'\n')
    analysis_path.write_text(json.dumps(report, indent=2)+'\n')
    record = {
        'scope': 'Sensitivity analysis after one zero-model-call infrastructure recovery; original v8 analysis remains primary.',
        'parent': manifest['infrastructure_retry'],
        'retry_kernel': 'colinwangasia/gemma-bear-missing-trial-retry-20261112', 'retry_version': 1,
        'manifest_sha256': hashlib.sha256(manifest_path.read_bytes()).hexdigest(),
        'frozen_provenance_matches_original': True,
        'original_primary_analysis': 'results/pilot/paired_analysis_v8.json',
        'recovered_runs': str(runs_path), 'recovered_analysis': str(analysis_path),
    }
    prefix.with_name(prefix.name+'_provenance.json').write_text(json.dumps(record, indent=2)+'\n')
    print(json.dumps(report['repair_comparison'], indent=2))
