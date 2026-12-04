"""Real-source witness replay in the qualified offline dependency environment.

Zero model calls. CPU timings do not measure GPU-agent throughput, and agent
patch replay is not a new independent repair result.
"""
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tarfile
import traceback

ROOT = Path('/kaggle/working')
PROJECT = ROOT / 'bear_project'
sys.path.insert(0, str(PROJECT / 'scripts'))
from sandbox_checks import environment_identity

spec = importlib.util.spec_from_file_location('witness', PROJECT / 'architecture/witness_ledger_v3.py')
ledger = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ledger)
configuration = json.loads((PROJECT / 'fixture_configuration.json').read_text())
record = {'created_utc': datetime.now(timezone.utc).isoformat(), 'model_calls': 0,
          'scope': 'Deterministic CPU integration fixture, not new repair-rate evidence.',
          'configuration': configuration, 'helper_sha256': hashlib.sha256(Path(ledger.__file__).read_bytes()).hexdigest(),
          'cases': {}}
record['environment_sha256'], _ = environment_identity(ROOT / 'runtime_compatibility.json')


def snapshot(name, expected):
    choices = list(Path('/kaggle/input').rglob('snapshots/' + name + '.tgz'))
    if len(choices) != 1:
        raise ValueError('Expected one mounted repository snapshot: ' + name)
    path = choices[0]
    if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
        raise ValueError('Snapshot differs from the frozen model input: ' + name)
    return path


try:
    if record['environment_sha256'] != configuration['environment_sha256']:
        raise ValueError('Dependency environment differs from qualified runs')
    requests_snapshot = snapshot('requests_7315', configuration['requests_snapshot_sha256'])
    directory = Path('/tmp/requests-witness-fixture')
    process = subprocess.run([sys.executable, str(PROJECT / 'scripts/replay_witness_fixture.py'),
        '--snapshot', str(requests_snapshot), '--agent-result', str(PROJECT / 'requests_agent_result.json'),
        '--directory', str(directory), '--helper', str(Path(ledger.__file__))],
        text=True, capture_output=True, timeout=180)
    record['cases']['requests'] = {'exit_code': process.returncode,
        'stdout_tail': process.stdout[-1500:], 'stderr_tail': process.stderr[-1500:]}
    result_path = directory / 'fixture_result.json'
    if result_path.is_file():
        record['cases']['requests']['result'] = json.loads(result_path.read_text())
    if process.returncode:
        # Preserve failure but still run the other registered repository case.
        record['cases']['requests']['matches_expected'] = False
    else:
        record['cases']['requests']['matches_expected'] = True
    repo = Path('/tmp/fastapi-witness-fixture')
    repo.mkdir()
    fastapi_snapshot = snapshot('fastapi_14479', configuration['fastapi_snapshot_sha256'])
    with tarfile.open(fastapi_snapshot) as archive:
        archive.extractall(repo, filter='data')
    subprocess.run(['git', '-C', str(repo), 'add', '-A'], check=True, capture_output=True)
    subprocess.run(['git', '-C', str(repo), '-c', 'user.name=Witness fixture',
        '-c', 'user.email=fixture@localhost', 'commit', '--allow-empty', '-qm', 'fixture baseline'],
        check=True, capture_output=True)
    witness = PROJECT / 'fastapi_query_check.py'
    state = Path('/tmp/fastapi-witness-state')
    records = {'original': ledger.evaluate(repo, state, witness)}
    subprocess.run(['git', '-C', str(repo), 'apply', '--include=fastapi/dependencies/utils.py',
        str(PROJECT / 'fastapi_observed_agent.patch')], check=True, capture_output=True)
    records['after_observed_agent_patch'] = ledger.evaluate(repo, state, witness)
    statuses = {k: v['status'] for k, v in records.items()}
    record['cases']['fastapi'] = {'statuses': statuses, 'records': records,
        'matches_expected': statuses == {'original': 'behavior_still_fails',
            'after_observed_agent_patch': 'sensitive_transition'},
        'original_external_agent_outcome': False,
        'limitation': 'This witness transition coexists with the already recorded strict external rejection; sensitivity is not a correctness guarantee.'}
except Exception as exc:
    record['execution_error'] = {'type': type(exc).__name__, 'traceback': traceback.format_exc()[-5000:]}
finally:
    record['all_expected_diagnostics_reproduced'] = (len(record['cases']) == 2 and
        not record.get('execution_error') and all(c['matches_expected'] for c in record['cases'].values()))
    record['finished_utc'] = datetime.now(timezone.utc).isoformat()
    (ROOT / 'witness_fixture_results.json').write_text(json.dumps(record, indent=2) + '\n')
    print(json.dumps({k: v for k, v in record.items() if k != 'cases'}, indent=2), flush=True)
if not record['all_expected_diagnostics_reproduced']:
    raise RuntimeError('Qualified witness replay failed; complete diagnostics retained')
