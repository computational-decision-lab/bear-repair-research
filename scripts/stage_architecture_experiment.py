#!/usr/bin/env python3
"""Freeze a versioned private architecture experiment from an explicit plan."""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('plan',type=Path)
    parser.add_argument('directory',type=Path)
    parser.add_argument('--slug',required=True)
    parser.add_argument('--title',required=True)
    parser.add_argument('--schedule',type=Path,
                        help='Optional frozen schedule JSON; binds policy order by task')
    mode=parser.add_mutually_exclusive_group()
    mode.add_argument('--controls',action='store_true',help='CPU empty/reference controls, without model inference')
    mode.add_argument('--preflight',action='store_true',help='CPU real compiler/native tool checks, without model inference')
    args=parser.parse_args()
    if args.directory.exists():
        raise FileExistsError('Use a new versioned staging directory')
    plan=json.loads(args.plan.read_text())
    if args.schedule:
        schedule=json.loads(args.schedule.read_text())
        if schedule.get('plan_sha256') != hashlib.sha256(args.plan.read_bytes()).hexdigest():
            raise ValueError('Frozen schedule is not bound to the supplied plan')
        assignments={row['instance_id']:row['policy_order'] for row in schedule['assignments']}
        task_ids=[task['instance_id'] for task in plan['tasks']]
        if set(assignments) != set(task_ids):
            raise ValueError('Frozen schedule task set differs from plan')
        plan={**plan, 'policy_order_by_task': assignments,
              'schedule_sha256': hashlib.sha256(args.schedule.read_bytes()).hexdigest()}
    if len(args.title)>50:
        raise ValueError('Kaggle title limit is 50 characters')
    assets={}
    for folder in ['architecture','submission']:
        for path in sorted((ROOT/folder).rglob('*')):
            if path.is_file() and '__pycache__' not in path.parts and path.suffix in {'.py','.md','.yaml','.json'}:
                assets[str(path.relative_to(ROOT))]=path.read_text()
    for name in ['scripts/build_submission.py','scripts/build_architecture.py','scripts/pilot_results.py','scripts/sandbox_checks.py','scripts/preflight_submission.py','configs/architecture_v1.json']:
        assets[name]=(ROOT/name).read_text()
    if 'official_prompt' in plan['policies']:
        name='data/official/sample_submission/prompts/system.md'
        assets[name]=(ROOT/name).read_text()
    assets['configs/pilot.json']=json.dumps(plan,indent=2)+'\n'
    staging='import os, json\nfrom pathlib import Path\nASSETS = '+repr(assets)+'\n'
    staging+="for name, source in ASSETS.items():\n    path=Path('/kaggle/working/bear_project')/name\n    path.parent.mkdir(parents=True,exist_ok=True)\n    path.write_text(source)\n"
    runner='kaggle/run_verification.py' if args.controls else 'kaggle/run_architecture_preflight.py' if args.preflight else 'kaggle/run_architecture.py'
    child=staging+(ROOT/'kaggle/configure_offline.py').read_text()+'\n'+(ROOT/runner).read_text()
    source='CHILD_SOURCE = '+repr(child)+'\n'+(ROOT/'kaggle/bootstrap_runtime.py').read_text()
    compile(source,'experiment.py','exec')
    metadata=json.loads((ROOT/'kaggle/pilot/kernel-metadata.json').read_text())
    metadata.update(id='colinwangasia/'+args.slug,title=args.title,code_file='experiment.py',enable_gpu=not (args.controls or args.preflight))
    if args.controls or args.preflight:
        metadata['model_sources']=[]
        metadata.pop('machine_shape',None)
    else:
        metadata['machine_shape']='NvidiaL4'
        metadata['model_sources']=['google/gemma-4/Other/'+plan['model']+'/2']
    args.directory.mkdir(parents=True)
    (args.directory/'experiment.py').write_text(source)
    (args.directory/'kernel-metadata.json').write_text(json.dumps(metadata,indent=2)+'\n')
    record={'plan':plan,'plan_sha256':hashlib.sha256(args.plan.read_bytes()).hexdigest(),
            'assets':{name:hashlib.sha256(value.encode()).hexdigest() for name,value in assets.items()},
            'runner_sha256':hashlib.sha256(child.encode()).hexdigest(),'script_sha256':hashlib.sha256(source.encode()).hexdigest(),
            'kernel':metadata['id'],'private':True}
    (args.directory/'asset_hashes.json').write_text(json.dumps(record,indent=2)+'\n')
    print(json.dumps({'directory':str(args.directory),'kernel':metadata['id'],'trials':len(plan['tasks'])*len(plan['policies']),'script_sha256':record['script_sha256']}))


if __name__=='__main__':
    main()
