#!/usr/bin/env python3
"""Package the reviewed control without regenerating its prompt/model assets."""
import base64
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import shutil
import zipfile

ROOT = Path(__file__).resolve().parents[1]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    analysis = json.loads((ROOT/'results/architecture_v1/reserved23_reviewed_analysis_v1.json').read_text())
    assert analysis['review_complete'] and len(analysis['rows']) == 92
    policy = 'official_prompt'
    manifest = json.loads((ROOT/'data/architecture_reserved23_v1/run_manifest.json').read_text())
    expected = manifest['built_agent_hashes'][policy]
    source = ROOT/'data/architecture_reserved23_v1_shard0/agents'/policy
    observed = {str(p.relative_to(source)):digest(p) for p in source.rglob('*') if p.is_file()}
    assert observed == expected
    output = ROOT/'artifacts/main_20261113_official12b_v1'
    if output.exists():
        raise FileExistsError('Preserve existing main candidate')
    directory = output/'agent'
    shutil.copytree(source, directory)
    # These limits were supplied by EvalConfig in the 92-run experiment,
    # independently of its prompt directory. Make them explicit for the scorer.
    budget = 'evaluation:\n  timeout_seconds: 60\n  max_tool_calls: 40\n  max_time_minutes: 4\n  max_turns: 60\n'
    (directory/'eval_config.yaml').write_text(budget)
    archive = output/'submission.zip'
    with zipfile.ZipFile(archive, 'w', zipfile.ZIP_DEFLATED) as z:
        for p in sorted(directory.rglob('*')):
            if p.is_file():
                assert not p.is_symlink()
                z.write(p, p.relative_to(directory))
    with zipfile.ZipFile(archive) as z:
        assert z.testzip() is None
        assert 'agent.yaml' in z.namelist()
        assert len(z.namelist()) == 4
        for info in z.infolist():
            assert info.filename == str(Path(info.filename))
            assert not Path(info.filename).is_absolute() and '..' not in Path(info.filename).parts
    hashes = {str(p.relative_to(directory)):digest(p) for p in directory.rglob('*') if p.is_file()}
    record = dict(created_utc=datetime.now(timezone.utc).isoformat(),
                  policy=policy, model=manifest['plan']['model'],
                  selection='Post-outcome deployment selection: tied highest accepted count (9/23) with fixed and staged_history; simpler single-agent control and lowest observed aggregate agent time of the tied policies. Not a demonstrated architecture improvement.',
                  source_agent_hashes=expected, packaged_hashes=hashes,
                  changes_from_evaluated_agent=['Adds eval_config.yaml matching the explicit evaluated operational limits; prompt, model and sampling bytes unchanged.'],
                  reviewed_analysis_sha256=digest(ROOT/'results/architecture_v1/reserved23_reviewed_analysis_v1.json'),
                  zip_sha256=digest(archive), zip_bytes=archive.stat().st_size,
                  archive=str(archive), new_model_calls=0,
                  caution='Development subprocess test acceptance does not equal official Docker/hidden-task performance. Four-minute task limit is not a proof that all hidden tasks fit the central twelve-hour budget; hidden task count/setup costs are unknown.')
    (output/'build_record.json').write_text(json.dumps(record,indent=2)+'\n')
    stage = ROOT/'kaggle/main_candidate_preflight_20261113_v1'
    stage.mkdir()
    child = '''import os,sys,json,hashlib,base64,zipfile,io,asyncio
from pathlib import Path
os.environ['OTEL_SDK_DISABLED']='true'
os.environ['LITELLM_LOCAL_MODEL_COST_MAP']='True'
os.environ['HF_HUB_OFFLINE']='1'
'''
    child += 'PAYLOAD = '+repr(base64.b64encode(archive.read_bytes()).decode())+'\n'
    child += 'EXPECTED = '+repr(hashes)+'\n'
    child += 'PREFLIGHT_SOURCE = '+repr((ROOT/'scripts/preflight_submission.py').read_text())+'\n'
    child += '''directory=Path('/kaggle/working/candidate')
directory.mkdir()
with zipfile.ZipFile(io.BytesIO(base64.b64decode(PAYLOAD))) as z:
    z.extractall(directory)
actual={str(p.relative_to(directory)):hashlib.sha256(p.read_bytes()).hexdigest() for p in directory.rglob('*') if p.is_file()}
assert actual==EXPECTED
helper=Path('/kaggle/working/preflight_submission.py')
helper.write_text(PREFLIGHT_SOURCE)
sys.path.insert(0,str(helper.parent))
from adk_submission import validate_directory
from adk_submission.discovery import discover_declared_models
from swegemma.config import build_submission_limits
from preflight_submission import preflight
import yaml
limits,generation=build_submission_limits()
validate_directory(directory,limits=limits)
models=sorted(discover_declared_models(directory))
assert models==['gemma-4-12b-it-qat-w4a16-ct']
budgets=yaml.safe_load((directory/'eval_config.yaml').read_text())
assert budgets=={'evaluation':{'timeout_seconds':60,'max_tool_calls':40,'max_time_minutes':4,'max_turns':60}}
compiled=asyncio.run(preflight(directory,models[0],limits,generation,required_tool_names={'submit_patch','get_status','read_file','run_command','edit_file'}))
report={'validated':True,'models':models,'budgets':budgets,'compilation':compiled,'packaged_hashes':actual,'model_calls':0}
Path('/kaggle/working/main_candidate_preflight.json').write_text(json.dumps(report,indent=2)+'\\n')
print(json.dumps(report),flush=True)
'''
    script='CHILD_SOURCE = '+repr(child)+'\n'+(ROOT/'kaggle/bootstrap_runtime.py').read_text()
    compile(script, 'experiment.py', 'exec')
    (stage/'experiment.py').write_text(script)
    metadata=json.loads((ROOT/'kaggle/assertion_contract_preflight_v1/kernel-metadata.json').read_text())
    metadata.update(id='colinwangasia/bear-main-candidate-preflight-20261113',title='BEAR Main Candidate Preflight 20261113')
    (stage/'kernel-metadata.json').write_text(json.dumps(metadata,indent=2)+'\n')
    print(json.dumps({'archive':str(archive),'sha256':digest(archive),'bytes':archive.stat().st_size,'stage':str(stage)}))


if __name__=='__main__':
    main()
