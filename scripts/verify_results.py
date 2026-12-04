#!/usr/bin/env python3
"""Recompute headline counts from the accompanying per-task and source records."""
import argparse
import json
from pathlib import Path


def verify(directory):
    rows = json.loads((directory/'per_task.json').read_text())
    total = len(rows)
    any_represented = sum(bool(r.get('any_reference_module_represented')) for r in rows)
    all_represented = sum(bool(r.get('all_reference_modules_represented')) for r in rows)
    hits = {k:sum(bool(r.get(f'changed_module_hit_at_{k}')) for r in rows) for k in [1,5,10]}
    assert total == 129, (total, 'tasks')
    assert sum(r['graph_present'] for r in rows) == 129
    assert (any_represented, all_represented) == (123,106)
    assert hits == {1:30,5:66,10:85}, hits
    classes = sync_present = sync_total = async_present = async_total = 0
    for name in ['source_snapshot.json','fastapi_14479_source_snapshot.json']:
        report = json.loads((directory/name).read_text())
        coverage = report['coverage']
        assert not report['parse_errors']
        for key,c in coverage.items():
            assert c['source_definitions'] - c['ids_present_in_graph'] == len(c['missing_ids'])
        classes += coverage['class']['ids_present_in_graph']
        sync_present += coverage['sync_function']['ids_present_in_graph']
        sync_total += coverage['sync_function']['source_definitions']
        async_present += coverage['async_function']['ids_present_in_graph']
        async_total += coverage['async_function']['source_definitions']
    assert (classes,sync_present,sync_total,async_present,async_total) == (198,798,809,0,139)
    result = {'tasks':total,'any_reference_module_represented':any_represented,
              'all_reference_modules_represented':all_represented,'changed_module_hits':hits,
              'sync_definition_ids':[sync_present,sync_total],'async_definition_ids':[async_present,async_total]}
    print(json.dumps(result,indent=2))
    print('All manuscript audit headline counts match the supplied records.')
    return result


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--results',type=Path,default=Path('results/evidence_audit'))
    verify(p.parse_args().results)
