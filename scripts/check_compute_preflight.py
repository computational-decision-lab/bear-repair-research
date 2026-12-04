#!/usr/bin/env python3
"""Verify all compute arms against actual Kaggle CPU compilation output."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import tempfile

import yaml

from build_architecture import build


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check(directory, staged, qualification):
    path = directory / 'architecture_preflight.json'
    preflight = json.loads(path.read_text())
    frozen = json.loads((staged / 'asset_hashes.json').read_text())
    qualified = json.loads(qualification.read_text())
    if preflight['model_calls'] != 0 or preflight['environment_sha256'] != qualified['environment_sha256']:
        raise ValueError('CPU compilation environment differs from qualification')
    if digest(staged / 'experiment.py') != frozen['script_sha256']:
        raise ValueError('Frozen GPU source changed')
    checks = {}
    with tempfile.TemporaryDirectory(prefix='bear_compute_preflight_check_') as temporary:
        top = Path(temporary)
        for policy in frozen['plan']['policies']:
            output = top / policy
            build(policy, output, model=frozen['plan']['model'])
            hashes = {str(p.relative_to(output)): digest(p) for p in output.rglob('*') if p.is_file()}
            if hashes != preflight[policy]['files_sha256'] or not preflight[policy]['compiled']:
                raise ValueError('Actual CPU-built files do not match GPU builder: ' + policy)
            sampling = yaml.safe_load((output / 'configs/sampling.yaml').read_text())
            if sampling['thinking_config'] != frozen['plan']['interventions'][policy]:
                raise ValueError('Sampling differs from registered intervention: ' + policy)
            checks[policy] = {'built_files_match': True, 'compiled': True,
                              'sampling': sampling, 'tool_names': preflight[policy]['tool_names']}
    sets = [row['tool_names'] for row in checks.values()]
    if not sets or any(names != sets[0] for names in sets):
        raise ValueError('Compiled tools differ between compute arms')
    return {'checked_utc': datetime.now(timezone.utc).isoformat(),
            'preflight_result_sha256': digest(path),
            'gpu_asset_record_sha256': digest(staged / 'asset_hashes.json'),
            'gpu_script_sha256': frozen['script_sha256'],
            'qualification_sha256': digest(qualification),
            'environment_matches_qualification': True,
            'all_built_policies_match_gpu_stage': True, 'policies': checks,
            'model_calls': 0,
            'limitation': 'Compilation/build identity only. GPU request audits must confirm delivered budgets and historical-thought removal; no repair efficacy is established.'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    parser.add_argument('--staged', type=Path, required=True)
    parser.add_argument('--qualification', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    record = check(args.directory, args.staged, args.qualification)
    with args.output.open('x') as handle:
        json.dump(record, handle, indent=2)
        handle.write('\n')
    print(json.dumps({'output': str(args.output), 'policies': list(record['policies']),
                      'all_built_policies_match_gpu_stage': True}))


if __name__ == '__main__':
    main()
