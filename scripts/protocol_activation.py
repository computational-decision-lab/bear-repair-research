#!/usr/bin/env python3
"""Count executed operations and protocol failures from official ATIF traces.

All assigned runs remain in repair denominators. Activation is a diagnostic,
not a filter for selecting compliant trajectories after observing treatment.
"""
from __future__ import annotations
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys

from analyze_architecture import runtime_events


def inspect(directory):
    records=[]
    manifest=json.loads((directory/'run_manifest.json').read_text())
    for path in sorted((directory/'results').glob('*/traces/trace_*.json')):
        trace=json.loads(path.read_text())
        calls=[c for s in trace['steps'] for c in s.get('tool_calls',[])]
        expected=set(manifest['compilation'][path.parents[1].name]['tool_names'])
        unknown=Counter(c['function_name'] for c in calls if c['function_name'] not in expected)
        errors=Counter()
        if unknown:
            errors['UNKNOWN_TOOL_NAME']=sum(unknown.values())
        for step in trace['steps']:
            observation=step.get('observation') or {}
            value=observation.get('content')
            if isinstance(value,str):
                try:
                    value=json.loads(value)
                except ValueError:
                    continue
            if isinstance(value,dict) and value.get('error_code'):
                errors[value['error_code']]+=1
        events=runtime_events(trace)
        row={'policy':path.parents[1].name,'instance_id':path.stem.removeprefix('trace_'),
             'trace_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),
             'calls':dict(Counter(c['function_name'] for c in calls)),
             'protocol_errors':dict(errors),'unavailable_tool_names':dict(unknown),'runtime_operations':len(events),
             'runtime_reads':sum(e['operation']=='read' for e in events),
             'runtime_changed_edits':sum(e.get('changed') is True for e in events),
             'runtime_tests':sum(e['operation']=='test' for e in events),
             'runtime_reviews':sum(e['operation']=='review' for e in events)}
        records.append(row)
    totals={}
    for policy in sorted({r['policy'] for r in records}):
        selected=[r for r in records if r['policy']==policy]
        counts=Counter()
        for row in selected:
            counts.update(row['protocol_errors'])
        totals[policy]={'runs':len(selected),'protocol_errors':dict(counts),
                        **{key:sum(r[key] for r in selected) for key in ['runtime_operations','runtime_reads','runtime_changed_edits','runtime_tests','runtime_reviews']}}
    return {'records':records,'totals':totals,
            'interpretation':'Executed operation counts are diagnostic. Do not drop non-adherent runs or equate syntax-valid edits with successful repairs.'}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory',type=Path)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    result=inspect(args.directory)
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result['totals'],indent=2))


if __name__=='__main__':
    main()
