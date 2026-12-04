#!/usr/bin/env python3
"""A bounded review aid; preserves raw patches and foregrounds execution faults.

This never creates a completed review decision or infers behavioral validity.
Inspect full referenced records where a field is truncated or ambiguous.
"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re

from workflow_activation import joined_calls, decoded


def clipped(text, limit):
    text = str(text or '')
    return text if len(text)<=limit else text[:limit//2]+'\n[REVIEW FULL RAW FIELD; CLIPPED]\n'+text[-limit//2:]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory',type=Path)
    parser.add_argument('--policy')
    parser.add_argument('--task')
    parser.add_argument('--command-limit',type=int,default=4000)
    args = parser.parse_args()
    for path in sorted((args.directory/'per_run').glob('*/*.json')):
        if args.policy and path.parent.name!=args.policy or args.task and path.stem!=args.task:
            continue
        raw = json.loads(path.read_text())
        trace_path = args.directory/'results'/path.parent.name/'traces'/('trace_'+path.stem+'.json')
        calls, unmatched = joined_calls(json.loads(trace_path.read_text()))
        print(json.dumps({'instance_id':path.stem,'policy':path.parent.name,
            'resolved':raw.get('resolved'),'error':raw.get('error_message'),
            'raw_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),
            'tool_counts':dict(Counter(c['function_name'] for c in calls)),
            'unmatched_observations':unmatched,'source_patch':raw.get('agent_patch')},ensure_ascii=False))
        out = raw.get('test_output') or ''
        summary = out.rfind('short test summary')
        print('EXTERNAL',clipped(out[summary:] if summary>=0 else out,1800))
        for call in calls:
            name = call['function_name']
            if name not in {'run_command','run_skill_script','edit_file','write_file','submit_patch'}:
                continue
            observation = decoded(call['observation'])
            observation = observation if isinstance(observation,dict) else {'raw':call['observation']}
            details = observation.get('details') or {}
            arguments = call.get('arguments') or {}
            if name in {'edit_file','write_file'}:
                arguments = {k:v for k,v in arguments.items() if k not in {'old_string','new_string','content'}}
            stderr = str(observation.get('stderr',details.get('stderr','')))
            errors = [line for line in stderr.splitlines() if re.search(
                r'/bin/(?:ba)?sh:|SyntaxError|IndentationError|ImportError|ModuleNotFoundError|AssertionError|Traceback|command not found|No such file',line)]
            stdout = str(observation.get('stdout',details.get('stdout','')))
            helper = decoded(stdout)
            if isinstance(helper,dict) and ('witness_sha256' in helper or 'helper_version' in helper):
                helper = {k:helper.get(k) for k in ['helper_version','status','witness_sha256','source_stable_during_check','seconds','next','current','baseline']}
            else:
                helper = None
            print(json.dumps({'step':call['step_id'],'author':call['author'],'name':name,
                'arguments':clipped(json.dumps(arguments,ensure_ascii=False),args.command_limit),
                'status':observation.get('status'),'exit_code':observation.get('exit_code',details.get('exit_code')),
                'error_type':observation.get('error_type'),'error_message':clipped(observation.get('error_message'),600),
                'execution_error_lines':errors,'stderr_nonempty':bool(stderr),
                'stdout_tail':stdout[-600:],'helper':clipped(json.dumps(helper,ensure_ascii=False),6000) if helper else None,
                'submission_patch_size':observation.get('patch_size')},ensure_ascii=False))


if __name__=='__main__':
    main()
