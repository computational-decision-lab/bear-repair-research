#!/usr/bin/env python3
"""Build a private, model-free CPU reproduction from a curated review archive."""
import argparse
import base64
import hashlib
import json
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive', type=Path)
    parser.add_argument('directory', type=Path)
    parser.add_argument('--slug', required=True)
    parser.add_argument('--title', required=True)
    parser.add_argument('--contract-resource', action='store_true')
    args = parser.parse_args()
    if args.directory.exists():
        raise FileExistsError('Use a new staging version')
    data = args.archive.read_bytes()
    archive_sha = hashlib.sha256(data).hexdigest()
    source = '''import base64, hashlib, io, json, subprocess, sys, zipfile
from pathlib import Path
ROOT = Path('/kaggle/working')
'''
    source += 'ARCHIVE_B64 = ' + repr(base64.b64encode(data).decode()) + '\n'
    source += 'EXPECTED_SHA256 = ' + repr(archive_sha) + '\n'
    source += 'ARCHIVE_NAME = ' + repr(args.archive.name) + '\n'
    source += 'RUN_CONTRACT = ' + repr(args.contract_resource) + '\n'
    source += '''raw = base64.b64decode(ARCHIVE_B64)
assert hashlib.sha256(raw).hexdigest() == EXPECTED_SHA256
archive_path = ROOT / ARCHIVE_NAME
archive_path.write_bytes(raw)
bundle = ROOT / 'review'
bundle.mkdir()
with zipfile.ZipFile(io.BytesIO(raw)) as archive:
    assert all(not p.is_absolute() and '..' not in p.parts for p in map(Path, archive.namelist()))
    archive.extractall(bundle)
process = subprocess.run([sys.executable, str(bundle / 'reproduce.py'), '--output', str(ROOT / 'reproduced.json')],
                         cwd=bundle, capture_output=True, text=True, check=True)
print(process.stdout, flush=True)
reproduction = json.loads(process.stdout)
fixture = ROOT / 'witness'
fixture.mkdir()
with zipfile.ZipFile(bundle / 'witness_diagnostics_v2.zip') as archive:
    assert all(not p.is_absolute() and '..' not in p.parts for p in map(Path, archive.namelist()))
    archive.extractall(fixture)
demo = subprocess.run([sys.executable, str(fixture / 'examples/witness_demo_v2.py')],
                      cwd=fixture, capture_output=True, text=True, check=True)
tests = subprocess.run([sys.executable, '-m', 'unittest', 'discover', '-s', 'tests', '-p', 'test_witness_resource_v2.py', '-v'],
                       cwd=fixture, capture_output=True, text=True, check=True)
print(demo.stdout, flush=True)
print(tests.stderr, flush=True)
contract_reproduction = None
if RUN_CONTRACT:
    package = ROOT / 'bearcheck'
    package.mkdir()
    with zipfile.ZipFile(bundle / 'bearcheck_0_3_3.zip') as archive:
        assert all(not p.is_absolute() and '..' not in p.parts for p in map(Path, archive.namelist()))
        archive.extractall(package)
    record_path = ROOT / 'contract_reproduction.json'
    subprocess.run([sys.executable, str(package / 'reproduce.py'), '--output', str(record_path)],
                   cwd=package, check=True)
    contract_reproduction = json.loads(record_path.read_text())
    assert contract_reproduction['registered_cases_rerun'] == 64
    assert contract_reproduction['all_decision_tables_match']
    assert contract_reproduction['package_cli_integration_passed']
result = {'archive_sha256': EXPECTED_SHA256, 'model_calls': 0,
          'reproduction': reproduction, 'diagnostic_demo': json.loads(demo.stdout),
          'contract_reproduction': contract_reproduction,
          'fixture_stdout': tests.stdout, 'fixture_stderr': tests.stderr,
          'python': sys.version,
          'scope': 'Curated arithmetic and synthetic diagnostics, without competition data or model inference. Not a repair result or formal Writeup submission.'}
(ROOT / 'verification.json').write_text(json.dumps(result, indent=2) + '\\n')
'''
    compile(source, 'reproduce.py', 'exec')
    if len(source.encode()) > 1_000_000:
        raise ValueError('Kaggle source exceeds one megabyte')
    metadata = {'id': 'colinwangasia/' + args.slug, 'title': args.title,
                'code_file': 'reproduce.py', 'language': 'python', 'kernel_type': 'script',
                'is_private': True, 'enable_gpu': False, 'enable_tpu': False,
                'enable_internet': False, 'competition_sources': [], 'dataset_sources': [],
                'kernel_sources': [], 'model_sources': []}
    args.directory.mkdir(parents=True)
    (args.directory / 'reproduce.py').write_text(source)
    (args.directory / 'kernel-metadata.json').write_text(json.dumps(metadata, indent=2) + '\n')
    record = {'archive_sha256': archive_sha, 'script_sha256': hashlib.sha256(source.encode()).hexdigest(),
              'source_bytes': len(source.encode()), 'private': True, 'gpu': False, 'model_calls': 0}
    (args.directory / 'asset_hashes.json').write_text(json.dumps(record, indent=2) + '\n')
    print(json.dumps(record, indent=2))


if __name__ == '__main__':
    main()
