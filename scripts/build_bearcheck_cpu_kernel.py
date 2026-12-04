#!/usr/bin/env python3
"""Stage a private, input-free CPU rerun of the installable diagnostic package."""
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
        raise FileExistsError('Preserve staged CPU versions')
    raw = args.archive.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    source = 'import base64, hashlib, io, json, subprocess, sys, zipfile\nfrom pathlib import Path\n'
    source += 'PAYLOAD = ' + repr(base64.b64encode(raw).decode()) + '\n'
    source += 'EXPECTED_SHA256 = ' + repr(digest) + '\n'
    source += 'ARCHIVE_NAME = ' + repr(args.archive.name) + '\n'
    source += '''root = Path('/kaggle/working')
raw = base64.b64decode(PAYLOAD)
assert hashlib.sha256(raw).hexdigest() == EXPECTED_SHA256
(root / ARCHIVE_NAME).write_bytes(raw)
package = root / 'resource'
with zipfile.ZipFile(io.BytesIO(raw)) as archive:
    assert all(not p.is_absolute() and '..' not in p.parts for p in map(Path, archive.namelist()))
    archive.extractall(package)
result_path = root / 'package_reproduction.json'
subprocess.run([sys.executable, str(package / 'reproduce.py'), '--output', str(result_path)],
               cwd=package, check=True)
record = json.loads(result_path.read_text())
assert record['model_calls'] == 0 and record['registered_cases_rerun'] == 64
assert record['package_cli_integration_passed'] and record['all_decision_tables_match']
record['archive_sha256'] = EXPECTED_SHA256
(root / 'verification.json').write_text(json.dumps(record, indent=2) + '\\n')
print(json.dumps(record, indent=2), flush=True)
'''
    compile(source, 'reproduce.py', 'exec')
    args.directory.mkdir(parents=True)
    (args.directory / 'reproduce.py').write_text(source)
    metadata = {'id': 'colinwangasia/' + args.slug, 'title': args.title,
        'language': 'python', 'kernel_type': 'script', 'code_file': 'reproduce.py',
        'is_private': True, 'enable_gpu': False, 'enable_tpu': False, 'enable_internet': False,
        'dataset_sources': [], 'kernel_sources': [], 'competition_sources': [], 'model_sources': []}
    (args.directory / 'kernel-metadata.json').write_text(json.dumps(metadata, indent=2) + '\n')
    record = {'archive_sha256': digest, 'script_sha256': hashlib.sha256(source.encode()).hexdigest(),
              'model_calls': 0, 'private': True, 'gpu': False}
    (args.directory / 'asset_hashes.json').write_text(json.dumps(record, indent=2) + '\n')
    print(json.dumps(record, indent=2))


if __name__ == '__main__':
    main()
