#!/usr/bin/env python3
"""Stage a frozen private development/evaluation experiment or CPU controls."""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--stage',choices=['development','qualification','replacement_qualification','heldout'],required=True)
    parser.add_argument('--candidate',choices=['concise','transaction','active'])
    args=parser.parse_args()
    protocol=json.loads((ROOT/'configs/architecture_v1.json').read_text())
    is_controls=args.stage in {'qualification','replacement_qualification'}
    freeze=ROOT/'results/architecture_v1'/('build_'+args.stage+'.json')
    if freeze.exists():
        raise FileExistsError('Preserve earlier build records; version the experiment before rebuilding')
    selection=None
    if args.stage=='heldout':
        selection=json.loads((ROOT/'configs/architecture_selection_v1.json').read_text())
        if args.candidate and args.candidate!=selection['candidate']:
            parser.error('Candidate differs from the frozen selection')
        args.candidate=selection['candidate']
    task_list=protocol['development_tasks'] if args.stage=='development' else protocol['heldout_tasks']
    if args.stage=='replacement_qualification':
        task_list=json.loads((ROOT/'configs/architecture_replacements_v1.json').read_text())['tasks']
    plan={**protocol,'tasks':task_list,'stage':args.stage,
          'policies':protocol['development_candidates'] if args.stage=='development' else ['fixed',args.candidate]}
    if selection:
        plan.update(tasks=selection['tasks'],policies=selection['policies'],frozen_selection=selection)
        task_list=selection['tasks']
    assets={str(p.relative_to(ROOT)):p.read_text() for p in (ROOT/'architecture').rglob('*') if p.is_file() and p.suffix in {'.py','.md'}}
    assets.update({str(p.relative_to(ROOT)):p.read_text() for p in (ROOT/'submission').rglob('*') if p.is_file() and '__pycache__' not in p.parts})
    for name in ['scripts/build_submission.py','scripts/build_architecture.py','scripts/pilot_results.py','scripts/sandbox_checks.py','scripts/preflight_submission.py','configs/architecture_v1.json']:
        assets[name]=(ROOT/name).read_text()
    if 'official_prompt' in plan['policies']:
        name='data/official/sample_submission/prompts/system.md'
        assets[name]=(ROOT/name).read_text()
    assets['configs/pilot.json']=json.dumps(plan,indent=2)+'\n'
    staging='import os, json\nfrom pathlib import Path\nASSETS = '+repr(assets)+'\n'
    staging+="for name, source in ASSETS.items():\n    path=Path('/kaggle/working/bear_project')/name\n    path.parent.mkdir(parents=True,exist_ok=True)\n    path.write_text(source)\n"
    if is_controls:
        staging+="os.environ['OTEL_SDK_DISABLED']='true'\nos.environ['LITELLM_LOCAL_MODEL_COST_MAP']='True'\nos.environ['HF_HUB_OFFLINE']='1'\n"
        runner=(ROOT/'kaggle/run_verification.py').read_text()
        child=staging+runner
    else:
        child=staging+(ROOT/'kaggle/configure_offline.py').read_text()+'\n'+(ROOT/'kaggle/run_architecture.py').read_text()
    source='CHILD_SOURCE = '+repr(child)+'\n'+(ROOT/'kaggle/bootstrap_runtime.py').read_text()
    compile(source,'experiment.py','exec')
    directory=ROOT/'kaggle'/('architecture_'+args.stage)
    directory.mkdir(parents=True,exist_ok=True)
    (directory/'experiment.py').write_text(source)
    metadata=json.loads((ROOT/'kaggle/pilot/kernel-metadata.json').read_text())
    title={'replacement_qualification':'Gemma BEAR Replacement Controls 20261112'}.get(args.stage,
        'Gemma BEAR Architecture '+args.stage.replace('_',' ').title()+' 20261112')
    if len(title)>50:
        raise ValueError('Kaggle titles must have at most 50 characters')
    metadata.update(id='colinwangasia/'+title.lower().replace(' ','-'),title=title,code_file='experiment.py',enable_gpu=not is_controls)
    if is_controls:
        metadata['model_sources']=[]
        metadata.pop('machine_shape',None)
    (directory/'kernel-metadata.json').write_text(json.dumps(metadata,indent=2)+'\n')
    hashes={name:hashlib.sha256(value.encode()).hexdigest() for name,value in assets.items()}
    record={'stage':args.stage,'assets':hashes,'runner_sha256':hashlib.sha256(child.encode()).hexdigest(),
            'script_sha256':hashlib.sha256(source.encode()).hexdigest(),'candidate':args.candidate,'tasks':[x['instance_id'] for x in task_list]}
    (directory/'asset_hashes.json').write_text(json.dumps(record,indent=2)+'\n')
    freeze.write_text(json.dumps(record,indent=2)+'\n')
    print(json.dumps({'directory':str(directory),'private':True,'stage':args.stage,'asset_count':len(assets)}))


if __name__=='__main__':
    main()
