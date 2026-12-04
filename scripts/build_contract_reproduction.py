#!/usr/bin/env python3
"""Create a private CPU rerun of the complete standalone contract resource."""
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
    args = parser.parse_args()
    if args.directory.exists():
        raise FileExistsError('Keep staged versions immutable')
    raw = args.archive.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    code = 'import base64, hashlib, io, json, subprocess, sys, zipfile\nfrom pathlib import Path\n'
    code += 'ARCHIVE_B64 = ' + repr(base64.b64encode(raw).decode()) + '\n'
    code += 'ARCHIVE_NAME = ' + repr(args.archive.name) + '\n'
    code += 'EXPECTED_SHA256 = ' + repr(digest) + '\n'
    code += '''root = Path('/kaggle/working')
raw = base64.b64decode(ARCHIVE_B64)
assert hashlib.sha256(raw).hexdigest() == EXPECTED_SHA256
(root / ARCHIVE_NAME).write_bytes(raw)
resource = root / 'resource'
resource.mkdir()
with zipfile.ZipFile(io.BytesIO(raw)) as archive:
    assert all(not p.is_absolute() and '..' not in p.parts for p in map(Path, archive.namelist()))
    archive.extractall(resource)
manifest = json.loads((resource / 'manifest.json').read_text())
for name, entry in manifest['files'].items():
    path = resource / name
    assert path.stat().st_size == entry['bytes'] and hashlib.sha256(path.read_bytes()).hexdigest() == entry['sha256']
process = subprocess.run([sys.executable, str(resource / 'scripts/run_evidence_conformance.py'),
                          '--output', str(root / 'recomputed_conformance.json')],
                         cwd=resource, text=True, capture_output=True, check=True)
observed = json.loads((root / 'recomputed_conformance.json').read_text())
expected = json.loads((resource / 'results/evidence_contract_v1/conformance_v1.json').read_text())
for key in ['categories', 'case_templates', 'all_cases', 'families']:
    assert observed['summary'][key] == expected['summary'][key], key
assert observed['source_sha256'] == expected['source_sha256']
assert observed['plan_sha256'] == expected['plan_sha256']
demo = subprocess.run([sys.executable, str(resource / 'examples/assertion_contract_demo.py')],
                      cwd=resource, text=True, capture_output=True, check=True)
tests = subprocess.run([sys.executable, '-m', 'unittest', 'discover', '-s', 'tests',
                        '-p', 'test_assertion_contract.py', '-v'],
                       cwd=resource, text=True, capture_output=True, check=True)
result = {'archive_sha256': EXPECTED_SHA256, 'payload_hashes_verified': len(manifest['files']),
          'all_registered_cases_rerun': len(observed['records']), 'decision_tables_match': True,
          'source_and_plan_hashes_match': True, 'local_costs': expected['summary']['costs'],
          'remote_costs': observed['summary']['costs'], 'model_calls': 0,
          'demo': json.loads(demo.stdout), 'fixture_stderr': tests.stderr, 'python': sys.version,
          'scope': 'Offline diagnostic rerun from source. Designed related fixtures, no semantic-oracle or model-repair superiority claim.'}
(root / 'verification.json').write_text(json.dumps(result, indent=2) + '\\n')
print(json.dumps(result, indent=2), flush=True)
'''
    compile(code, 'contract_reproduction.py', 'exec')
    if len(code.encode()) > 1_000_000:
        raise ValueError('Source too large for Kaggle')
    args.directory.mkdir(parents=True)
    (args.directory / 'reproduce.py').write_text(code)
    metadata = {'id': 'colinwangasia/' + args.slug, 'title': args.title,
                'language': 'python', 'kernel_type': 'script', 'code_file': 'reproduce.py',
                'is_private': True, 'enable_gpu': False, 'enable_tpu': False,
                'enable_internet': False, 'dataset_sources': [], 'model_sources': [],
                'kernel_sources': [], 'competition_sources': []}
    (args.directory / 'kernel-metadata.json').write_text(json.dumps(metadata, indent=2) + '\n')
    record = {'archive_sha256': digest, 'script_sha256': hashlib.sha256(code.encode()).hexdigest(),
              'source_bytes': len(code.encode()), 'model_calls': 0, 'gpu': False, 'private': True}
    (args.directory / 'asset_hashes.json').write_text(json.dumps(record, indent=2) + '\n')
    print(json.dumps(record, indent=2))


if __name__ == '__main__':
    main()
