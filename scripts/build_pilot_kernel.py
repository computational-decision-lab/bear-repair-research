#!/usr/bin/env python3
"""Stage only the BEAR source and frozen configuration in a private Kaggle run."""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
out = ROOT / 'kaggle/pilot'
out.mkdir(parents=True, exist_ok=True)
paths = [p for p in (ROOT / 'submission').rglob('*') if p.is_file() and '__pycache__' not in p.parts]
paths += [ROOT / name for name in ['scripts/build_submission.py', 'scripts/pilot_results.py',
                                 'scripts/sandbox_checks.py', 'scripts/preflight_submission.py',
                                 'configs/pilot.json']]
assets = {str(p.relative_to(ROOT)): p.read_text() for p in paths}
staging = 'import json\nfrom pathlib import Path\n'
staging += 'ASSETS = ' + repr(assets) + '\n'
staging += "for name, source in ASSETS.items():\n    path = Path('/kaggle/working/bear_project') / name\n    path.parent.mkdir(parents=True, exist_ok=True)\n    path.write_text(source)\n"
# Reuse only the official offline serving/logging environment, not its global
# force-reinstall step. The outer process builds a clean 3.12 environment.
bootstrap = (ROOT / 'kaggle/configure_offline.py').read_text()
interpreter_guard = '''import sys, os, shutil, json, importlib.metadata
print('RUNTIME PYTHON', sys.version, flush=True)
for package in ['torch','numpy','pydantic','msgspec','cbor2','pybase64','setproctitle','xgrammar','outlines-core']:
    try: print('BASE PACKAGE', package, importlib.metadata.version(package), flush=True)
    except importlib.metadata.PackageNotFoundError: print('BASE PACKAGE MISSING', package, flush=True)
'''
child = interpreter_guard + staging + '\n' + bootstrap + '\n' + (ROOT / 'kaggle/run_experiment.py').read_text()
source = 'CHILD_SOURCE = ' + repr(child) + '\n' + (ROOT / 'kaggle/bootstrap_runtime.py').read_text()
compile(source, 'pilot.py', 'exec')
(out / 'pilot.py').write_text(source)
metadata = json.loads((ROOT / 'kaggle/smoke/kernel-metadata.json').read_text())
metadata.update(id='colinwangasia/gemma-bear-paired-pilot-20261112',
                title='Gemma BEAR Paired Pilot 20261112', code_file='pilot.py', kernel_type='script',
                kernel_sources=['colinwangasia/gemma-bear-runtime-cache-20261112',
                                'colinwangasia/gemma-bear-test-cache-20261112'])
(out / 'kernel-metadata.json').write_text(json.dumps(metadata, indent=2) + '\n')
manifest = {name: hashlib.sha256(value.encode()).hexdigest() for name, value in assets.items()}
(out / 'asset_hashes.json').write_text(json.dumps(manifest, indent=2) + '\n')
print(json.dumps({'script_bytes': len(source.encode()), 'asset_count': len(assets), 'private': True, 'internet': False}))
