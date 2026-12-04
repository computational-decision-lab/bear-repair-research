#!/usr/bin/env python3
"""Print private patches and executed operations for a human review pass."""
import argparse
import json
from pathlib import Path


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory',type=Path)
    parser.add_argument('--task')
    parser.add_argument('--policy')
    parser.add_argument('--full-observations',action='store_true')
    args=parser.parse_args()
    for raw_path in sorted((args.directory/'per_run').glob('*/*.json')):
        if args.task and raw_path.stem!=args.task:
            continue
        if args.policy and raw_path.parent.name!=args.policy:
            continue
        raw=json.loads(raw_path.read_text())
        policy=raw_path.parent.name
        trace_path=args.directory/'results'/policy/'traces'/('trace_'+raw_path.stem+'.json')
        print(json.dumps({'task':raw_path.stem,'policy':policy,'resolved':raw.get('resolved'),
                          'test_exit_code':raw.get('test_exit_code'),'error':raw.get('error_message'),
                          'patch':raw.get('agent_patch'),'test_output_tail':(raw.get('test_output') or '')[-6000:]},ensure_ascii=False))
        if not trace_path.exists():
            print('TRACE MISSING');continue
        trace=json.loads(trace_path.read_text())
        for step in trace['steps']:
            if step.get('tool_calls'):
                print(json.dumps({'step':step['step_id'],'calls':step['tool_calls']},ensure_ascii=False))
            if step.get('observation'):
                obs=step['observation']
                content=str(obs.get('content') or '')
                print(json.dumps({'step':step['step_id'],'observation':content if args.full_observations else content[:2000]},ensure_ascii=False))
            if (step.get('extra') or {}).get('event_type')=='final':
                print(json.dumps({'step':step['step_id'],'final':step.get('message')},ensure_ascii=False))


if __name__=='__main__':
    main()
