#!/usr/bin/env python3
"""Analyze all architecture candidates, retaining qualification and audit gaps."""
from __future__ import annotations
import argparse
from collections import Counter
import hashlib
import json
from itertools import combinations
from pathlib import Path
import sys

from analyze_pilot import analyze
from pilot_results import classify
from review_pilot import patch_paths, review_trace


def parsed(value):
    if isinstance(value,str):
        try:
            return json.loads(value)
        except (ValueError,TypeError):
            return None
    return value


def runtime_output(observation):
    data=parsed(observation)
    if not isinstance(data,dict):
        return None
    if isinstance(data.get('execution'),dict) and data['execution'].get('operation'):
        return data
    for key in ['stdout','content','result','details']:
        if key in data:
            found=runtime_output(data[key])
            if found:
                return found
    return None


def runtime_events(trace):
    pending=[]
    events=[]
    for step in trace['steps']:
        for call in step.get('tool_calls',[]):
            if call['function_name']=='run_skill_script' or (
                call['function_name']=='run_command' and 'bear_runtime.py' in str(call.get('arguments',{}).get('command',''))):
                pending.append(call)
        obs=step.get('observation')
        if not obs:
            continue
        name=(obs.get('extra') or {}).get('tool_name')
        choices=[c for c in pending if c.get('tool_call_id')==obs.get('tool_call_id')]
        if not choices and len(pending)==1 and name in {'run_skill_script','run_command'}:
            choices=pending[:]
        if len(choices)!=1:
            continue
        call=choices[0]
        pending.remove(call)
        output=runtime_output(obs.get('content'))
        if output:
            events.append({'step_id':step['step_id'],'operation':output['execution']['operation'],
                           'active':output['execution']['active'],'status':output['status'],
                           'seconds':output['execution']['seconds'],
                           'changed':output.get('changed'),'test_status':output.get('exit_code'),
                           'has_feedback_evidence':bool(output.get('feedback_evidence')),
                           'review_nonempty':output.get('nonempty_patch'),
                           'review_test_current':output.get('test_is_current')})
    return events


def repository_sensitivity(pairs, task_repositories):
    def describe(selected):
        n=len(selected)
        return {'pairs':n,'control_accepted':sum(p['fixed'] for p in selected),
                'candidate_accepted':sum(p['bear'] for p in selected),
                'difference_candidate_minus_control':sum(int(p['bear'])-int(p['fixed']) for p in selected)/n if n else None}
    repos=sorted({task_repositories[p['instance_id']] for p in pairs})
    return {'by_repository':{repo:describe([p for p in pairs if task_repositories[p['instance_id']]==repo]) for repo in repos},
            'leave_one_repository_out':{repo:describe([p for p in pairs if task_repositories[p['instance_id']]!=repo]) for repo in repos},
            'limitation':'Shared repository histories can induce dependence. Issue-level paired bootstrap/McNemar results are exploratory; three repositories cannot establish broad cross-repository generalization.'}


def interval_caution(comparison):
    if not comparison:
        return 'No complete qualified pairs; no comparison is available.'
    interval=comparison['exploratory_paired_bootstrap_95_percentile']
    if interval[0]==interval[1]:
        return 'The empirical paired bootstrap is degenerate because the observed paired differences are constant. Its zero width does not establish population equivalence, certainty or zero uncertainty. Task/repository coverage and exact discordance counts remain necessary.'
    return 'An issue-resampled percentile interval is exploratory after architecture search and may understate uncertainty from shared repository histories. Retain all variants and report exact discordance counts; a positive development interval does not replace frozen new-task evaluation.'


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory',type=Path)
    parser.add_argument('--qualification',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--decisions',type=Path)
    args=parser.parse_args()
    manifest=json.loads((args.directory/'run_manifest.json').read_text())
    plan=manifest['plan']
    qualification=json.loads(args.qualification.read_text())
    decisions=json.loads(args.decisions.read_text()) if args.decisions else {'records':[]}
    decision_map={(r['instance_id'],r['policy']):r for r in decisions['records']}
    if len(decision_map)!=len(decisions['records']):
        raise ValueError('Duplicate manual-review decisions')
    rows=[]
    details=[]
    for task in plan['tasks']:
        for policy in plan['policies']:
            raw_path=args.directory/'per_run'/policy/(task['instance_id']+'.json')
            trace_path=args.directory/'results'/policy/'traces'/('trace_'+task['instance_id']+'.json')
            if not raw_path.exists() or not trace_path.exists():
                details.append({'instance_id':task['instance_id'],'policy':policy,'missing':True})
                continue
            raw=json.loads(raw_path.read_text())
            trace=json.loads(trace_path.read_text())
            screen=review_trace(trace)
            status=automatic=classify(raw)
            sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
            decision=decision_map.get((task['instance_id'],policy))
            if decision:
                if decision.get('review_complete') is not True:
                    raise ValueError('Manual review must be explicitly complete')
                if decision.get('raw_result_sha256')!=sha(raw_path) or decision.get('trace_sha256')!=sha(trace_path) or not decision.get('reason'):
                    raise ValueError('Manual review must be bound to the observed result and trace')
                status=decision['status']
            patch=raw.get('agent_patch') or ''
            if status=='accepted' and (automatic!='accepted' or not patch.strip()):
                raise ValueError('Cannot count a repaired task without a verified nonempty patch')
            row={k:raw.get(k) for k in ['instance_id','policy','environment_sha256','tool_calls','duration_seconds','external_wall_seconds','total_llm_calls']}
            row.update(status=status,patch_chars=len(patch),resolved=status=='accepted',reviewed=bool(decision))
            timestamps=[(s.get('extra') or {}).get('elapsed_s') for s in trace['steps']]
            timestamps.extend((c.get('extra') or {}).get('elapsed_s') for s in trace['steps'] for c in s.get('tool_calls',[]))
            times=[t for t in timestamps if isinstance(t,(int,float))]
            row['last_recorded_agent_elapsed_seconds']=max(times) if times else None
            row['agent_phase_seconds_including_setup']=(raw.get('agent_phase_metrics') or {}).get('seconds_including_setup_and_cleanup')
            row['trace_tokens']=screen['final_metrics'].get('total_tokens')
            row['trace_workspace_operation_calls']=sum(count for name,count in screen['tool_name_counts'].items()
                                                       if name not in {'get_status','submit_patch','list_skills','load_skill','load_skill_resource'})
            row['within_40_observed_operation_calls']=row['trace_workspace_operation_calls'] <= 40
            events=runtime_events(trace)
            row['executed_runtime_operations']=len(events)
            details.append({'instance_id':task['instance_id'],'policy':policy,'raw_result_sha256':sha(raw_path),
                            'trace_sha256':sha(trace_path),'automatic_status':automatic,'status':status,
                            'patch_files':patch_paths(patch),'screen':screen,'runtime_events':events,'decision':decision})
            rows.append(row)
    comparisons={}
    stats_plan={'bootstrap':{'seed':20261112,'replicates':10000},
                'interpretation':'Exploratory development architecture selection; report all variants. A positive difference alone does not establish general or statistically supported advantage.'}
    for policy in plan['policies'] if 'fixed' in plan['policies'] else []:
        if policy=='fixed':
            continue
        recoded=[{**r,'policy':'bear' if r['policy']==policy else 'fixed'} for r in rows if r['policy'] in ['fixed',policy]]
        comparisons[policy]=analyze(recoded,stats_plan,qualification)
    pairwise={}
    repositories={t['instance_id']:t['repo'] for t in plan['tasks']}
    for control,candidate in combinations(plan['policies'],2):
        recoded=[{**r,'policy':'bear' if r['policy']==candidate else 'fixed'} for r in rows if r['policy'] in [control,candidate]]
        pairwise[candidate+' minus '+control]={'candidate':candidate,'control':control,
                                              'analysis':analyze(recoded,stats_plan,qualification)}
        pairwise[candidate+' minus '+control]['repository_sensitivity']=repository_sensitivity(
            pairwise[candidate+' minus '+control]['analysis']['valid_paired_tasks'],repositories)
    primary=plan.get('frozen_selection',{}).get('primary_contrast')
    aggregates={policy:{'outcomes':dict(Counter(r['status'] for r in rows if r['policy']==policy)),
                        'empty_patches':sum(not r['patch_chars'] for r in rows if r['policy']==policy),
                        'runtime_operations':sum(r['executed_runtime_operations'] for r in rows if r['policy']==policy)} for policy in plan['policies']}
    for policy in plan['policies']:
        selected=[r for r in rows if r['policy']==policy]
        times=[r['agent_phase_seconds_including_setup'] for r in selected]
        if times and all(isinstance(t,(int,float)) and t>0 for t in times):
            aggregates[policy]['total_observed_agent_seconds_including_setup']=sum(times)
            aggregates[policy]['accepted_per_observed_agent_hour']=3600*sum(r['resolved'] for r in selected)/sum(times)
    audit=[]
    request_path=args.directory/'model_request_audit.jsonl'
    if request_path.exists():
        audit=[json.loads(l) for l in request_path.read_text().splitlines() if l.strip()]
    result={'manifest_sha256':hashlib.sha256((args.directory/'run_manifest.json').read_bytes()).hexdigest(),
            'stage':plan['stage'],'environment_sha256':manifest['environment_sha256'],
            'aggregates':aggregates,'comparisons':comparisons,'pairwise':pairwise,'primary_contrast':primary,'rows':rows,'details':details,
            'request_audit':{'requests':len(audit),'by_policy':dict(Counter(r.get('policy') for r in audit)),
                             'observed_tool_schemas':{p:sorted({tuple(sorted(r['tool_names'])) for r in audit if r.get('policy')==p}) for p in plan['policies']}},
            'review_complete':all(r['reviewed'] for r in rows) and len(rows)==len(plan['tasks'])*len(plan['policies']),
            'warning':'Automated screening does not replace reviewing source patches, external tests and invoked arguments. Agent time is bounded by the last recorded trace event, not external evaluation duration. The configured native-tool cap does not debit all Skill operations in this harness version; report observed operation counts and any over-cap trials separately.'}
    result['interval_interpretation']={name:interval_caution(value['analysis']['repair_comparison'])
                                       for name,value in pairwise.items()}
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({'aggregates':aggregates,'review_complete':result['review_complete'],
                      'comparisons':{p:r['repair_comparison'] for p,r in comparisons.items()}},indent=2))


if __name__=='__main__':
    main()
