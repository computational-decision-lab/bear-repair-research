#!/usr/bin/env python3
"""Merge hash-linked test controls only when their runtime identity is shared."""
import argparse
import hashlib
import json
from pathlib import Path


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('inputs',nargs='+',type=Path)
    parser.add_argument('--output',required=True,type=Path)
    args=parser.parse_args()
    reports=[json.loads(p.read_text()) for p in args.inputs]
    identities={r['environment_sha256'] for r in reports}
    if len(identities)!=1 or not next(iter(identities)):
        raise ValueError('Qualification environments differ or lack provenance')
    tasks={};sources=[]
    for path,report in zip(args.inputs,reports):
        source={'path':str(path),'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),
                'kernel':report.get('kernel'),'version':report.get('version')}
        sources.append(source)
        for instance,record in report['tasks'].items():
            if instance in tasks and tasks[instance]!=record:
                raise ValueError('Conflicting qualification records for '+instance)
            tasks[instance]=record
    merged={'environment_sha256':next(iter(identities)),'tasks':tasks,'sources':sources,
            'note':'Availability/validity controls only, never model repair outcomes. Preserve ineligible tasks and their reasons.'}
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(merged,indent=2)+'\n')
    print(json.dumps({'eligible':sum(r['eligible'] for r in tasks.values()),'total':len(tasks),'source_groups':len(sources)}))


if __name__=='__main__':
    main()
