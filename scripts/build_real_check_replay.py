#!/usr/bin/env python3
"""Stage a private CPU replay using the frozen, qualified preflight environment."""
import ast
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    destination = ROOT / 'kaggle/real_check_replay_v1'
    if destination.exists():
        raise FileExistsError('Preserve replay stages')
    source_stage = ROOT / 'kaggle/assertion_contract_preflight_v1'
    original = ast.parse((source_stage / 'experiment.py').read_text())
    child = ast.literal_eval(original.body[0].value)
    old_runner = (ROOT / 'kaggle/run_architecture_preflight.py').read_text()
    assert child.endswith(old_runner)
    prefix = child[:-len(old_runner)]
    plan_path = ROOT / 'configs/real_check_replay_v1.json'
    capsule_path = ROOT / 'data/real_check_replay_v1/private_capsule.json'
    plan, capsule = json.loads(plan_path.read_text()), json.loads(capsule_path.read_text())
    assert hashlib.sha256(capsule_path.read_bytes()).hexdigest() == plan['private_capsule_sha256']
    digest = hashlib.sha256(plan_path.read_bytes()).hexdigest()
    child = prefix + '\nREPLAY_PLAN = ' + repr(plan) + '\nREPLAY_CAPSULE = ' + repr(capsule)
    child += '\nREPLAY_PLAN_SHA256 = ' + repr(digest) + '\n'
    child += (ROOT / 'kaggle/run_real_check_replay.py').read_text()
    source = 'CHILD_SOURCE = ' + repr(child) + '\n' + (ROOT / 'kaggle/bootstrap_runtime.py').read_text()
    compile(child, 'replay_child.py', 'exec')
    compile(source, 'experiment.py', 'exec')
    assert len(source.encode()) < 1_000_000
    metadata = json.loads((source_stage / 'kernel-metadata.json').read_text())
    metadata.update(id='colinwangasia/bear-real-check-replay-20261112',
                    title='BEAR Real Check Replay 20261112', code_file='experiment.py')
    assert metadata['is_private'] and not metadata['enable_gpu']
    destination.mkdir(parents=True)
    (destination / 'experiment.py').write_text(source)
    (destination / 'kernel-metadata.json').write_text(json.dumps(metadata, indent=2) + '\n')
    record = {'source_stage_sha256': hashlib.sha256((source_stage / 'experiment.py').read_bytes()).hexdigest(),
        'plan_sha256': digest, 'script_sha256': hashlib.sha256(source.encode()).hexdigest(),
        'case_count': len(capsule['cases']), 'model_calls': 0, 'private': True, 'gpu': False}
    (destination / 'asset_hashes.json').write_text(json.dumps(record, indent=2) + '\n')
    print(json.dumps(record, indent=2))


if __name__ == '__main__':
    main()
