#!/usr/bin/env python3
"""Stage a CPU-only compilation/declaration check with no model inference."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
out = ROOT / 'kaggle/preflight'
out.mkdir(parents=True, exist_ok=True)
paths = [p for p in (ROOT / 'submission').rglob('*')
         if p.is_file() and '__pycache__' not in p.parts]
paths += [ROOT / name for name in ['scripts/build_submission.py',
                                 'scripts/preflight_submission.py', 'configs/pilot.json']]
assets = {str(p.relative_to(ROOT)): p.read_text() for p in paths}
child = '''import os, sys, json, asyncio
from pathlib import Path
os.environ['OTEL_SDK_DISABLED']='true'
os.environ['LITELLM_LOCAL_MODEL_COST_MAP']='True'
os.environ['HF_HUB_OFFLINE']='1'
PROJECT=Path('/kaggle/working/bear_project')
'''
child += 'ASSETS = ' + repr(assets) + '\n'
child += '''for name, source in ASSETS.items():
    path = PROJECT / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(source)
sys.path.insert(0,str(PROJECT/'scripts'))
from build_submission import build
from preflight_submission import preflight
from swegemma.config import build_submission_limits
pilot=json.loads((PROJECT/'configs/pilot.json').read_text())
limits, generation=build_submission_limits()
report={}
for policy in ['fixed','bear']:
    directory=Path('/kaggle/working/agents')/policy
    build(policy,directory)
    report[policy]=asyncio.run(preflight(directory,pilot['model'],limits,generation))
    print('COMPILED',policy,report[policy],flush=True)
Path('/kaggle/working/preflight_report.json').write_text(json.dumps(report,indent=2))
'''
source = 'CHILD_SOURCE = ' + repr(child) + '\n' + (ROOT / 'kaggle/bootstrap_runtime.py').read_text()
compile(source, 'preflight.py', 'exec')
(out / 'preflight.py').write_text(source)
metadata = json.loads((ROOT / 'kaggle/verify/kernel-metadata.json').read_text())
metadata.update(id='colinwangasia/gemma-bear-agent-preflight-20261112',
                title='Gemma BEAR Agent Preflight 20261112', code_file='preflight.py')
(out / 'kernel-metadata.json').write_text(json.dumps(metadata, indent=2) + '\n')
print(json.dumps({'private': True, 'gpu': False, 'script_bytes': len(source.encode())}))
