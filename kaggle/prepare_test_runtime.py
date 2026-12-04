"""Cache small development/test dependencies against the frozen inference lock."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tarfile

from packaging.utils import canonicalize_name, parse_wheel_filename

cache = next(Path('/kaggle/input').rglob('runtime_cache/runtime.lock')).parent
out = Path('/kaggle/working/runtime_test_cache')
out.mkdir(parents=True, exist_ok=True)
requirements = ['pytest-timeout', 'pytest-asyncio', 'pytest-httpbin', 'pytest-xdist',
                'pytest-cov', 'trustme', 'requests-mock', 'dirty-equals',
                'hatchling', 'flit-core', 'poetry-core', 'pdm-backend', 'wheel',
                'inline-snapshot[black]', 'ujson', 'orjson']
(out / 'requirements.in').write_text('\n'.join(requirements) + '\n')
subprocess.run(['uv', 'pip', 'compile', str(out / 'requirements.in'),
                '--python-version', '3.12', '--python-platform', 'x86_64-manylinux_2_39',
                '--constraint', str(cache / 'runtime.lock'), '--only-binary', ':all:',
                '--output-file', str(out / 'resolved.lock'), '--no-annotate', '--no-header'], check=True)
existing = {canonicalize_name(parse_wheel_filename(p.name)[0]) for p in (cache / 'wheels').glob('*.whl')}
official = Path('/kaggle/input/datasets/metric/gemma-4-developer-agent-wheelhouse')
existing |= {canonicalize_name(parse_wheel_filename(p.name)[0]) for p in official.glob('*.whl')}
lines = [line for line in (out / 'resolved.lock').read_text().splitlines()
         if line and not line.startswith('#') and canonicalize_name(line.split('==')[0]) not in existing]
(out / 'extra.lock').write_text('\n'.join(lines) + '\n')
subprocess.run([sys.executable, '-m', 'pip', 'download', '--no-deps', '--only-binary=:all:',
                '--python-version', '312', '--implementation', 'cp', '--abi', 'cp312',
                '--platform', 'manylinux_2_28_x86_64', '--platform', 'manylinux2014_x86_64',
                '--platform', 'manylinux_2_17_x86_64', '--dest', str(out / 'wheels'),
                '--requirement', str(out / 'extra.lock')], check=True)
manifest = {p.name: {'sha256': hashlib.sha256(p.read_bytes()).hexdigest(),
                     'bytes': p.stat().st_size} for p in sorted((out / 'wheels').glob('*.whl'))}
(out / 'manifest.json').write_text(json.dumps({'wheels': manifest}, indent=2) + '\n')
# The base image's /usr/bin/python3.12 lacks ensurepip. A full interpreter keeps
# the official per-task virtual environments and their installers independent.
python_build = Path('/tmp/bear-python-build')
subprocess.run(['uv', 'python', 'install', '3.12', '--install-dir', str(python_build), '--no-bin'], check=True)
interpreters = sorted({p.resolve() for p in python_build.glob('*/bin/python3.12')})
assert len(interpreters) == 1, interpreters
archive_path = out / 'python312.tar.gz'
with tarfile.open(archive_path, 'w:gz') as archive:
    archive.add(interpreters[0].parents[1], arcname='python312')
record = {'wheels': manifest, 'interpreter': 'python312/bin/python3.12',
          'python_archive_sha256': hashlib.sha256(archive_path.read_bytes()).hexdigest()}
(out / 'manifest.json').write_text(json.dumps(record, indent=2) + '\n')
print('TEST CACHE COMPLETE', len(manifest), flush=True)
