#!/usr/bin/env python3
"""Sandbox-only repair operations with transactional edits and measured feedback.

This is an execution mechanism, not a learned repairability or PASS estimator.
The active variant adds source-version-aware repetition and evidence feedback.
"""
from __future__ import annotations
import argparse
import ast
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import tempfile
import time

SKIP = {'.git', '.venv', 'venv', '__pycache__', '.tox', 'node_modules', 'site-packages'}
PROTECTED = {'tests', 'test', 'conftest.py', 'pyproject.toml', 'pytest.ini', 'setup.py', 'setup.cfg', 'tox.ini'}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def workspace_root():
    materialized = Path(__file__).resolve().parents[1]
    for candidate in [Path(os.environ.get('BEAR_WORKSPACE', '/workspace')), Path(os.environ.get('PWD', '/nonexistent')), Path.cwd()]:
        if not candidate.is_dir() or candidate.resolve() == materialized:
            continue
        result = subprocess.run(['git', '-C', str(candidate), 'rev-parse', '--show-toplevel'], capture_output=True, text=True, timeout=5)
        if result.returncode == 0:
            return Path(result.stdout.strip()).resolve()
    raise ValueError('Workspace not found. Run only inside the repair sandbox.')


def path_in(root, name, editing=False):
    path = Path(name)
    if path.is_absolute():
        try:
            name = str(path.relative_to('/workspace'))
        except ValueError:
            raise ValueError('Use a path relative to the workspace')
    relative = Path(name)
    if '..' in relative.parts or '.git' in relative.parts:
        raise ValueError('Path traversal and .git access are not allowed')
    target = root / relative
    if not target.resolve().is_relative_to(root) or any(p.is_symlink() for p in [target, *target.parents] if p != root):
        raise ValueError('Path escapes the workspace or uses a symlink')
    if editing and (any(p in PROTECTED for p in relative.parts) or relative.name.startswith('test_') or relative.suffix != '.py'):
        raise ValueError('Only implementation Python files can be edited; tests and configuration are protected')
    return target


def source_files(root):
    for directory, dirs, files in os.walk(root):
        dirs[:] = sorted(d for d in dirs if d not in SKIP and not (Path(directory) / d).is_symlink())
        for filename in sorted(files):
            if filename.endswith('.py') and not filename.startswith('.adk_exec_'):
                p = Path(directory) / filename
                if not p.is_symlink():
                    yield p


def source_snapshot(root):
    return {str(p.relative_to(root)): p.read_bytes() for p in source_files(root)}


def fingerprint(snapshot):
    h = hashlib.sha256()
    for name, content in sorted(snapshot.items()):
        h.update(name.encode() + b'\0' + content + b'\0')
    return h.hexdigest()


def restore_snapshot(root, before):
    after = source_snapshot(root)
    for name, content in before.items():
        if after.get(name) != content:
            (root / name).write_bytes(content)
    for name in set(after) - set(before):
        # A read/test operation is not allowed to add source files. Move them to
        # the per-call recovery directory rather than deleting them.
        backup = Path(tempfile.mkdtemp(prefix='bear_rejected_')) / Path(name).name
        (root / name).replace(backup)


def tokens(query):
    words = re.findall(r'[A-Za-z_][A-Za-z_0-9]*', query)
    return {part.lower() for w in words for part in [w, *re.findall(r'[A-Z]?[a-z]+|[A-Z]+(?=[A-Z]|$)', w)] if len(part) >= 3}


def search(root, query, limit=8, ast_view=True):
    terms = tokens(query)
    records = []
    started = time.monotonic()
    for path in source_files(root):
        if time.monotonic() - started > 6:
            break
        if path.stat().st_size > 1024 * 1024:
            continue
        rel = str(path.relative_to(root))
        source = path.read_text(errors='replace')
        lines = source.splitlines()
        candidates = []
        if ast_view:
            try:
                tree = ast.parse(source)
                candidates = [(n.lineno, n.end_lineno or n.lineno, n.name, isinstance(n, ast.AsyncFunctionDef))
                              for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))]
            except (SyntaxError, ValueError):
                pass
        if not candidates:
            candidates = [(i+1, min(i+8, len(lines)), '', False) for i, line in enumerate(lines) if terms & tokens(line)]
        for start, end, symbol, async_def in candidates:
            excerpt = '\n'.join(lines[max(0,start-1):min(end,start+27)])
            score = 5*len(terms & tokens(symbol)) + 2*len(terms & tokens(rel)) + len(terms & tokens(excerpt))
            if 'tests' not in Path(rel).parts:
                score *= 1.2
            if score:
                records.append({'path': rel, 'symbol': symbol, 'start': start, 'end': end, 'async': async_def,
                                'score': score, 'excerpt': excerpt[:2200]})
    records.sort(key=lambda x: (-x['score'], x['path'], x['start']))
    return records[:limit]


def changed_paths(root):
    result = subprocess.run(['git', 'diff', 'HEAD', '--name-only'], cwd=root, capture_output=True, text=True, timeout=5)
    if result.returncode:
        raise ValueError('Cannot inspect the patch')
    extra = subprocess.run(['git', 'ls-files', '--others', '--exclude-standard'], cwd=root, capture_output=True, text=True, timeout=5)
    return sorted(set(result.stdout.splitlines()) | {p for p in extra.stdout.splitlines() if not Path(p).name.startswith('.adk_exec_') and '__pycache__' not in Path(p).parts})


def syntax_errors(root):
    errors = []
    for name in changed_paths(root):
        p = root / name
        if p.suffix == '.py' and p.is_file():
            try:
                ast.parse(p.read_text(), filename=name)
            except (SyntaxError, ValueError) as exc:
                errors.append({'path': name, 'error': str(exc)})
    return errors


def read(root, state, args):
    target = path_in(root, args.path)
    source = target.read_text()
    state.setdefault('read_versions', {})[str(target.relative_to(root))] = digest(source.encode())
    lines = source.splitlines()
    start = max(1, args.start or 1)
    end = min(len(lines), args.end if args.end is not None else start+159, start+239)
    return {'path': str(target.relative_to(root)), 'sha256': digest(source.encode()), 'total_lines': len(lines),
            'start': start, 'end': end,
            'request_truncated': bool(args.end and end < min(args.end,len(lines))),
            'next_start': end+1 if end < len(lines) else None,
            'view_note': 'Only the printed numbered range was returned, not the whole file. Read the actual target range before choosing splice bounds.',
            'content': '\n'.join(f'{i+1}: {lines[i]}' for i in range(start-1,end))}


class InvalidConditionError(ValueError):
    """A new literal tuple was introduced in a boolean condition."""


def condition_hazards(source):
    tree=ast.parse(source)
    records=[]
    def in_boolean_position(node):
        if isinstance(node,ast.Tuple) and node.elts:
            yield node
        elif isinstance(node,ast.BoolOp):
            for value in node.values:
                yield from in_boolean_position(value)
        elif isinstance(node,ast.UnaryOp) and isinstance(node.op,ast.Not):
            yield from in_boolean_position(node.operand)
    for node in ast.walk(tree):
        if isinstance(node,(ast.Assert,ast.If,ast.While)):
            for hazard in in_boolean_position(node.test):
                records.append((type(node).__name__,ast.dump(hazard,include_attributes=False),hazard.lineno))
    return records


def validate_proposal(path,source,updated):
    ast.parse(updated,filename=path)
    try:
        old=Counter((kind,signature) for kind,signature,_ in condition_hazards(source))
    except SyntaxError:
        old=Counter()
    for kind,signature,line in condition_hazards(updated):
        key=(kind,signature)
        if old[key]:
            old[key]-=1
            continue
        raise InvalidConditionError(
            f'New {kind} condition at {path}:{line} contains a nonempty tuple in a boolean position. '
            'That tuple is always truthy, independently of its element values. '
            'Check whether a comma or assertion message was inserted before the outer closing parenthesis. '
            'Place an assert message after the complete condition, not inside an or/and operand. '
            'Source was not changed.')


def edit(root, state, args):
    target = path_in(root, args.path, editing=True)
    source = target.read_text()
    rel = str(target.relative_to(root))
    expected = args.sha or state.get('read_versions', {}).get(rel)
    if expected != digest(source.encode()):
        raise ValueError('Read this file first; its source version is missing or stale')
    if args.old is not None:
        if not args.old or source.count(args.old) != 1:
            raise ValueError('old text must match exactly once. Re-read the relevant lines; use splice with their line numbers if quoting is difficult.')
        updated = source.replace(args.old, args.new or '', 1)
    elif args.start is not None and args.end is not None and args.content is not None:
        lines = source.splitlines(keepends=True)
        if args.start < 1 or args.end < args.start-1 or args.end > len(lines):
            raise ValueError('Invalid inclusive splice bounds')
        replacement = args.content
        if replacement and not replacement.endswith('\n') and args.end < len(lines):
            replacement += '\n'
        updated = ''.join(lines[:args.start-1]) + replacement + ''.join(lines[args.end:])
    else:
        raise ValueError('Provide old/new OR start/end/content for a line splice')
    if updated == source:
        raise ValueError('The proposed edit makes no source change')
    # Validate the proposed whole file before replacing any source bytes.
    validate_proposal(rel,source,updated)
    with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=target.parent, prefix='.bear_edit_', delete=False) as tmp:
        tmp.write(updated)
        temporary = Path(tmp.name)
    temporary.chmod(target.stat().st_mode)
    temporary.replace(target)
    state['read_versions'][rel] = digest(updated.encode())
    state['edits'] = state.get('edits', 0) + 1
    return {'changed': True, 'path': rel, 'sha256': digest(updated.encode()), 'syntax_valid': True,
            'next_step': 'Run a small relevant test or reproduction, then review the diff.'}


def apply_patch(root, state, args):
    """Validate a multi-file patch on a mirror before touching workspace source."""
    patch=args.patch or ''
    names=[]
    for line in patch.splitlines():
        if not line.startswith('diff --git '):
            continue
        parts=shlex.split(line)
        if len(parts)!=4 or not parts[2].startswith('a/') or not parts[3].startswith('b/'):
            raise ValueError('Use standard diff --git a/path b/path headers')
        old,new=parts[2][2:],parts[3][2:]
        if old!=new:
            raise ValueError('Renames are not supported; edit implementation files in place')
        path=path_in(root,new,editing=True)
        if not path.is_file():
            raise ValueError('Read and patch existing implementation files only')
        if state.get('read_versions',{}).get(new)!=digest(path.read_bytes()):
            raise ValueError('Read each file first; patch source version is missing or stale')
        names.append(new)
    if not names or len(names)!=len(set(names)):
        raise ValueError('A patch must have unique implementation file headers')
    before={name:(root/name).read_bytes() for name in names}
    with tempfile.TemporaryDirectory(prefix='bear_patch_') as temporary:
        mirror=Path(temporary)
        for name,content in before.items():
            target=mirror/name;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(content)
        # No unsafe-path flag, links or Git metadata are provided to the mirror.
        checked=subprocess.run(['git','apply','--check','--whitespace=nowarn','-'],cwd=mirror,input=patch,capture_output=True,text=True,timeout=5)
        if checked.returncode:
            raise ValueError('Patch did not apply to the current file: '+checked.stderr[-2000:])
        applied=subprocess.run(['git','apply','--whitespace=nowarn','-'],cwd=mirror,input=patch,capture_output=True,text=True,timeout=5)
        if applied.returncode:
            raise ValueError('Patch application failed: '+applied.stderr[-2000:])
        produced={str(p.relative_to(mirror)) for p in mirror.rglob('*') if p.is_file()}
        if produced!=set(names):
            raise ValueError('Patch unexpectedly added, deleted or renamed files')
        updated={name:(mirror/name).read_bytes() for name in names}
        for name,content in updated.items():
            validate_proposal(name,before[name].decode(),content.decode())
        if all(updated[name]==before[name] for name in names):
            raise ValueError('Patch makes no source change')
        # Recheck the actual source before publishing any mirrored edit.
        if any((root/name).read_bytes()!=before[name] for name in names):
            raise ValueError('Source changed while validating the patch')
        try:
            for name,content in updated.items():
                target=root/name
                with tempfile.NamedTemporaryFile(dir=target.parent,prefix='.bear_edit_',delete=False) as stream:
                    stream.write(content);staged=Path(stream.name)
                staged.chmod(target.stat().st_mode);staged.replace(target)
        except OSError:
            for name,content in before.items():
                (root/name).write_bytes(content)
            raise
    state.setdefault('read_versions',{}).update({name:digest(content) for name,content in updated.items()})
    state['edits']=state.get('edits',0)+1
    return {'changed':True,'paths':names,'syntax_valid':True,'validation':'Patch applied and parsed in a temporary mirror before publishing all files.',
            'next_step':'Run targeted verification, then review and submit.'}


def invalidate_workspace_bytecode(root):
    """Recoverably remove cached code for modified source before testing it."""
    recovery=None
    moved=0
    for name in changed_paths(root):
        source=root/name
        cache=source.parent/'__pycache__'
        if source.suffix!='.py' or not cache.is_dir() or cache.is_symlink():
            continue
        for path in cache.iterdir():
            if path.is_symlink() or not path.is_file() or not path.name.startswith(source.stem+'.') or path.suffix!='.pyc':
                continue
            if recovery is None:
                recovery=Path(tempfile.mkdtemp(prefix='bear_bytecode_'))
            destination=recovery/str(moved)/path.name
            destination.parent.mkdir(parents=True,exist_ok=True)
            path.replace(destination)
            moved+=1
    return moved


def test(root, state, args, active):
    if args.code:
        command = [sys.executable, '-c', args.code]
    else:
        if not args.target:
            raise ValueError('Specify a targeted test file/node or a Python reproduction with --code')
        targets = args.target.split()
        for target in targets:
            path_in(root, target.split('::',1)[0])
            if target in {'.', 'tests', 'tests/', 'test', 'test/'} or target.startswith('-'):
                raise ValueError('Use a targeted test file/node, not the entire suite')
        command = [sys.executable, '-m', 'pytest', '-q', '--disable-warnings', '--maxfail=2', *targets]
    before = source_snapshot(root)
    caches_moved=invalidate_workspace_bytecode(root)
    started = time.monotonic()
    try:
        result = subprocess.run(command, cwd=root, capture_output=True, text=True, timeout=25)
        output = result.stdout + '\n' + result.stderr
        code = result.returncode
    except subprocess.TimeoutExpired as exc:
        def decode(v):
            return v.decode(errors='replace') if isinstance(v,bytes) else (v or '')
        output = decode(exc.stdout) + '\n' + decode(exc.stderr)
        code = 124
    after = source_snapshot(root)
    mutated = before != after
    if mutated:
        restore_snapshot(root, before)
        code = 125
        output += '\nSource mutation during a test/reproduction was rolled back.'
    tested_version = fingerprint(before)
    status = 'pass' if code == 0 else 'timeout' if code == 124 else 'collection_error' if re.search(r'ImportError|ModuleNotFoundError|ERROR collecting',output) else 'fail'
    state['last_test'] = {'source_version': tested_version, 'status': status, 'exit_code': code,
                          'seconds': time.monotonic()-started}
    response = {**state['last_test'], 'output': output[-11000:], 'source_mutation_rolled_back': mutated,
                'modified_source_bytecode_caches_moved':caches_moved}
    if active and code != 0:
        symbols = re.findall(r'(?:in |FAILED [^\n]*::)([A-Za-z_][A-Za-z_0-9]*)',output)
        response['feedback_evidence'] = search(root, ' '.join(symbols[-8:]), 3) if symbols else []
        response['next_step'] = 'Use the actual assertion or exception and nearby implementation to revise the cause. Collection errors are not behavioral feedback.'
    return response


def review(root, state):
    paths = changed_paths(root)
    invalid = syntax_errors(root)
    patch = subprocess.run(['git', 'diff', 'HEAD', '--'], cwd=root, capture_output=True, text=True, timeout=5).stdout
    version = fingerprint(source_snapshot(root))
    last = state.get('last_test', {})
    return {'nonempty_patch': bool(patch.strip()), 'changed_paths': paths, 'syntax_errors': invalid,
            'last_test': last, 'test_is_current': last.get('source_version') == version,
            'diff': patch[:14000],
            'next_step': 'Call submit_patch after checking the diff. A local test pass does not guarantee hidden test success.'}


def operate(root, state, args, active):
    if args.op == 'read':
        return read(root,state,args)
    if args.op == 'edit':
        return edit(root,state,args)
    if args.op == 'patch':
        return apply_patch(root,state,args)
    if args.op == 'search':
        return {'results': search(root,args.query, min(12,max(1,args.k)), ast_view=active), 'view': 'ast_and_lexical' if active else 'lexical'}
    if args.op == 'test':
        return test(root,state,args,active)
    if args.op == 'review':
        return review(root,state)
    raise ValueError('Unknown operation')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--op', choices=['read','edit','patch','search','test','review'], required=True)
    parser.add_argument('--path', default='')
    parser.add_argument('--query', default='')
    parser.add_argument('--start', type=int)
    parser.add_argument('--end', type=int)
    parser.add_argument('--old')
    parser.add_argument('--new')
    parser.add_argument('--content')
    parser.add_argument('--patch')
    parser.add_argument('--sha')
    parser.add_argument('--target')
    parser.add_argument('--code')
    parser.add_argument('--k', type=int, default=6)
    parser.add_argument('--remaining', type=float)
    if len(sys.argv)==1 and not sys.stdin.isatty():
        payload=json.load(sys.stdin)
        if not isinstance(payload,dict):
            raise ValueError('Provide a JSON object on stdin')
        command=[]
        known={a.dest for a in parser._actions if a.dest!='help'}
        for key,value in payload.items():
            if key not in known:
                raise ValueError('Unknown operation argument: '+str(key))
            if value is not None:
                command.extend(['--'+key,str(value)])
        args=parser.parse_args(command)
    else:
        args = parser.parse_args()
    root = workspace_root()
    settings_path = Path(__file__).resolve().parents[1] / 'references/settings.json'
    settings = json.loads(settings_path.read_text()) if settings_path.exists() else {'active': True, 'budget':240}
    active = settings['active']
    state_path = Path(tempfile.gettempdir()) / ('bear_runtime_' + digest(str(root).encode())[:20] + '.json')
    state = json.loads(state_path.read_text()) if state_path.exists() else {'started':time.monotonic(),'events':[],'read_versions':{}}
    before = fingerprint(source_snapshot(root))
    tick = time.monotonic()
    remaining = settings.get('budget',240) - (tick-state['started'])
    if args.remaining is not None:
        remaining = min(remaining, args.remaining)
    payload = vars(args).copy()
    payload.pop('remaining')
    key = digest(json.dumps(payload, sort_keys=True).encode())
    repeats = sum(e['key']==key and e['source_version']==before for e in state['events'])
    try:
        if active and args.op in {'read','search'} and remaining < 40 and state.get('edits'):
            response = {'status':'deferred','reason':'Local tool-session clock is in the verification reserve. Test/review/submit the existing patch. Check get_status for the authoritative budget.'}
        elif active and args.op in {'read','search'} and repeats >= 2:
            response = {'status':'repeated','reason':'This exact read/search has already run twice on the same source version. Change the query, inspect a caller/test, or edit.'}
        else:
            response = {'status':'ok', **operate(root,state,args,active)}
    except (ValueError, SyntaxError, OSError, subprocess.SubprocessError) as exc:
        response = {'status':'error','error':str(exc),'error_type':type(exc).__name__,'source_unchanged_on_rejected_edit': args.op in {'edit','patch'}}
        if isinstance(exc,SyntaxError) and args.path:
            source=path_in(root,args.path).read_text().splitlines()
            line=exc.lineno or args.start or 1
            response['unchanged_source_near_error']='\n'.join(f'{i+1}: {source[i]}' for i in range(max(0,line-5),min(len(source),line+4)))
            response['recovery']='The proposed file was not written. Check complete multiline expression boundaries and indentation in this original-source excerpt; use a short exact old/new replacement when possible.'
    event = {'op':args.op,'key':key,'source_version':before,'seconds':time.monotonic()-tick,'status':response['status']}
    state['events'].append(event)
    response['execution'] = {'active':active, 'operation':args.op,'seconds':event['seconds'], 'local_clock_remaining_seconds':round(remaining,2),
                             'operation_count':len(state['events']), 'source_version':before}
    state_path.write_text(json.dumps(state))
    print(json.dumps(response,ensure_ascii=False))


if __name__ == '__main__':
    main()
