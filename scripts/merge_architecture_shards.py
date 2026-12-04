#!/usr/bin/env python3
"""Collect frozen cohort shards without selecting tasks, policies or outcomes."""
import argparse
import ast
import hashlib
import json
from pathlib import Path
import shutil


def execution_identity(directory, manifest):
    """The executed file embeds a different plan in each shard; compare the rest."""
    path = directory/'run_pilot.py'
    source = path.read_text()
    tree = ast.parse(source)
    nodes = [n for n in tree.body if isinstance(n, ast.Assign)
             and any(isinstance(t, ast.Name) and t.id == 'ASSETS' for t in n.targets)]
    if len(nodes) != 1:
        raise ValueError('Expected one literal frozen ASSETS mapping in the executed source')
    node = nodes[0]
    assets = ast.literal_eval(node.value)
    if json.loads(assets['configs/pilot.json']) != manifest['plan']:
        raise ValueError('Executed embedded plan differs from manifest')
    assets.pop('configs/pilot.json')
    lines = source.splitlines(keepends=True)
    common_code = ''.join(lines[:node.lineno-1] + lines[node.end_lineno:])
    sha = lambda value: hashlib.sha256(value.encode()).hexdigest()
    return {'nonplan_code_sha256': sha(common_code),
            'nonplan_embedded_assets': {k: sha(v) for k, v in assets.items()}}


def checked_manifests(directories):
    entries = []
    for directory in directories:
        path = directory / 'run_manifest.json'
        manifest = json.loads(path.read_text())
        shard = manifest['plan']['cohort_shard']
        entries.append((directory, manifest, shard))
    first = entries[0][2]
    if len(entries) != first['count'] or {e[2]['index'] for e in entries} != set(range(first['count'])):
        raise ValueError('Require every shard, each exactly once')
    full = first['full_plan']
    all_ids = [t['instance_id'] for t in full['tasks']]
    seen = []
    for directory, manifest, shard in entries:
        if shard['full_plan'] != full or shard['full_plan_sha256'] != first['full_plan_sha256'] or shard['count'] != first['count']:
            raise ValueError('Shards come from different frozen cohorts')
        expected_tasks = full['tasks'][shard['index']::shard['count']]
        if manifest['plan']['tasks'] != expected_tasks:
            raise ValueError('Task allocation differs from the frozen modulo rule')
        for key in full:
            if key != 'tasks' and manifest['plan'].get(key) != full[key]:
                raise ValueError('Model, budget, selection or policies differ from the cohort')
        if manifest['environment_sha256'] != full['frozen_selection']['environment_sha256']:
            raise ValueError('Shard environment differs from qualification')
        if manifest['built_agent_hashes'] != full['frozen_selection']['expected_built_agent_hashes']:
            raise ValueError('Frozen agents changed')
        if manifest['compilation'] != entries[0][1]['compilation']:
            raise ValueError('Actual compiled declarations differ between shards')
        hashes = {k: v for k, v in manifest['source_hashes'].items() if k != 'configs/pilot.json'}
        baseline = {k: v for k, v in entries[0][1]['source_hashes'].items() if k != 'configs/pilot.json'}
        if hashes != baseline or execution_identity(directory, manifest) != execution_identity(entries[0][0], entries[0][1]):
            raise ValueError('Non-plan execution assets differ between shards')
        for task in expected_tasks:
            instance = task['instance_id']
            seen.append(instance)
            for policy in full['policies']:
                for path in [directory/'per_run'/policy/(instance+'.json'),
                             directory/'results'/policy/'traces'/('trace_'+instance+'.json')]:
                    if not path.is_file():
                        raise ValueError(f'Missing assigned trial artifact: {path}')
    if sorted(seen) != sorted(all_ids) or len(set(seen)) != len(all_ids):
        raise ValueError('Missing, overlapping or additional cohort tasks')
    return sorted(entries, key=lambda e: e[2]['index']), full


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directories', nargs='+', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError('Collect into a new versioned directory')
    entries, full = checked_manifests(args.directories)
    args.output.mkdir(parents=True)
    merged = dict(entries[0][1])
    merged['plan'] = full
    merged['task_input_hashes'] = {}
    merged['cohort_collection'] = {'full_plan_sha256': entries[0][2]['full_plan_sha256'],
                                   'shard_manifests': [],
                                   'interpretation': 'Deterministic artifact collection only. Original per-run/trace bytes preserved; all shards form one frozen cohort. No outcomes used for allocation or filtering.'}
    audit = []
    metrics = []
    summaries = []
    for directory, manifest, shard in entries:
        index = shard['index']
        originals = args.output/'shard_sources'/str(index)
        originals.mkdir(parents=True)
        sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
        source_record = {'shard_index': index, 'directory': str(directory),
                         'manifest_sha256': sha(directory/'run_manifest.json'), 'trial_hashes': {}}
        for name in ['run_manifest.json', 'run_pilot.py', 'model_request_audit.jsonl', 'agent_phase_metrics.jsonl', 'architecture_runs.json']:
            source = directory/name
            if source.is_file():
                shutil.copy2(source, originals/name)
        merged['task_input_hashes'].update(manifest['task_input_hashes'])
        summaries.extend(json.loads((directory/'architecture_runs.json').read_text()))
        for task in manifest['plan']['tasks']:
            for policy in full['policies']:
                for relative in [Path('per_run')/policy/(task['instance_id']+'.json'),
                                 Path('results')/policy/'traces'/('trace_'+task['instance_id']+'.json')]:
                    source, target = directory/relative, args.output/relative
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(source, target)
                    source_record['trial_hashes'][str(relative)] = sha(source)
        for source in (directory/'model_request_schemas').glob('*.json'):
            target = args.output/'model_request_schemas'/source.name
            target.parent.mkdir(exist_ok=True)
            if target.exists() and target.read_bytes() != source.read_bytes():
                raise ValueError('Conflicting request schema bytes')
            shutil.copy2(source, target)
        for line in (directory/'model_request_audit.jsonl').read_text().splitlines():
            if line.strip():
                row = json.loads(line)
                audit.append({**row, 'source_request_index': row['index'],
                              'source_shard_index': index, 'index': len(audit)+1})
        metrics.extend((directory/'agent_phase_metrics.jsonl').read_text().splitlines())
        merged['cohort_collection']['shard_manifests'].append(source_record)
    (args.output/'run_manifest.json').write_text(json.dumps(merged, indent=2)+'\n')
    (args.output/'architecture_runs.json').write_text(json.dumps(summaries, indent=2)+'\n')
    (args.output/'model_request_audit.jsonl').write_text(''.join(json.dumps(r)+'\n' for r in audit))
    (args.output/'agent_phase_metrics.jsonl').write_text('\n'.join(metrics)+'\n')
    print(json.dumps({'tasks': len(full['tasks']), 'assigned_trials': len(full['tasks'])*len(full['policies']),
                      'shards': len(entries), 'output': str(args.output)}))


if __name__ == '__main__':
    main()
