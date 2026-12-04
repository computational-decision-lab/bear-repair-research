#!/usr/bin/env python3
"""Audit public graph evidence and an issue-only lexical localization proxy.

Reference patches are used only by the evaluator to form changed-file labels.
This is not a repairability or patch-resolution experiment. Files are inferred
from graph symbol namespaces because the published nodes lack source paths.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import hashlib
import json
import math
from pathlib import Path
import re
import time

WORD = re.compile(r'[A-Za-z_][A-Za-z_0-9]*')
CAMEL = re.compile(r'[A-Z]?[a-z]+|[A-Z]+(?=[A-Z]|$)')
DEFINITION = re.compile(r'^(async def|def|class)\s+([A-Za-z_]\w*)', re.MULTILINE)
STOP = set('the and for this that with from when have does should would could are was were not you your can will issue bug fix add support self return none true false'.split())


def tokenize(text):
    values = []
    for word in WORD.findall(text):
        values.extend([word.lower(), *[p.lower() for p in word.split('_') if p != word],
                       *[p.lower() for p in CAMEL.findall(word) if p.lower() != word.lower()]])
    return [v for v in values if len(v) > 2 and v not in STOP]


def canonical_module(path):
    path = path.removesuffix('.py').removesuffix('/__init__')
    if path.startswith('src/'):
        path = path[4:]
    return path.replace('/', '.')


def source_files(patch):
    files = []
    for line in patch.splitlines():
        if line.startswith('+++ b/'):
            path = line[6:].split('\t')[0]
            parts = Path(path).parts
            if path.endswith('.py') and 'tests' not in parts and 'test' not in parts and not Path(path).name.startswith('test_'):
                files.append(path)
    return sorted(set(files))


def graph_index(graph):
    nodes = graph['nodes']
    classes = {n['id'] for n in nodes if isinstance(n.get('text'), str) and
               (match := DEFINITION.search(n['text'])) and match.group(1) == 'class'}
    texts = defaultdict(list)
    counts = Counter()
    seen = set()
    for node in nodes:
        text = node.get('text') or ''
        if not isinstance(text, str):
            continue
        match = DEFINITION.search(text)
        if not match or node['id'].rsplit('.', 1)[-1] != match.group(2):
            counts['non_definition_or_unmapped_nodes'] += 1
            continue
        module = node['id'].rsplit('.', 1)[0]
        while module in classes:
            module = module.rsplit('.', 1)[0]
        if module.startswith('src.'):
            module = module[4:]
        counts[match.group(1)] += 1
        fingerprint = (module, hashlib.sha256(text.encode()).hexdigest())
        if fingerprint not in seen:
            seen.add(fingerprint)
            texts[module].append(node['id'] + '\n' + text)
    modules = sorted(texts)
    corpus = [Counter(tokenize('\n'.join(texts[m]))) for m in modules]
    dfs = Counter(token for counts in corpus for token in counts)
    lengths = [sum(c.values()) for c in corpus]
    return modules, corpus, dfs, lengths, dict(counts)


def rank_issue(issue, index):
    modules, corpus, dfs, lengths, _ = index
    n = len(corpus)
    avg_len = sum(lengths) / max(n, 1)
    query = set(tokenize(issue))
    results = []
    for module, terms, length in zip(modules, corpus, lengths):
        score = 0.
        for token in query:
            tf = terms.get(token, 0)
            if tf:
                idf = math.log(1 + (n - dfs[token] + .5) / (dfs[token] + .5))
                score += idf * tf * 2.5 / (tf + 1.5 * (.25 + .75 * length / max(avg_len, 1)))
        if score > 0:
            results.append((module, score))
    return sorted(results, key=lambda p: (-p[1], p[0]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data', type=Path, default=Path('data/official'))
    parser.add_argument('--output', type=Path, default=Path('results/evidence_audit'))
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    tasks = [json.loads(line) for line in (args.data / 'tasks.jsonl').read_text().splitlines() if line.strip()]
    records = []
    graph_records = []
    cache = {}
    started = time.monotonic()
    for task in tasks:
        graph_file = args.data / 'graphs' / (task['repo'].split('/')[-1].lower() + '_' + task['base_commit'] + '.json')
        row = {'instance_id': task['instance_id'], 'repo': task['repo'], 'base_commit': task['base_commit'],
               'graph_present': graph_file.is_file()}
        labels = {canonical_module(p) for p in source_files(task.get('patch', ''))}
        row['reference_source_modules'] = sorted(labels)
        if graph_file.is_file():
            if graph_file not in cache:
                raw = graph_file.read_bytes()
                graph = json.loads(raw)
                index = graph_index(graph)
                cache[graph_file] = index
                graph_records.append({'file': graph_file.name, 'sha256': hashlib.sha256(raw).hexdigest(),
                                      'nodes': len(graph['nodes']), 'edges': len(graph.get('edges', graph.get('links', []))),
                                      'inferred_modules': len(index[0]), 'definition_counts': index[4]})
            index = cache[graph_file]
            represented = labels & set(index[0])
            ranking = rank_issue(task['problem_statement'], index)
            row.update(represented_source_modules=sorted(represented),
                       any_reference_module_represented=bool(represented),
                       all_reference_modules_represented=bool(labels) and labels == represented,
                       top10_modules=[module for module, _ in ranking[:10]])
            for k in [1, 5, 10]:
                row[f'changed_module_hit_at_{k}'] = bool(labels & {module for module, _ in ranking[:k]})
        records.append(row)
    def aggregate(rows):
        with_labels = [r for r in rows if r['reference_source_modules']]
        represented = [r for r in with_labels if r.get('any_reference_module_represented')]
        return {'tasks': len(rows), 'tasks_with_python_source_labels': len(with_labels),
                'tasks_with_graph': sum(r['graph_present'] for r in rows),
                'tasks_with_any_reference_module_represented': len(represented),
                'tasks_with_all_reference_modules_represented': sum(r.get('all_reference_modules_represented', False) for r in with_labels),
                'changed_module_hits': {str(k): sum(r.get(f'changed_module_hit_at_{k}', False) for r in with_labels) for k in [1, 5, 10]},
                'represented_subset_hits': {str(k): sum(r.get(f'changed_module_hit_at_{k}', False) for r in represented) for k in [1, 5, 10]}}
    summary = {'scope': 'Public graph audit and issue-only BM25 localization proxy; no model inference or repair scores.',
               'module_mapping': 'Infer module from dotted definition id after stripping enclosing class ids and src prefix. Not a source-file-existence audit.',
               'labels': 'Non-test Python source paths changed by the public reference patch; labels never enter query or ranking.',
               'bm25': {'k1': 1.5, 'b': .75, 'ranking_tie_break': 'lexicographic module id', 'query': 'problem_statement only'},
               'tasks_sha256': hashlib.sha256((args.data / 'tasks.jsonl').read_bytes()).hexdigest(),
               'unique_graphs': len(graph_records), 'overall': aggregate(records),
               'by_repo': {repo: aggregate([r for r in records if r['repo'] == repo]) for repo in sorted({r['repo'] for r in records})},
               'definition_counts_across_unique_graphs': dict(sum((Counter(r['definition_counts']) for r in graph_records), Counter())),
               'elapsed_seconds': time.monotonic() - started}
    for name, value in [('summary.json', summary), ('per_task.json', records), ('graphs.json', graph_records)]:
        (args.output / name).write_text(json.dumps(value, indent=2) + '\n')
    print(json.dumps(summary, indent=2))


if __name__ == '__main__':
    main()
