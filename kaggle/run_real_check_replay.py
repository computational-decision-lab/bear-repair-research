"""Replay every original check from source bytes, without replaying shell commands."""
from collections import Counter
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
import time

ROOT = Path('/kaggle/working')
PROJECT = ROOT / 'bear_project'
DATA = Path('/kaggle/input/competitions/gemma-4-developer-agent')
sys.path.insert(0, str(PROJECT / 'scripts'))
from sandbox_checks import environment_identity


def module(name):
    path = PROJECT / 'architecture' / name
    spec = importlib.util.spec_from_file_location(name.replace('.', '_'), path)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value


def git(repo, *args):
    return subprocess.run(['git', '-C', str(repo), '-c', 'core.hooksPath=/dev/null', *args],
                          capture_output=True, text=True, check=True)


def apply_observed_edits(repo, baseline_files, edits):
    for name, raw in baseline_files.items():
        (repo / name).write_bytes(raw)
    for change in edits:
        path = (repo / change['filepath']).resolve()
        if not path.is_relative_to(repo.resolve()) or path.suffix != '.py':
            raise ValueError('Unexpected observed source-edit target')
        text = path.read_text()
        count = text.count(change['old_string'])
        if not count or (count > 1 and not change['allow_multiple']):
            raise ValueError('Observed successful edit does not reconstruct exactly')
        path.write_text(text.replace(change['old_string'], change['new_string']))


def main():
    environment, _ = environment_identity(ROOT / 'runtime_compatibility.json')
    if environment != REPLAY_PLAN['environment_sha256']:
        raise ValueError('Replay environment differs from frozen source-run qualification')
    legacy, contract = module('witness_ledger_v4.py'), module('witness_contract_v1.py')
    records = []
    start = time.monotonic()
    with tempfile.TemporaryDirectory(prefix='bear_real_check_') as temporary:
        top = Path(temporary)
        for instance in sorted({r['instance_id'] for r in REPLAY_CAPSULE['cases']}):
            cases = [r for r in REPLAY_CAPSULE['cases'] if r['instance_id'] == instance]
            snapshot = DATA / cases[0]['snapshot']
            if hashlib.sha256(snapshot.read_bytes()).hexdigest() != cases[0]['snapshot_sha256']:
                raise ValueError('Original snapshot hash differs')
            repo = top / instance / 'repo'
            repo.mkdir(parents=True)
            with tarfile.open(snapshot) as archive:
                archive.extractall(repo, filter='data')
            git(repo, 'add', '-A')
            git(repo, '-c', 'user.name=Retrospective replay', '-c', 'user.email=replay@localhost',
                'commit', '--allow-empty', '-qm', 'Mirror frozen harness starting-source baseline')
            names = {e['filepath'] for case in cases for e in case['successful_native_edits_before_check']}
            baselines = {name: (repo / name).read_bytes() for name in names}
            for index, case in enumerate(cases):
                check = top / instance / ('check_' + str(index) + '.py')
                check.write_text(case['witness'])
                assert hashlib.sha256(check.read_bytes()).hexdigest() == case['witness_sha256']
                outcomes = {}
                for label, helper in [('frozen_v4_paired', legacy), ('assertion_contract_v1_paired', contract)]:
                    apply_observed_edits(repo, baselines, case['successful_native_edits_before_check'])
                    state = top / instance / ('state_' + str(index) + '_' + label)
                    before = time.monotonic()
                    outcome = helper.evaluate(repo, state, check, compare_baseline=True)
                    outcomes[label] = {**outcome, 'measured_seconds': time.monotonic() - before}
                records.append({key: case[key] for key in ['instance_id', 'policy', 'check_step',
                    'witness_sha256', 'trace_sha256', 'snapshot_sha256']} | {'outcomes': outcomes})
                print(json.dumps({'case_complete': len(records), 'instance_id': instance,
                    'policy': case['policy'], 'check_step': case['check_step']}), flush=True)
    if len(records) != REPLAY_PLAN['case_count']:
        raise ValueError('Incomplete registered retrospective replay')
    summary = {}
    for label in REPLAY_PLAN['comparators']:
        values = [row['outcomes'][label] for row in records]
        summary[label] = {'cases': len(values), 'outer_statuses': dict(Counter(v['status'] for v in values)),
            'current_child_statuses': dict(Counter((v.get('current') or {}).get('status', 'not_run') for v in values)),
            'starting_child_statuses': dict(Counter((v.get('baseline') or {}).get('status', 'not_run') for v in values)),
            'total_seconds': sum(v['measured_seconds'] for v in values)}
        if label.startswith('assertion_'):
            summary[label].update(supported_shape=sum(v['assertion_contract']['supported_shape'] for v in values),
                observed_result_link=sum(v['assertion_contract']['nonliteral_source_result_link_observed'] for v in values),
                mechanical_certificates=sum(v['mechanical_certificate'] for v in values))
    result = {'completed_utc': datetime.now(timezone.utc).isoformat(), 'environment_sha256': environment,
        'source_environment_matches': True, 'plan_sha256': REPLAY_PLAN_SHA256,
        'case_count': len(records), 'issue_count': len({r['instance_id'] for r in records}),
        'unique_witnesses': len({r['witness_sha256'] for r in records}),
        'summary': summary, 'records': records, 'model_calls': 0,
        'wall_seconds': time.monotonic() - start,
        'helper_sha256': {name: hashlib.sha256((PROJECT / 'architecture' / name).read_bytes()).hexdigest()
                          for name in ['witness_ledger_v4.py', 'witness_contract_v1.py', 'assertion_contract.py']},
        'scope': 'Retrospective replay of already inspected generated checks on reconstructed source points. All ten calls retained, four reused issues/eight scripts. No recorded shell commands, reference fixes, independent repair tests or model calls are executed; this does not change original run outcomes or establish repair gain, semantic diagnostic accuracy, or held-out generalization.'}
    (ROOT / 'real_check_replay.json').write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps({'summary': summary, 'case_count': len(records), 'wall_seconds': result['wall_seconds']}, indent=2), flush=True)


main()
