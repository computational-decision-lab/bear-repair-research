#!/usr/bin/env python3
"""Package the paper, original source, and measured results from an allowlist."""
import hashlib
import json
from pathlib import Path
import zipfile

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / 'artifacts/bear_research_bundle.zip'
files = [ROOT / name for name in [
    'README.md', 'LICENSE', 'THIRD_PARTY_NOTICES.md', 'kaggle_writeup.md',
    'manuscript/bear_paper.pdf', 'manuscript/bear_latex_source.zip',
    'manuscript/build_manifest.json', 'artifacts/submission.zip',
    'results/reproduction_verification.json', 'results/competition_entry_status.json',
]]
for directory in ['docs', 'scripts', 'tests', 'configs', 'submission',
                  'results/evidence_audit', 'results/pilot', 'manuscript/figures']:
    files.extend(p for p in (ROOT / directory).rglob('*')
                 if p.is_file() and '__pycache__' not in p.parts
                 and p.suffix in {'.py', '.md', '.json', '.yaml', '.svg', '.pdf', '.png', '.lock'})
for name in ['kaggle/run_experiment.py', 'kaggle/prepare_runtime.py', 'kaggle/prepare_test_runtime.py',
             'kaggle/run_verification.py', 'kaggle/configure_offline.py',
             'kaggle/smoke/kernel-metadata.json', 'kaggle/smoke/runtime_check.py',
             'kaggle/bootstrap_runtime.py', 'kaggle/reproduce/reproduce.ipynb',
             'kaggle/reproduce/kernel-metadata.json',
             'kaggle/pilot/pilot.py', 'kaggle/pilot/kernel-metadata.json',
             'kaggle/pilot/asset_hashes.json',
             'kaggle/verify/verify.py', 'kaggle/verify/kernel-metadata.json',
             'kaggle/preflight/preflight.py', 'kaggle/preflight/kernel-metadata.json']:
    files.append(ROOT / name)
for name in ['kaggle/retry/retry.py', 'kaggle/retry/kernel-metadata.json']:
    if (ROOT/name).is_file():
        files.append(ROOT/name)
manifest = {}
for path in sorted(set(files)):
    if path.is_symlink() or not path.is_file() or not path.is_relative_to(ROOT):
        raise ValueError(f'Invalid artifact file: {path}')
    manifest[str(path.relative_to(ROOT))] = {
        'bytes': path.stat().st_size,
        'sha256': hashlib.sha256(path.read_bytes()).hexdigest(),
    }
OUTPUT.parent.mkdir(exist_ok=True)
with zipfile.ZipFile(OUTPUT, 'w', zipfile.ZIP_DEFLATED) as archive:
    for name in manifest:
        archive.write(ROOT / name, name)
    archive.writestr('bundle_manifest.json', json.dumps(manifest, indent=2) + '\n')
print(json.dumps({'path': str(OUTPUT), 'files': len(manifest),
                  'bytes': OUTPUT.stat().st_size,
                  'sha256': hashlib.sha256(OUTPUT.read_bytes()).hexdigest()}, indent=2))
