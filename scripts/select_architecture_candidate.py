#!/usr/bin/env python3
"""Gate new-task evaluation on a reviewed, equal-budget development advantage."""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
import time

ROOT=Path(__file__).resolve().parents[1]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('analysis',type=Path)
    parser.add_argument('manifest',type=Path)
    parser.add_argument('--candidate',required=True)
    parser.add_argument('--controls',nargs='+',default=['fixed','official_prompt'])
    parser.add_argument('--qualification',type=Path,default=ROOT/'results/architecture_v1/all_qualifications.json')
    parser.add_argument('--extension-plan',type=Path,help='Preselected additional new-task IDs, all qualified before inference')
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    if args.output.exists():
        raise FileExistsError('Do not overwrite an earlier candidate freeze')
    analysis=json.loads(args.analysis.read_text())
    manifest=json.loads(args.manifest.read_text())
    qualification=json.loads(args.qualification.read_text())
    original=json.loads((ROOT/'configs/architecture_v1.json').read_text())
    if not analysis['review_complete'] or manifest['plan']['per_task_seconds']!=240:
        raise ValueError('Require a completely reviewed 240-second development comparison')
    if analysis['environment_sha256']!=qualification['environment_sha256']:
        raise ValueError('Inference/qualification environment mismatch')
    policies=list(dict.fromkeys([*args.controls,args.candidate]))
    ranking={}
    task_ids={t['instance_id'] for t in original['development_tasks']}
    for policy in policies:
        rows=[r for r in analysis['rows'] if r['policy']==policy]
        if len(rows)!=len(task_ids) or {r['instance_id'] for r in rows}!=task_ids:
            raise ValueError('Every control and candidate must run all six development issues')
        if any(r['status'] not in {'accepted','rejected','agent_no_patch'} for r in rows):
            raise ValueError('Resolve infrastructure/verification uncertainties before selection')
        ranking[policy]=sum(r['status']=='accepted' for r in rows)
    if ranking[args.candidate]<=max(ranking[c] for c in args.controls):
        raise ValueError('No development PASS advantage over every strong control. Continue development; keep the holdout unused.')
    alternatives=json.loads((ROOT/'configs/architecture_replacements_v1.json').read_text())['tasks']
    tasks=[];used=set();exclusions=[]
    for task in original['heldout_tasks']:
        if qualification['tasks'][task['instance_id']]['eligible']:
            selected=task
        else:
            exclusions.append({'instance_id':task['instance_id'],'reason':qualification['tasks'][task['instance_id']]['reason']})
            options=[t for t in alternatives if t['repo']==task['repo'] and t['instance_id'] not in used and qualification['tasks'].get(t['instance_id'],{}).get('eligible')]
            if not options:
                raise ValueError('No replacement in pre-inference frozen order')
            selected=options[0]
        tasks.append(selected);used.add(selected['instance_id'])
    if len(used)!=12:
        raise ValueError('Need twelve distinct qualified evaluation issues')
    original_task_ids=[t['instance_id'] for t in tasks]
    extension_task_ids=[]
    if args.extension_plan:
        extension=json.loads(args.extension_plan.read_text())
        if any(t['instance_id'] not in qualification['tasks'] for t in extension['tasks']):
            raise ValueError('Complete all preselected extension controls before freezing expanded evaluation')
        for repo in sorted({t['repo'] for t in extension['tasks']}):
            eligible=[t for t in extension['tasks'] if t['repo']==repo and qualification['tasks'][t['instance_id']]['eligible']]
            for task in eligible[:4]:
                if task['instance_id'] in used:
                    raise ValueError('Extension overlaps earlier new-task issues')
                tasks.append(task);used.add(task['instance_id']);extension_task_ids.append(task['instance_id'])
    strongest=max(args.controls,key=lambda p:(ranking[p],p=='official_prompt'))
    freeze={'created_utc':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),'candidate':args.candidate,
            'policies':policies,'tasks':tasks,'qualification_exclusions':exclusions,
            'primary_contrast':{'candidate':args.candidate,'control':strongest},
            'development_pass_counts':ranking,'environment_sha256':qualification['environment_sha256'],
            'expected_built_agent_hashes':{p:manifest['built_agent_hashes'][p] for p in policies},
            'analysis_sha256':sha(args.analysis),'manifest_sha256':sha(args.manifest),'qualification_sha256':sha(args.qualification),
            'task_groups':{'original_new_tasks':original_task_ids,'extension_new_tasks':extension_task_ids},
            'extension_plan_sha256':sha(args.extension_plan) if args.extension_plan else None,
            'interpretation':'Exploratory architecture selection, followed by frozen new-task evaluation. Report every attempted design and uncertainty. Never tune this frozen candidate against these outcomes.'}
    plan={k:manifest['plan'][k] for k in ['model','seed','per_task_seconds','max_tool_calls']}
    plan.update(stage='frozen_architecture_new_task_evaluation',tasks=tasks,policies=policies,frozen_selection=freeze)
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(plan,indent=2)+'\n')
    print(json.dumps({'candidate':args.candidate,'primary_contrast':freeze['primary_contrast'],'development':ranking,'heldout_issues':len(tasks)},indent=2))


if __name__=='__main__':
    main()
