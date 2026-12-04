#!/usr/bin/env python3
"""Build an offline CPU test-qualification kernel using the same dependencies."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
out = ROOT / 'kaggle/verify'
out.mkdir(parents=True, exist_ok=True)
assets = {name:(ROOT / name).read_text() for name in
          ['configs/pilot.json','scripts/pilot_results.py','scripts/sandbox_checks.py']}
staging = 'import os, json\nfrom pathlib import Path\nASSETS = ' + repr(assets) + '\n'
staging += "for name, source in ASSETS.items():\n    path = Path('/kaggle/working/bear_project') / name\n    path.parent.mkdir(parents=True,exist_ok=True)\n    path.write_text(source)\n"
staging += "os.environ['OTEL_SDK_DISABLED']='true'\nos.environ['LITELLM_LOCAL_MODEL_COST_MAP']='True'\nos.environ['HF_HUB_OFFLINE']='1'\n"
child = staging + (ROOT / 'kaggle/run_verification.py').read_text()
source = 'CHILD_SOURCE = ' + repr(child) + '\n' + (ROOT / 'kaggle/bootstrap_runtime.py').read_text()
compile(source, 'verify.py', 'exec')
(out / 'verify.py').write_text(source)
metadata = json.loads((ROOT / 'kaggle/pilot/kernel-metadata.json').read_text())
metadata.update(id='colinwangasia/gemma-bear-empty-patch-check-20261112',
                title='Gemma BEAR Empty Patch Check 20261112', code_file='verify.py',
                kernel_type='script', enable_gpu=False, model_sources=[])
metadata.pop('machine_shape', None)
(out / 'kernel-metadata.json').write_text(json.dumps(metadata, indent=2) + '\n')
print(json.dumps({'private':True,'gpu':False,'internet':False,'script_bytes':len(source.encode())}))
