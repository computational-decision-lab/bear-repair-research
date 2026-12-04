#!/usr/bin/env python3
"""Compare source definitions with graph IDs for the single public HTTPX snapshot."""
import ast
import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import tarfile

ROOT = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--instance-id', default='httpx_3672')
parser.add_argument('--data', type=Path, default=ROOT / 'data/official')
parser.add_argument('--output', type=Path, default=ROOT / 'results/evidence_audit')
args = parser.parse_args()
tasks = [json.loads(line) for line in (args.data / 'tasks.jsonl').read_text().splitlines()]
task = next(task for task in tasks if task['instance_id'] == args.instance_id)
package_name = task['repo'].split('/')[-1].lower()
packages = ['httpx', 'ahttpx'] if package_name == 'httpx' else [package_name]
snapshot = args.data / 'snapshots' / (args.instance_id + '.tgz')
graph_path = args.data / 'graphs' / (package_name + '_' + task['base_commit'] + '.json')
graph = json.loads(graph_path.read_text())
node_ids = {node['id'] for node in graph['nodes']}
source_ids = defaultdict(set)


class Definitions(ast.NodeVisitor):
    def __init__(self, module):
        self.prefix = [module]

    def definition(self, node, kind):
        name = '.'.join([*self.prefix, node.name])
        source_ids[kind].add(name)
        self.prefix.append(node.name)
        self.generic_visit(node)
        self.prefix.pop()

    def visit_ClassDef(self, node): self.definition(node, 'class')
    def visit_FunctionDef(self, node): self.definition(node, 'sync_function')
    def visit_AsyncFunctionDef(self, node): self.definition(node, 'async_function')


files = []
errors = []
with tarfile.open(snapshot) as archive:
    for member in archive.getmembers():
        parts = Path(member.name).parts
        package = next((p for p in packages if p in parts), None)
        if not member.isfile() or not member.name.endswith('.py') or package is None or member.size > 1024*1024:
            continue
        start = parts.index(package)
        rel = Path(*parts[start:])
        if any(p in {'tests', '.git'} for p in rel.parts):
            continue
        stream = archive.extractfile(member)
        source = stream.read().decode('utf-8', errors='replace')
        module = str(rel).removesuffix('.py').removesuffix('/__init__').replace('/', '.')
        try:
            Definitions(module).visit(ast.parse(source))
            files.append(str(rel))
        except SyntaxError:
            errors.append(str(rel))
report = {
    'scope': 'Exact source-definition ID coverage in the listed packages of one public base snapshot; not all repositories.',
    'instance_id': args.instance_id,
    'packages': packages,
    'snapshot_sha256': hashlib.sha256(snapshot.read_bytes()).hexdigest(),
    'graph_sha256': hashlib.sha256(graph_path.read_bytes()).hexdigest(),
    'production_python_files': len(files), 'parse_errors': errors,
    'coverage': {kind: {'source_definitions': len(ids), 'ids_present_in_graph': len(ids & node_ids),
                         'missing_ids': sorted(ids - node_ids)} for kind, ids in source_ids.items()},
    'by_namespace': {package: {kind: {'source_definitions': len(filtered := {n for n in ids if n.startswith(package + '.')}),
                                    'ids_present_in_graph': len(filtered & node_ids)}
                                 for kind, ids in source_ids.items()}
                     for package in packages},
    'graph_node_texts_containing_async_def': sum('async def ' in (n.get('text') or '') for n in graph['nodes']),
}
name = 'source_snapshot.json' if args.instance_id == 'httpx_3672' else args.instance_id + '_source_snapshot.json'
target = args.output / name
target.parent.mkdir(parents=True, exist_ok=True)
target.write_text(json.dumps(report, indent=2) + '\n')
summary = {**report, 'coverage': {k: {a: b for a, b in v.items() if a != 'missing_ids'} for k, v in report['coverage'].items()}}
print(json.dumps(summary, indent=2))
