#!/usr/bin/env python3
"""Summarize all registered architecture attempts without pooling their scores."""
import argparse
import hashlib
import json
from pathlib import Path
import time

ROOT=Path(__file__).resolve().parents[1]
ATTEMPTS=[
    ('development_v1','kaggle/architecture_development','data/architecture_development_v2','development_analysis.json','COMPLETE'),
    ('protocol_smoke_v2','kaggle/architecture_v2_smoke','data/architecture_v2_smoke','smoke_v2_analysis.json','COMPLETE'),
    ('native_v2','kaggle/architecture_v2_native','data/architecture_v2_native','native_v2_analysis.json','COMPLETE'),
    ('protocol_smoke_v3','kaggle/architecture_v3_smoke','data/architecture_v3_smoke','smoke_v3_analysis.json','COMPLETE'),
    ('feedback_v3','kaggle/architecture_v3_feedback','data/architecture_v3_feedback',None,'INFRASTRUCTURE_FAILURE_BEFORE_INFERENCE'),
    ('guarded_v4','kaggle/architecture_v4_guarded','data/architecture_v4_guarded','guarded_v4_analysis.json','RUNNING_AT_REGISTRATION'),
    ('capacity_12b_v1','kaggle/architecture_12b_v1','data/architecture_12b_v1','development_12b_v1_analysis.json','RUNNING_AT_REGISTRATION'),
    ('sequential_v1','kaggle/architecture_sequential_v1','data/architecture_sequential_v1','sequential_v1_analysis_v2.json','STAGED_NOT_LAUNCHED'),
    ('sequential_12b_v1','kaggle/architecture_12b_sequential_v1','data/architecture_12b_sequential_v1','sequential_12b_v1_analysis.json','STAGED_NOT_LAUNCHED'),
    ('primed_guarded_v1','kaggle/architecture_primed_v1','data/architecture_primed_v1','primed_v1_analysis.json','CONDITIONALLY_REGISTERED_NOT_LAUNCHED'),
    ('source_bound_witness_v1','kaggle/architecture_witness_v1','data/architecture_witness_v1',None,'SUPERSEDED_BEFORE_INFERENCE_SCHEDULING_ONLY'),
    ('source_bound_witness_v2','kaggle/architecture_witness_v2','data/architecture_witness_v2','witness_v2_analysis.json','STAGED_NOT_LAUNCHED'),
    ('source_bound_witness_fast_v1','kaggle/architecture_witness_fast_v1','data/architecture_witness_fast_v1',None,'SUPERSEDED_BEFORE_INFERENCE_BYTECODE_CORRECTION'),
    ('source_bound_witness_fast_v2','kaggle/architecture_witness_fast_v2','data/architecture_witness_fast_v2',None,'SUPERSEDED_BEFORE_INFERENCE_EXCEPTION_ORIGIN_CORRECTION'),
    ('source_bound_witness_fast_v3','kaggle/architecture_witness_fast_v3','data/architecture_witness_fast_v3','witness_fast_v3_analysis.json','CONDITIONAL_ON_NO_ELIGIBLE_COMPLETE_POOL'),
    ('reserved23_shard0','kaggle/architecture_reserved23_v1_shard0','data/architecture_reserved23_v1_shard0',None,'FROZEN_PRIMARY_SHARD_AWAITING_ALL_COHORT_RESULTS'),
    ('reserved23_shard1','kaggle/architecture_reserved23_v1_shard1','data/architecture_reserved23_v1_shard1',None,'FROZEN_PRIMARY_SHARD_AWAITING_ALL_COHORT_RESULTS'),
    ('assertion_contract_development_v1','kaggle/assertion_contract_development_v1','data/assertion_contract_development_v1','assertion_contract_development_v1_analysis.json','QUEUED_AFTER_PRIMARY_SLOT_NO_RESULTS_YET'),
    ('budget_factorial_v1','kaggle/budget_factorial_v1','data/budget_factorial_v1','budget_factorial_v1_analysis.json','QUEUED_AFTER_BOTH_PRIMARY_TERMINAL_NO_RESULTS_YET'),
]


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    if args.output.exists():
        raise FileExistsError('Preserve previous search ledgers')
    launches=[]
    launch_paths = list((ROOT/'results/architecture_v1').glob('*launch.json'))
    launch_paths += list((ROOT/'results/evidence_contract_v1').glob('*launch.json'))
    for path in sorted(launch_paths):
        value=json.loads(path.read_text())
        launches.append((path,value))
    records=[]
    for name,stage,data,analysis,default in ATTEMPTS:
        asset_path=ROOT/stage/'asset_hashes.json'
        if not asset_path.exists():
            raise FileNotFoundError(asset_path)
        assets=json.loads(asset_path.read_text())
        plan=assets.get('plan')
        if plan is None:
            manifest=json.loads((ROOT/data/'run_manifest.json').read_text())
            plan=manifest['plan']
        row={'name':name,'asset_record':str(asset_path.relative_to(ROOT)),
             'asset_record_sha256':hashlib.sha256(asset_path.read_bytes()).hexdigest(),
             'script_sha256':assets['script_sha256'],'model':plan['model'],
             'per_task_seconds':plan['per_task_seconds'],'policies':plan['policies'],
             'assigned_trials':len(plan['tasks'])*len(plan['policies']),
             'task_ids':[t['instance_id'] for t in plan['tasks']],
             'status':default,'counts':None,'review_complete':False}
        matching=[(path,launch) for path,launch in launches
                  if launch.get('script_sha256')==assets['script_sha256']
                  and launch.get('response',{}).get('versionNumber')
                  and not launch.get('response',{}).get('error')]
        if matching:
            path,launch=matching[-1]
            row.update(status='LAUNCHED_AWAITING_REVIEWED_ANALYSIS',
                       launch_record=str(path.relative_to(ROOT)),
                       launched_utc=launch.get('created_utc'),
                       actual_kernel=launch['response'].get('ref'),
                       kernel_version=launch['response']['versionNumber'])
        result_path=ROOT/'results/architecture_v1'/analysis if analysis else None
        if result_path and result_path.exists():
            result=json.loads(result_path.read_text())
            row.update(status='COMPLETE_REVIEWED' if result['review_complete'] else 'COMPLETE_REVIEW_PENDING',
                       counts={p:dict(accepted=v['outcomes'].get('accepted',0),
                                     assigned=sum(v['outcomes'].values()),
                                     empty_patches=v['empty_patches'],outcomes=v['outcomes'])
                               for p,v in result['aggregates'].items()},
                       review_complete=result['review_complete'],analysis=str(result_path.relative_to(ROOT)),
                       analysis_sha256=hashlib.sha256(result_path.read_bytes()).hexdigest())
        if name=='feedback_v3':
            row['model_calls']=0
            row['failure_record']='results/architecture_v1/feedback_v3_bootstrap_failure.json'
        records.append(row)
    sequential_path=ROOT/'results/architecture_v1/sequential_selection_v1.json'
    if sequential_path.exists():
        sequential=json.loads(sequential_path.read_text())
        if sequential.get('selected'):
            for row in records:
                if row['name']=='primed_guarded_v1' and not row.get('launch_record'):
                    row['status']='CONDITION_NOT_MET_SEQUENTIAL_CANDIDATE_ELIGIBLE'
    infra=[p for p in sorted((ROOT/'results/architecture_v1').glob('*.json'))
           if 'launch' in p.stem or 'failure' in p.stem]
    proofs=[p for p in sorted((ROOT/'results/architecture_v1').glob('*.json'))
            if any(word in p.stem for word in ['verified','identity','selection','amendment','public_qualification_summary'])]
    result={'created_utc':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),'attempts':records,
            'launch_and_infrastructure_records':{str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in infra},
            'verification_and_selection_records':{str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in proofs},
            'interpretation':'Development architecture search. Retain every attempted policy; do not pool different budgets or repeated development tasks into a repair estimate. Launch states come from hash-matched launch responses, not live API status. A positive development margin is exploratory and does not establish new-task repair advantage. Original pilot remains separate.'}
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps([{k:r[k] for k in ['name','model','per_task_seconds','assigned_trials','status','counts']} for r in records],indent=2))


if __name__=='__main__':
    main()
