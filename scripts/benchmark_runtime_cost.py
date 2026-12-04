#!/usr/bin/env python3
"""Measure source-snapshot/search overhead on an allowed repository snapshot.

This is a CPU mechanism benchmark, not a Gemma repair or Kaggle time result.
Only Python source is read; Git metadata and task labels are never extracted.
"""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import platform
import statistics
import tarfile
import tempfile
import time

ROOT=Path(__file__).resolve().parents[1]


def load(path,name):
    spec=importlib.util.spec_from_file_location(name,path)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    return module


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('snapshot',type=Path)
    parser.add_argument('--query',required=True)
    parser.add_argument('--output',required=True,type=Path)
    args=parser.parse_args()
    versions={name:load(ROOT/'architecture'/filename,'runtime_'+name) for name,filename in [('v1','runtime.py'),('v2','runtime_v2.py')]}
    report={'snapshot_sha256':hashlib.sha256(args.snapshot.read_bytes()).hexdigest(),
            'platform':platform.platform(),'processor':platform.processor(),'python':platform.python_version(),
            'scope':'Local CPU snapshot/hash/search cost only; no model, label-based selection, patch generation or verification.',
            'versions':{}}
    with tempfile.TemporaryDirectory(prefix='bear_cost_') as directory:
        root=Path(directory)
        with tarfile.open(args.snapshot) as archive:
            for member in archive:
                path=Path(member.name)
                if not member.isfile() or path.suffix!='.py' or '.git' in path.parts or '..' in path.parts or path.is_absolute():
                    continue
                target=root/path
                target.parent.mkdir(parents=True,exist_ok=True)
                target.write_bytes(archive.extractfile(member).read())
        files=list(root.rglob('*.py'))
        report['python_files']=len(files)
        report['python_source_bytes']=sum(p.stat().st_size for p in files)
        for name,module in versions.items():
            costs=[]
            for _ in range(5):
                tick=time.perf_counter()
                fingerprint=module.fingerprint(module.source_snapshot(root))
                costs.append(time.perf_counter()-tick)
            tick=time.perf_counter()
            found=module.search(root,args.query,limit=6,ast_view=True)
            report['versions'][name]={'source_fingerprint':fingerprint,'snapshot_and_fingerprint_seconds':costs,
                                      'median_seconds':statistics.median(costs),'ast_search_seconds':time.perf_counter()-tick,
                                      'returned_locations':len(found)}
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report,indent=2))


if __name__=='__main__':
    main()
