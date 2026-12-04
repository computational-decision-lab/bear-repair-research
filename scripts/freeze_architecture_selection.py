#!/usr/bin/env python3
"""Freeze the development winner, stronger controls, and qualified new tasks."""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
import time
import tempfile
from build_architecture import build

ROOT=Path(__file__).resolve().parents[1]


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('development_analysis',type=Path)
    parser.add_argument('development_manifest',type=Path)
    parser.add_argument('--replacement-qualification',type=Path,required=True)
    parser.add_argument('--output',type=Path,default=ROOT/'configs/architecture_selection_v1.json')
    args=parser.parse_args()
    if args.output.exists():
        raise FileExistsError('Preserve the earlier selection and version any revision')
    analysis=json.loads(args.development_analysis.read_text())
    if not analysis['review_complete']:
        raise ValueError('Review every development trace and patch before selection')
    manifest=json.loads(args.development_manifest.read_text())
    protocol=json.loads((ROOT/'configs/architecture_v1.json').read_text())
    scored=analysis['rows']
    def ranking(policy):
        rows=[r for r in scored if r['policy']==policy]
        if len(rows)!=len(protocol['development_tasks']) or any(r['status'] not in {'accepted','rejected','agent_no_patch'} for r in rows):
            raise ValueError('Resolve infrastructure and verification uncertainties before selecting a winner')
        return (sum(r['status']=='accepted' for r in rows),-sum(not r['patch_chars'] for r in rows),
                -sum(r.get('last_recorded_agent_elapsed_seconds') or 0 for r in rows))
    rankings={p:ranking(p) for p in protocol['development_candidates']}
    candidate=max(['concise','transaction','active'],key=lambda p:rankings[p])
    if rankings[candidate][0] <= rankings['fixed'][0]:
        raise ValueError('No development PASS advantage. Iterate on development and keep the heldout unobserved.')
    strongest_native=max(['fixed','concise'],key=lambda p:rankings[p]) if candidate!='concise' else 'fixed'
    if candidate!='concise' and rankings[candidate][0] <= rankings[strongest_native][0]:
        candidate='concise';strongest_native='fixed'
    comparisons=['fixed']
    if candidate in {'transaction','active'}:
        comparisons.append('concise')
    if candidate=='active':
        comparisons.append('transaction')
    comparisons.append(candidate)
    # Independent official-prompt control was added before observing any new
    # architecture outcome. Its model/sampling match the study, without the
    # starter's optional analyzer or adapter.
    comparisons.insert(1,'official_prompt')
    primary=json.loads((ROOT/'results/architecture_v1/heldout_qualification.json').read_text())
    replacement=json.loads(args.replacement_qualification.read_text())
    if primary['environment_sha256']!=replacement['environment_sha256'] or primary['environment_sha256']!=analysis['environment_sha256']:
        raise ValueError('Qualification and inference environments must match')
    alternatives=json.loads((ROOT/'configs/architecture_replacements_v1.json').read_text())['tasks']
    tasks=[];exclusions=[]
    used=set()
    for task in protocol['heldout_tasks']:
        if primary['tasks'][task['instance_id']]['eligible']:
            tasks.append(task);used.add(task['instance_id'])
            continue
        exclusions.append({'instance_id':task['instance_id'],'reason':primary['tasks'][task['instance_id']]['reason']})
        options=[t for t in alternatives if t['repo']==task['repo'] and t['instance_id'] not in used
                 and replacement['tasks'].get(t['instance_id'],{}).get('eligible')]
        if not options:
            raise ValueError('No qualified replacement in the frozen order for '+task['instance_id'])
        tasks.append(options[0]);used.add(options[0]['instance_id'])
    expected={p:manifest['built_agent_hashes'][p] for p in comparisons if p!='official_prompt'}
    with tempfile.TemporaryDirectory(prefix='bear_official_freeze_') as temporary:
        destination=Path(temporary)/'official_prompt'
        build('official_prompt',destination)
        expected['official_prompt']={str(p.relative_to(destination)):hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(destination.rglob('*')) if p.is_file()}
    record={'created_utc':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),'candidate':candidate,
            'policies':comparisons,'primary_contrast':{'candidate':candidate,'control':strongest_native},
            'development_ranking':rankings,'tasks':tasks,'qualification_exclusions':exclusions,
            'environment_sha256':analysis['environment_sha256'],
            'expected_built_agent_hashes':expected,
            'development_analysis_sha256':hashlib.sha256(args.development_analysis.read_bytes()).hexdigest(),
            'development_manifest_sha256':hashlib.sha256(args.development_manifest.read_bytes()).hexdigest(),
            'primary_qualification_sha256':hashlib.sha256((ROOT/'results/architecture_v1/heldout_qualification.json').read_bytes()).hexdigest(),
            'replacement_qualification_sha256':hashlib.sha256(args.replacement_qualification.read_bytes()).hexdigest(),
            'interpretation':'New-task evaluation after development search. Report all comparison groups, uncertainty and resource usage. Do not tune the frozen method on these outcomes.'}
    args.output.write_text(json.dumps(record,indent=2)+'\n')
    print(json.dumps({'candidate':candidate,'policies':comparisons,'primary_contrast':record['primary_contrast'],'task_count':len(tasks)},indent=2))


if __name__=='__main__':
    main()
