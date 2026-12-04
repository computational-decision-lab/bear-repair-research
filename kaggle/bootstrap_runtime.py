"""Create an isolated Python 3.12 runtime from a private, CPU-built wheel cache."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import time
import tarfile

from packaging.utils import canonicalize_name, parse_wheel_filename


root = Path('/kaggle/working')
manifest_candidates = list(Path('/kaggle/input').rglob('runtime_cache/manifest.json'))
if len(manifest_candidates) != 1:
    raise RuntimeError(f'Expected one complete dependency cache; found {len(manifest_candidates)}')
cache = manifest_candidates[0].parent
cache_manifest = json.loads((cache / 'manifest.json').read_text())
wheelhouse_candidates = sorted({p.parent for p in Path('/kaggle/input').rglob('adk_submission-*.whl')})
if len(wheelhouse_candidates) != 1:
    raise RuntimeError(f'Expected one official wheelhouse; found {len(wheelhouse_candidates)}')
wheelhouse = wheelhouse_candidates[0]
omitted = set(cache_manifest['omitted_official_wrappers'])
official = []
for wheel in sorted(wheelhouse.glob('*.whl')):
    name = canonicalize_name(parse_wheel_filename(wheel.name)[0])
    if name in omitted or 'cutlass' in name:
        continue
    official.append(wheel)
present_official = {canonicalize_name(parse_wheel_filename(p.name)[0]) for p in official}
required_official = {'adk-submission', 'adk-eval-core', 'swegemma', 'google-adk'}
if not required_official <= present_official:
    raise RuntimeError(f'Official wheelhouse lacks required packages: {sorted(required_official - present_official)}')
external = sorted((cache / 'wheels').glob('*.whl'))
for wheel in external:
    expected = cache_manifest['wheels'][wheel.name]
    if wheel.stat().st_size != expected['bytes'] or hashlib.sha256(wheel.read_bytes()).hexdigest() != expected['sha256']:
        raise RuntimeError(f'Cached dependency checksum mismatch: {wheel.name}')
test_manifest_path = next(Path('/kaggle/input').rglob('runtime_test_cache/manifest.json'), None)
if test_manifest_path is None:
    raise RuntimeError('The separate development/test dependency cache is missing')
test_manifest = json.loads(test_manifest_path.read_text())
extras = sorted((test_manifest_path.parent / 'wheels').glob('*.whl'))
for wheel in extras:
    expected = test_manifest['wheels'][wheel.name]
    if wheel.stat().st_size != expected['bytes'] or hashlib.sha256(wheel.read_bytes()).hexdigest() != expected['sha256']:
        raise RuntimeError(f'Cached test dependency checksum mismatch: {wheel.name}')

uv = shutil.which('uv')
assert uv, 'uv is required to install the offline dependency cache'
python_archive = test_manifest_path.parent / 'python312.tar.gz'
if hashlib.sha256(python_archive.read_bytes()).hexdigest() != test_manifest['python_archive_sha256']:
    raise RuntimeError('Python runtime archive checksum mismatch')
python_root = Path('/tmp/bear-python')
python_root.mkdir(parents=True, exist_ok=True)
with tarfile.open(python_archive) as archive:
    archive.extractall(python_root, filter='data')
interpreter = python_root / test_manifest['interpreter']
assert interpreter.exists(), 'Python 3.12 is required by the official native wheels'
environment = Path('/tmp/bear-runtime312')
started = time.monotonic()
subprocess.run([uv, 'venv', '--python', str(interpreter), str(environment)], check=True)
python = environment / 'bin/python'
with (root / 'runtime_install.log').open('w') as log:
    completed = subprocess.run([uv, 'pip', 'install', '--python', str(python),
                                '--no-index', '--no-deps',
                                *map(str, official + external + extras)],
                               stdout=log, stderr=subprocess.STDOUT, text=True)
if completed.returncode:
    print((root / 'runtime_install.log').read_text()[-16000:], flush=True)
    raise RuntimeError('Isolated offline runtime installation failed')

sites = list(environment.glob('lib/python*/site-packages'))
assert len(sites) == 1
libraries = [str(p) for p in (sites[0] / 'nvidia').glob('*/lib')]
env = dict(os.environ)
env['PATH'] = str(environment / 'bin') + os.pathsep + env.get('PATH', '')
env['LD_LIBRARY_PATH'] = os.pathsep.join(libraries + [env.get('LD_LIBRARY_PATH', '')])
env.pop('PYTHONPATH', None)
env['PIP_NO_INDEX'] = '1'
env['PIP_FIND_LINKS'] = ' '.join(map(str, [cache / 'wheels', wheelhouse, test_manifest_path.parent / 'wheels']))
record = dict(cache_manifest)
record.update(install_seconds=time.monotonic() - started,
              official_wheels=[p.name for p in official],
              runtime_library_paths=libraries, test_dependencies=test_manifest)
(root / 'runtime_compatibility.json').write_text(json.dumps(record, indent=2) + '\n')
print('ISOLATED RUNTIME INSTALLED', len(official), len(external), flush=True)
child = root / 'run_pilot.py'
child.write_text(CHILD_SOURCE)
subprocess.run([str(python), str(child)], env=env, check=True)
