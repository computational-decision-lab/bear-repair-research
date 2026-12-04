#!/usr/bin/env python3
"""Check downloaded execution assets against a pre-inference frozen experiment.

This establishes artifact identity and completeness, never repair correctness.
The actual request schemas, patches and behavioral results require other audits.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def checked_path(root, name):
    path = (root / name).resolve()
    if not path.is_relative_to(root.resolve()):
        raise ValueError('Artifact path escapes its declared root')
    return path


def inspect(directory, staged, qualification):
    manifest_path = directory / 'run_manifest.json'
    frozen_path = staged / 'asset_hashes.json'
    manifest = json.loads(manifest_path.read_text())
    frozen = json.loads(frozen_path.read_text())
    qualified = json.loads(qualification.read_text())
    if not manifest.get('finished_utc'):
        raise ValueError('The execution manifest is incomplete')
    if manifest['plan'] != frozen['plan']:
        raise ValueError('Executed plan differs from frozen plan')
    if sha(staged / 'experiment.py') != frozen['script_sha256']:
        raise ValueError('Staged kernel source changed after freezing')
    if manifest['runner_sha256'] != frozen['runner_sha256']:
        raise ValueError('Actual runner differs from frozen runner')
    if manifest['source_hashes'] != frozen['assets']:
        raise ValueError('Declared source set or hashes differ from frozen assets')
    if manifest['environment_sha256'] != qualified['environment_sha256']:
        raise ValueError('Actual environment differs from qualification')
    for name, expected in frozen['assets'].items():
        path = checked_path(directory / 'bear_project', name)
        if not path.is_file() or sha(path) != expected:
            raise ValueError('Downloaded source missing or changed: ' + name)
    built_count = 0
    for policy, assets in manifest['built_agent_hashes'].items():
        for name, expected in assets.items():
            path = checked_path(directory / 'agents' / policy, name)
            if not path.is_file() or sha(path) != expected:
                raise ValueError('Built agent missing or changed: ' + policy + '/' + name)
            built_count += 1
    if set(manifest['built_agent_hashes']) != set(manifest['plan']['policies']):
        raise ValueError('Built agent policy set differs from plan')
    missing = []
    for policy in manifest['plan']['policies']:
        for task in manifest['plan']['tasks']:
            instance = task['instance_id']
            for path in [directory / 'per_run' / policy / (instance + '.json'),
                         directory / 'results' / policy / 'traces' / ('trace_' + instance + '.json')]:
                if not path.is_file():
                    missing.append(str(path))
    if missing:
        raise ValueError('Assigned raw results/traces missing: ' + ', '.join(missing))
    return {
        'checked_utc': datetime.now(timezone.utc).isoformat(),
        'manifest_sha256': sha(manifest_path),
        'frozen_record_sha256': sha(frozen_path),
        'qualification_sha256': sha(qualification),
        'environment_sha256': manifest['environment_sha256'],
        'environment_matches_qualification': True,
        'source_asset_count': len(frozen['assets']),
        'built_agent_asset_count': built_count,
        'all_frozen_assets_match': True,
        'all_assigned_raw_and_trace_files_present': True,
        'model': manifest['plan']['model'],
        'started_utc': manifest['started_utc'],
        'finished_utc': manifest['finished_utc'],
        'limitation': 'Artifact identity only. Does not establish model comprehension, valid verification or repair advantage.'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    parser.add_argument('--staged', type=Path, required=True)
    parser.add_argument('--qualification', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError('Preserve the earlier identity record')
    result = inspect(args.directory, args.staged, args.qualification)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
