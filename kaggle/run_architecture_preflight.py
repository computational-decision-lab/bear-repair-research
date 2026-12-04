"""Compile staged agents against actual harness tools without model inference."""
import asyncio
import hashlib
import json
from pathlib import Path
import sys
import time

from swegemma.config import build_submission_limits
from adk_submission import validate_directory

ROOT=Path('/kaggle/working')
PROJECT=ROOT/'bear_project'
sys.path.insert(0,str(PROJECT/'scripts'))
from build_architecture import build
from preflight_submission import preflight
from sandbox_checks import environment_identity

plan=json.loads((PROJECT/'configs/pilot.json').read_text())
limits,generation=build_submission_limits()
record={'started_utc':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),
        'model_calls':0,'scope':'Real ADK/compiler/native-tool declarations; no repair efficacy or inference.'}
record['environment_sha256'],_=environment_identity(ROOT/'runtime_compatibility.json')
for policy in plan['policies']:
    directory=ROOT/'agents'/policy
    build(policy,directory,model=plan['model'])
    validate_directory(directory,limits=limits)
    required={'get_status','submit_patch'}
    if policy in {'concise','early_patch','matched_control','early_patch_matched','official_prompt','staged_history','staged_compact','witness_current','witness_paired','witness_current_v2','witness_paired_v2','witness_current_v3','witness_paired_v3','contract_current_control','contract_paired_control','contract_paired','budget_compact_256'}:
        required.update({'run_command','edit_file','read_file'})
        if policy in {'matched_control','early_patch_matched'} or policy.startswith(('witness_','contract_')):
            required.add('run_skill_script')
    elif policy in {'command','probe'}:
        required.add('run_command')
    else:
        required.add('run_skill_script')
    record[policy]=asyncio.run(preflight(directory,plan['model'],limits,generation,
                                        required_tool_names=required))
    record[policy]['files_sha256']={str(p.relative_to(directory)):hashlib.sha256(p.read_bytes()).hexdigest()
                                   for p in sorted(directory.rglob('*')) if p.is_file()}
(ROOT/'architecture_preflight.json').write_text(json.dumps(record,indent=2)+'\n')
print(json.dumps(record,indent=2),flush=True)
