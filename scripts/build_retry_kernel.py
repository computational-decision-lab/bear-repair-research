#!/usr/bin/env python3
"""Retry the sole v8 trial with zero model calls after the CUDA server failure.

No prompt, controller, sampling, task budget, or qualification is changed.
Original complete-pair analysis remains primary; this is a recovery sensitivity.
"""
import ast
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
source_path = ROOT/'kaggle/pilot/pilot.py'
source = source_path.read_text()
launch = json.loads((ROOT/'results/pilot/pilot_v8_launch.json').read_text())
assert hashlib.sha256(source.encode()).hexdigest() == launch['script_sha256']
raw_path = ROOT/'data/pilot_v8/per_run/fixed/requests_7433.json'
raw = json.loads(raw_path.read_text())
assert raw['total_llm_calls'] == 0 and raw['tool_calls'] == 0
assert 'Connection error' in raw['error_message'] and not raw['agent_patch']
node = ast.parse(source).body[0]
assert isinstance(node, ast.Assign) and node.targets[0].id == 'CHILD_SOURCE'
child = ast.literal_eval(node.value)
parent = {
    'kernel': 'colinwangasia/gemma-bear-paired-pilot-20261112', 'version': 8,
    'raw_result_sha256': hashlib.sha256(raw_path.read_bytes()).hexdigest(),
    'instance_id': 'requests_7433', 'policy': 'fixed',
    'reason': 'CUDA worker failed; connection error before the first model call.',
    'analysis': 'Recovery sensitivity only; retain the original complete-pair primary analysis.',
}
anchor = "manifest['source_import_policy'] = SOURCE_IMPORT_POLICY"
assert child.count(anchor) == 1
child = child.replace(anchor, 'manifest[\'infrastructure_retry\'] = '+repr(parent)+'\n'+anchor)
anchor = "            instance_id = selected['instance_id']\n            print('START'"
replacement = "            instance_id = selected['instance_id']\n            if (instance_id, policy) != ('requests_7433', 'fixed'):\n                continue\n            print('START'"
assert child.count(anchor) == 1
child = child.replace(anchor, replacement)
retry_source = 'CHILD_SOURCE = '+repr(child)+'\n'+''.join(source.splitlines(True)[node.end_lineno:])
compile(retry_source, 'retry.py', 'exec')
output = ROOT/'kaggle/retry'
output.mkdir(parents=True, exist_ok=True)
(output/'retry.py').write_text(retry_source)
metadata = json.loads((ROOT/'kaggle/pilot/kernel-metadata.json').read_text())
metadata.update(id='colinwangasia/gemma-bear-missing-trial-retry-20261112',
                title='Gemma BEAR Missing Trial Retry 20261112', code_file='retry.py')
(output/'kernel-metadata.json').write_text(json.dumps(metadata, indent=2)+'\n')
record = {'parent': parent,
          'original_script_sha256': hashlib.sha256(source.encode()).hexdigest(),
          'retry_script_sha256': hashlib.sha256(retry_source.encode()).hexdigest(),
          'frozen_asset_hashes': launch['asset_hashes']}
(ROOT/'results/pilot/retry_plan.json').write_text(json.dumps(record, indent=2)+'\n')
print(json.dumps({'scope': 'One zero-model-call infrastructure failure',
                  'policy_assets_unchanged': True, 'private': metadata['is_private']}))
