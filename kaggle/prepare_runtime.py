"""Build a private Python 3.12 dependency cache on CPU with internet access.

The L4 experiment remains offline. This kernel performs no inference and reads
no task labels. Official packages stay in the official input; only additional
dependency wheels are cached in the output for the later isolated runtime.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
import zipfile

from packaging.utils import canonicalize_name, parse_wheel_filename


ROOT = Path('/kaggle/working')
WHEELHOUSE = Path('/kaggle/input/datasets/metric/gemma-4-developer-agent-wheelhouse')
OUT = ROOT / 'runtime_cache'
OUT.mkdir(parents=True, exist_ok=True)
uv = shutil.which('uv')
assert uv, 'The runtime-cache builder requires the uv executable'

# The official wrapper exporter is 1.44.0, but the supplied ADK requires an
# OpenTelemetry SDK <=1.41.1. Let the resolver select the coherent 1.41.1 family.
OMIT = {'opentelemetry-exporter-otlp', 'prometheus-fastapi-instrumentator'}
requirements = ['pip', 'litellm', 'accelerate', 'pytest==8.3.4',
                'fastapi==0.128.0']
official_names = set()
for wheel in sorted(WHEELHOUSE.glob('*.whl')):
    name, version, _, _ = parse_wheel_filename(wheel.name)
    name = canonicalize_name(name)
    if 'cutlass' in name or name in OMIT:
        continue
    official_names.add(name)
    requirements.append(f'{name}=={version}')

(OUT / 'requirements.in').write_text('\n'.join(requirements) + '\n')
# The official xgrammar wheel declares transformers<5 while the official
# transformers wheel is 5.13.1. Preserve the supplied implementation and make
# that metadata exception explicit; actual import/inference is still required.
(OUT / 'overrides.in').write_text('transformers==5.13.1\n')
compile_command = [uv, 'pip', 'compile', str(OUT / 'requirements.in'),
                   '--python-version', '3.12', '--python-platform', 'x86_64-manylinux_2_39',
                   '--find-links', str(WHEELHOUSE), '--only-binary', ':all:',
                   '--output-file', str(OUT / 'runtime.lock'), '--no-annotate', '--no-header',
                   '--override', str(OUT / 'overrides.in')]
started = time.monotonic()
with (OUT / 'resolve.log').open('w') as log:
    result = subprocess.run(compile_command, stdout=log, stderr=subprocess.STDOUT, text=True)
if result.returncode:
    print((OUT / 'resolve.log').read_text()[-18000:], flush=True)
    raise RuntimeError(f'Dependency resolution failed with exit code {result.returncode}')

external = []
for line in (OUT / 'runtime.lock').read_text().splitlines():
    line = line.strip()
    if not line or line.startswith('#'):
        continue
    match = re.match(r'([A-Za-z0-9_.-]+)', line)
    assert match, line
    if canonicalize_name(match.group(1)) not in official_names:
        external.append(line)
(OUT / 'external.lock').write_text('\n'.join(external) + '\n')
download_dir = OUT / 'wheels'
download_dir.mkdir(exist_ok=True)
download_command = [sys.executable, '-m', 'pip', 'download', '--disable-pip-version-check',
                    '--no-deps', '--only-binary=:all:', '--python-version', '312',
                    '--implementation', 'cp', '--abi', 'cp312',
                    '--platform', 'manylinux_2_39_x86_64', '--platform', 'manylinux_2_35_x86_64',
                    '--platform', 'manylinux_2_34_x86_64', '--platform', 'manylinux_2_31_x86_64',
                    '--platform', 'manylinux_2_28_x86_64', '--platform', 'manylinux_2_27_x86_64',
                    '--platform', 'manylinux_2_24_x86_64', '--platform', 'manylinux2014_x86_64',
                    '--platform', 'manylinux_2_17_x86_64', '--platform', 'linux_x86_64',
                    '--dest', str(download_dir), '--requirement', str(OUT / 'external.lock')]
with (OUT / 'download.log').open('w') as log:
    result = subprocess.run(download_command, stdout=log, stderr=subprocess.STDOUT, text=True)
if result.returncode:
    print((OUT / 'download.log').read_text()[-18000:], flush=True)
    raise RuntimeError(f'Dependency download failed with exit code {result.returncode}')

manifest = {
    'created_utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
    'elapsed_seconds': time.monotonic() - started,
    'python_target': '3.12', 'cuda_target': 'as required by torch 2.10.0',
    'omitted_official_wrappers': sorted(OMIT), 'cpu_only': True,
    'dependency_overrides': ['transformers==5.13.1 (official xgrammar metadata declares <5)'],
    'compatibility_pins': ['fastapi==0.128.0 (vLLM metrics middleware failed with 0.141.1)'],
    'official_package_names': sorted(official_names),
    'wheels': {p.name: {'sha256': hashlib.sha256(p.read_bytes()).hexdigest(),
                       'bytes': p.stat().st_size} for p in sorted(download_dir.glob('*.whl'))},
}
(OUT / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
print(json.dumps({k: v for k, v in manifest.items() if k != 'wheels'}, indent=2), flush=True)
print('CACHED WHEELS', len(manifest['wheels']), flush=True)
