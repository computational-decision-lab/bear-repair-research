#!/usr/bin/env python3
"""Demonstrate source-bound checks, including a direct API exception."""
import importlib.util
import json
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    'witness', ROOT / 'architecture/witness_ledger_v4.py')
witness = importlib.util.module_from_spec(spec)
spec.loader.exec_module(witness)


def commit(repo, message):
    subprocess.run(['git', '-C', str(repo), 'add', '.'], check=True)
    subprocess.run(['git', '-C', str(repo), '-c', 'user.name=Local fixture',
        '-c', 'user.email=fixture@localhost', 'commit', '-qm', message], check=True)


def main():
    with tempfile.TemporaryDirectory(prefix='bear_witness_v2_') as temporary:
        top = Path(temporary)
        repo, state = top / 'repository', top / 'evidence'
        (repo / 'src/demo').mkdir(parents=True)
        (repo / 'src/demo/__init__.py').write_text('from .api import preserve\n')
        source = repo / 'src/demo/api.py'
        source.write_text('def preserve(path):\n    return "/" + path.lstrip("/")\n')
        subprocess.run(['git', 'init', '-q', str(repo)], check=True)
        commit(repo, 'starting source')
        checks = {
            'copied_logic': 'import demo\ndef copied(p):\n    return p\nassert copied("//key") == "//key"\n',
            'unaffected_behavior': 'from demo import preserve\nassert preserve("/key") == "/key"\n',
            'reported_defect': 'from demo import preserve\nassert preserve("//key") == "//key"\n',
        }
        records = {}
        for name, code in checks.items():
            path = top / (name + '.py')
            path.write_text(code)
            records[name] = witness.evaluate(repo, state, path)
        source.write_text('def preserve(path):\n    return path or "/"\n')
        records['same_check_after_edit'] = witness.evaluate(
            repo, state, top / 'reported_defect.py')

        source.write_text('def preserve(path):\n    raise ValueError("API defect")\n')
        commit(repo, 'API exception starting source')
        records['api_exception'] = witness.evaluate(repo, state, top / 'reported_defect.py')
        source.write_text('def preserve(path):\n    return path or "/"\n')
        records['same_check_after_exception_fix'] = witness.evaluate(
            repo, state, top / 'reported_defect.py')
        actual = {name: record['status'] for name, record in records.items()}
        expected = {
            'copied_logic': 'disconnected_check',
            'unaffected_behavior': 'not_demonstrated_sensitive',
            'reported_defect': 'behavior_still_fails',
            'same_check_after_edit': 'sensitive_transition',
            'api_exception': 'behavior_still_fails',
            'same_check_after_exception_fix': 'sensitive_transition',
        }
        if actual != expected:
            raise RuntimeError(json.dumps({'expected': expected, 'observed': actual}))
        assert records['api_exception']['baseline_failure_kind'] == 'repository_api_exception'
        assert records['same_check_after_exception_fix']['baseline_failure_kind'] == 'repository_api_exception'
        print(json.dumps({
            'helper_version': 4, 'observed': actual, 'all_expected': True,
            'limitation': 'Synthetic diagnostics only; not model repairs or semantic proof.'}, indent=2))


if __name__ == '__main__':
    main()
