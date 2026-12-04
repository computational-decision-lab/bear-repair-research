#!/usr/bin/env python3
"""Stage a private CPU-only dependency-cache kernel; L4 runs stay offline."""
import json
import argparse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--test-dependencies', action='store_true')
args = parser.parse_args()
out = ROOT / ('kaggle/runtime_tests' if args.test_dependencies else 'kaggle/runtime')
out.mkdir(parents=True, exist_ok=True)
filename = 'prepare_test_runtime.py' if args.test_dependencies else 'prepare_runtime.py'
source = (ROOT / 'kaggle' / filename).read_text()
compile(source, 'prepare_runtime.py', 'exec')
(out / filename).write_text(source)
metadata = json.loads((ROOT / 'kaggle/smoke/kernel-metadata.json').read_text())
metadata.update(id='colinwangasia/gemma-bear-runtime-cache-20261112',
                title='Gemma BEAR Runtime Cache 20261112', code_file='prepare_runtime.py',
                kernel_type='script', enable_gpu=False, enable_internet=True,
                model_sources=[])
metadata.pop('machine_shape', None)
if args.test_dependencies:
    metadata.update(id='colinwangasia/gemma-bear-test-cache-20261112',
                    title='Gemma BEAR Test Cache 20261112', code_file=filename,
                    kernel_sources=['colinwangasia/gemma-bear-runtime-cache-20261112'])
(out / 'kernel-metadata.json').write_text(json.dumps(metadata, indent=2) + '\n')
print(json.dumps({'private': True, 'gpu': False, 'internet': True, 'script_bytes': len(source.encode())}))
