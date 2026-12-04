#!/usr/bin/env python3
"""Replay verification diagnostics on a real development snapshot, without LLMs.

Uses a previously generated accepted agent patch, never a reference patch. This
is a local integration fixture, not an additional model-repair experiment.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import importlib.metadata
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tarfile

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--snapshot', type=Path, required=True)
    parser.add_argument('--agent-result', type=Path, required=True)
    parser.add_argument('--directory', type=Path, required=True)
    parser.add_argument('--helper', type=Path, default=ROOT/'architecture/witness_ledger.py')
    args = parser.parse_args()
    spec = importlib.util.spec_from_file_location('witness_ledger', args.helper)
    ledger = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ledger)
    if args.directory.exists():
        raise FileExistsError('Preserve the earlier fixture directory')
    raw = json.loads(args.agent_result.read_text())
    if not raw.get('resolved') or raw['instance_id'] != 'requests_7315' or not raw.get('agent_patch'):
        raise ValueError('This fixture requires the previously accepted Requests 7315 agent output')
    args.directory.mkdir(parents=True)
    repo, state = args.directory/'repo', args.directory/'state'
    repo.mkdir()
    with tarfile.open(args.snapshot) as archive:
        archive.extractall(repo, filter='data')
    extracted_head = subprocess.check_output(['git','-C',str(repo),'rev-parse','HEAD'],text=True).strip()
    if hashlib.sha256(args.snapshot.read_bytes()).hexdigest() != 'be20432ae7d54b96a5532c98ac545798bb76237376c7fd546e2275f7f19e93ac':
        raise ValueError('Snapshot bytes differ from the frozen model-run input manifest')
    # The official harness creates a clean baseline from extracted files; the
    # archive's historical HEAD need not equal task.base_commit (used for graph
    # naming). Pin the observed snapshot bytes and mirror that baseline step.
    subprocess.run(['git','-C',str(repo),'add','-A'],check=True,capture_output=True)
    subprocess.run(['git','-C',str(repo),'-c','user.name=Witness fixture',
        '-c','user.email=fixture@localhost','commit','--allow-empty','-qm','fixture baseline'],
        check=True,capture_output=True)
    head = subprocess.check_output(['git','-C',str(repo),'rev-parse','HEAD'],text=True).strip()
    scripts = {
        'copied_logic': 'import requests\nfrom urllib.parse import urlsplit\n'
            'def copied(url):\n    return urlsplit(url).path or "/"\n'
            'assert copied("https://bucket.invalid//key") == "//key"\n',
        'wrong_layer': 'import requests\nr = requests.Request("GET", "https://bucket.invalid//key").prepare()\n'
            'assert r.path_url == "//key"\n',
        'original_contract': 'import requests\nfrom requests.adapters import HTTPAdapter\n'
            'r = requests.Request("GET", "https://bucket.invalid//key").prepare()\n'
            'assert HTTPAdapter().request_url(r, {}) == "//key"\n',
    }
    records = {}
    for name, code in scripts.items():
        witness = args.directory/(name+'.py')
        witness.write_text(code)
        records[name] = ledger.evaluate(repo,state,witness)
    patch_path = args.directory/'observed_agent.patch'
    patch_path.write_text(raw['agent_patch'])
    subprocess.run(['git','-C',str(repo.resolve()),'apply','--include=src/requests/adapters.py',
                    str(patch_path.resolve())],check=True,capture_output=True,text=True)
    records['original_contract_after_agent_patch'] = ledger.evaluate(repo,state,args.directory/'original_contract.py')
    expected = {'copied_logic':'disconnected_check', 'wrong_layer':'not_demonstrated_sensitive',
        'original_contract':'behavior_still_fails',
        'original_contract_after_agent_patch':'sensitive_transition'}
    actual = {k:v['status'] for k,v in records.items()}
    sha = lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
    result = {'created_utc':datetime.now(timezone.utc).isoformat(),
        'scope':'Real-repository deterministic integration fixture; zero model calls, no new repair-rate evidence and no claim of qualified runtime equivalence.',
        'python':sys.version, 'snapshot_sha256':sha(args.snapshot),
        'extracted_snapshot_head':extracted_head, 'local_baseline_head':head,
        'task_base_commit_metadata':'6360477c52303c9445b45fa8744b02d05a2f0905',
        'agent_result_sha256':sha(args.agent_result), 'helper_sha256':sha(args.helper),
        'distributions':{n:importlib.metadata.version(n) for n in ['requests','urllib3','certifi','charset_normalizer','idna']},
        'statuses':actual, 'expected_statuses':expected, 'matches_expected':actual==expected, 'records':records,
        'interpretation':'Source execution alone accepts wrong-layer probes; a HEAD counterfactual distinguishes this example. An unrelated assertion can still be mechanically sensitive, so issue relevance remains a separate review question.'}
    (args.directory/'fixture_result.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({'statuses':actual,'output':str(args.directory/'fixture_result.json')},indent=2))
    if actual != expected:
        raise ValueError('Fixture did not reproduce expected diagnostics; complete result was saved.')


if __name__=='__main__':
    main()
