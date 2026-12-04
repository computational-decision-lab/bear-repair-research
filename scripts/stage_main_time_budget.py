#!/usr/bin/env python3
"""Freeze ZIP-derived agents for the paired 31B time budget study."""
import argparse
from base64 import b64encode
from hashlib import sha256
import io
import json
from pathlib import Path, PurePosixPath
import random
import stat
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

import yaml


ROOT = Path(__file__).resolve().parents[1]
BASELINE = ROOT / 'artifacts/main_31b_fixed_20261114/agent.zip'
EIGHT = ROOT / 'artifacts/main_31b_fixed_timeout8_20261130/submission.zip'
QUALIFICATION = ROOT / 'results/architecture_v1/expanded_qualifications_v1.json'
MODEL = 'gemma-4-31b-it-qat-w4a16-ct'
BASELINE_SHA = 'cabaab23c85ff833e4871d9680b169a4c66b17b4ac546bd4bad3a0b579e35675'
EIGHT_SHA = 'd5b8187978f72a373185ca9b41014630b210c3e7aaf33620490acc0a67afdd93'


def digest(data):
    return sha256(data).hexdigest()


def bundle_files(data):
    files = {}
    seen = set()
    with ZipFile(io.BytesIO(data)) as archive:
        for entry in archive.infolist():
            name = entry.filename.removesuffix('/')
            path = PurePosixPath(name)
            mode = entry.external_attr >> 16
            if (not path.parts or path.is_absolute() or '..' in path.parts
                    or '\\' in name or name != path.as_posix() or name in seen
                    or stat.S_ISLNK(mode)):
                raise ValueError(f'Unexpected ZIP member: {entry.filename}')
            seen.add(name)
            if not entry.is_dir():
                files[name] = archive.read(entry)
    if 'agent.yaml' not in files or 'eval_config.yaml' not in files:
        raise ValueError('ZIP must contain root agent.yaml and eval_config.yaml')
    return files


def evaluation(data, minutes):
    expected = {'timeout_seconds': 60, 'max_tool_calls': 40,
                'max_time_minutes': minutes, 'max_turns': 60}
    if yaml.safe_load(data) != {'evaluation': expected}:
        raise ValueError(f'ZIP evaluation settings do not match the {minutes}m arm')
    return expected


def make_five_minutes(baseline):
    files = bundle_files(baseline)
    config = files['eval_config.yaml']
    evaluation(config, 4)
    files['eval_config.yaml'] = config.replace(b'  max_time_minutes: 4\n', b'  max_time_minutes: 5\n')
    evaluation(files['eval_config.yaml'], 5)
    output = io.BytesIO()
    with ZipFile(output, 'w', ZIP_DEFLATED) as archive:
        for name, data in sorted(files.items()):
            archive.writestr(ZipInfo(name), data, compress_type=ZIP_DEFLATED)
    return output.getvalue()


def policy_orders(tasks, policies):
    orders = {}
    for index, repo in enumerate(sorted({task['repo'] for task in tasks})):
        ids = sorted(task['instance_id'] for task in tasks if task['repo'] == repo)
        rng = random.Random(20261130 + index)
        rng.shuffle(ids)
        width = len(policies)
        for offset in range(0, len(ids), width):
            block = list(policies)
            rng.shuffle(block)
            for position, task_id in enumerate(ids[offset:offset + width]):
                orders[task_id] = block[position:] + block[:position]
    return orders


def stage(directory, slug, include_eight=True):
    archives = {'time_4m': BASELINE.read_bytes()}
    if digest(archives['time_4m']) != BASELINE_SHA:
        raise ValueError('The source ZIP differs from scored submission #58330973')
    archives['time_5m'] = make_five_minutes(archives['time_4m'])
    if include_eight:
        archives['time_8m'] = EIGHT.read_bytes()
        if digest(archives['time_8m']) != EIGHT_SHA:
            raise ValueError('The preflighted eight-minute ZIP changed')
    minutes = {policy: int(policy[5:-1]) for policy in archives}
    files = {policy: bundle_files(data) for policy, data in archives.items()}
    baseline_files = files['time_4m']
    for policy, entries in files.items():
        evaluation(entries['eval_config.yaml'], minutes[policy])
        if entries.keys() != baseline_files.keys() or any(
            data != baseline_files[name] for name, data in entries.items() if name != 'eval_config.yaml'
        ):
            raise ValueError(f'{policy} changes files beyond eval_config.yaml')

    qualification = QUALIFICATION.read_bytes()
    qualified = json.loads(qualification)
    tasks = json.loads((ROOT / 'configs/architecture_reserved23_v1.json').read_text())['tasks']
    if len({task['instance_id'] for task in tasks}) != len(tasks) or len(tasks) != 23:
        raise ValueError('Expected the 23 frozen development tasks')
    for task in tasks:
        result = qualified['tasks'][task['instance_id']]
        if not result['eligible'] or not result['negative_control_valid']:
            raise ValueError(f"Task lacks passing qualification controls: {task['instance_id']}")
    plan = {
        'model': MODEL, 'policies': list(archives), 'tasks': tasks,
        'per_policy_minutes': minutes,
        'policy_order_by_task': policy_orders(tasks, list(archives)),
        'environment_sha256': qualified['environment_sha256'],
        'qualification_sha256': digest(qualification),
        'archive_sha256': {policy: digest(data) for policy, data in archives.items()},
        'expected_built_agent_hashes': {
            policy: {name: digest(data) for name, data in entries.items()}
            for policy, entries in files.items()
        },
    }
    names = ['scripts/stage_main_time_budget.py', 'scripts/build_architecture.py',
             'scripts/build_submission.py', 'scripts/pilot_results.py',
             'scripts/sandbox_checks.py', 'scripts/preflight_submission.py']
    assets = {name: (ROOT / name).read_bytes() for name in names}
    assets['configs/pilot.json'] = json.dumps(plan, indent=2).encode()
    assets.update({f'frozen_bundles/{policy}.zip': data for policy, data in archives.items()})
    encoded = {name: b64encode(data).decode() for name, data in assets.items()}
    child = f"""from base64 import b64decode
from pathlib import Path

for name, data in {encoded!r}.items():
    path = Path('/kaggle/working/bear_project') / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b64decode(data))
"""
    child += '\n' + (ROOT / 'kaggle/configure_offline.py').read_text()
    child += '\n' + (ROOT / 'kaggle/run_architecture.py').read_text()
    source = 'CHILD_SOURCE = ' + repr(child) + '\n' + (ROOT / 'kaggle/bootstrap_runtime.py').read_text()
    compile(child, 'budget_child.py', 'exec')
    compile(source, 'experiment.py', 'exec')
    metadata = json.loads((ROOT / 'kaggle/pilot/kernel-metadata.json').read_text())
    metadata.update(id=f'colinwangasia/{slug}', title='Gemma BEAR 31B Paired Time Budgets',
                    code_file='experiment.py', model_sources=[f'google/gemma-4/Other/{MODEL}/2'])
    frozen = {'plan': plan, 'assets': {name: digest(data) for name, data in assets.items()},
              'script_sha256': digest(source.encode()), 'runner_sha256': digest(child.encode()),
              'kernel': metadata['id'], 'private': True}
    directory.mkdir(parents=True)
    (directory / 'experiment.py').write_text(source)
    (directory / 'kernel-metadata.json').write_text(json.dumps(metadata, indent=2) + '\n')
    (directory / 'asset_hashes.json').write_text(json.dumps(frozen, indent=2) + '\n')
    return archives['time_5m'], frozen


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    parser.add_argument('--slug', required=True)
    parser.add_argument('--two-arms', action='store_true')
    parser.add_argument('--five-minute-archive', required=True, type=Path)
    args = parser.parse_args()
    five, frozen = stage(args.directory, args.slug, include_eight=not args.two_arms)
    archive = args.five_minute_archive
    archive.parent.mkdir(parents=True, exist_ok=True)
    try:
        with archive.open('xb') as stream:
            stream.write(five)
    except FileExistsError:
        if archive.read_bytes() != five:
            raise
    print(json.dumps({'kernel': frozen['kernel'], 'archives': frozen['plan']['archive_sha256']}))


if __name__ == '__main__':
    main()
