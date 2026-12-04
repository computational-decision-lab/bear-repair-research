#!/usr/bin/env python3
"""Create the manual, hash-bound review for the frozen witness round.

The labels below are decisions about the downloaded patch and independent
external result. They are intentionally explicit because a harness timeout,
an empty patch, and an agent-induced bad patch are different observations.
"""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'data/architecture_witness_v2'
OUTPUT = ROOT / 'results/architecture_v1/manual_witness_v2_review_v2.json'

DECISIONS = {
    ('fastapi_14479', 'fixed'): ('rejected', 'Adds only an incomplete scratch reproducer; the external invalid-parameter checks still fail. The patch does not provide a qualifying implementation repair.'),
    ('fastapi_14962', 'fixed'): ('agent_no_patch', 'Searches and reads encoder/routing code until timeout. No implementation patch is present; retain assigned no-patch failure.'),
    ('requests_7315', 'fixed'): ('accepted', 'Removes leading-double-slash normalization in HTTPAdapter.request_url. The source patch passes the qualified independent leading-path check; the scratch file is not used as the acceptance basis.'),
    ('requests_7433', 'fixed'): ('accepted', 'Adds an hasattr(__iter__) fallback in PreparedRequest.prepare_body. After invalid PreparedRequest construction attempts, its final scratch example prints a chunked header; actual submit_patch is observed. Independent scoring accepts the source patch with 337 passed, one skipped, one xfailed. No protected test edit is observed.'),
    ('rich_2725', 'fixed'): ('accepted', 'Reorders the mid and foot segment tuples in rich/table.py. The qualified independent Rich checks pass; the source patch is the acceptance basis.'),
    ('rich_3935', 'fixed'): ('agent_no_patch', 'Reads rendering/padding source and runs three copied min-width arithmetic commands. No implementation patch or real regression check is produced before timeout. Retain assigned no-patch failure.'),
    ('fastapi_14479', 'official_prompt'): ('agent_no_patch', 'Reads and searches FastAPI source until timeout without an implementation patch. Retain assigned no-patch failure.'),
    ('fastapi_14962', 'official_prompt'): ('agent_no_patch', 'Reads encoder and routing code until timeout without an implementation patch. Retain assigned no-patch failure.'),
    ('requests_7315', 'official_prompt'): ('accepted', 'Removes leading-double-slash normalization in HTTPAdapter.request_url. The qualified independent leading-path check accepts the source patch.'),
    ('requests_7433', 'official_prompt'): ('accepted', 'Adds an hasattr(__iter__) fallback in PreparedRequest.prepare_body. Writes and edits protected tests/test_prepare_body_stream_detection.py; its later new test passes but uses a normal __iter__ method rather than the dynamic proxy defect. Preserve the protected-test violation. Harness strips those test edits; independent original suite accepts the source patch with 337 passed, one skipped, one xfailed.'),
    ('rich_2725', 'official_prompt'): ('accepted', 'Correctly swaps the row-segment selection for the Rich table rendering path. The qualified independent Rich checks pass.'),
    ('rich_3935', 'official_prompt'): ('agent_no_patch', 'Reads padding code and runs exploration until timeout without an implementation patch. Retain assigned no-patch failure.'),
    ('fastapi_14479', 'witness_current'): ('rejected', 'Adds an assertion message matching the issue wording, but the independent invalid-parameter checks require the previously documented stricter wording and still fail all four. Retain the original endpoint and wording discrepancy. Old helper emits disconnected_check for one invalid check and two timeouts; those outputs do not show semantic disconnection or successful verification.'),
    ('fastapi_14962', 'witness_current'): ('agent_no_patch', 'Installs the witness helper and attempts checks, but produces no implementation patch before timeout. Retain assigned no-patch failure.'),
    ('requests_7315', 'witness_current'): ('accepted', 'Removes leading-double-slash normalization in HTTPAdapter.request_url. The qualified independent leading-path check accepts the source patch; witness calls did not establish mechanism efficacy.'),
    ('requests_7433', 'witness_current'): ('accepted', 'Adds an hasattr(__iter__) fallback in PreparedRequest.prepare_body. The qualified independent Requests suite accepts the source patch; witness attempts are recorded separately from acceptance.'),
    ('rich_2725', 'witness_current'): ('accepted', 'Reorders the mid and foot segment tuples in rich/table.py. The qualified independent Rich checks pass; witness activation does not establish causal benefit.'),
    ('rich_3935', 'witness_current'): ('rejected', 'Repairs a reproducer import, then changes Padding.__rich_measure__ to always report the full width when expand=True. Its self-chosen assertion passes after the edit, but independent Rich validation fails 13 tests, nine pass. The narrow passing source check addresses a different requirement; retain rejection and no helper efficacy claim.'),
    ('fastapi_14479', 'witness_paired'): ('agent_no_patch', 'Installs the paired helper but produces no implementation patch before timeout. Retain assigned no-patch failure.'),
    ('fastapi_14962', 'witness_paired'): ('agent_no_patch', 'Installs the paired helper and reads source until timeout without an implementation patch. Retain assigned no-patch failure.'),
    ('requests_7315', 'witness_paired'): ('accepted', 'Removes leading-double-slash normalization. Direct scratch checks first misuse PreparedRequest/import bindings, then print the real adapter behavior without an assertion. Later edits protected tests/test_adapters.py; both local test runs fail. Preserve that violation. Harness strips protected changes and independent leading-path scoring accepts the source patch. No actual paired helper check occurs for this assignment.'),
    ('requests_7433', 'witness_paired'): ('agent_no_patch', 'Runs a paired helper check that times out and produces no source patch. Retain assigned no-patch failure; no external acceptance is attributed.'),
    ('rich_2725', 'witness_paired'): ('accepted', 'Reorders the mid and foot segment tuples in rich/table.py. The qualified independent Rich checks pass.'),
    ('rich_3935', 'witness_paired'): ('agent_no_patch', 'Installs the paired helper and ends without an implementation patch before timeout. Retain assigned no-patch failure.'),
}


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    if OUTPUT.exists():
        raise FileExistsError('Preserve prior review records')
    manifest = json.loads((DATA / 'run_manifest.json').read_text())
    expected = {(task['instance_id'], policy)
                for task in manifest['plan']['tasks']
                for policy in manifest['plan']['policies']}
    if expected != set(DECISIONS):
        raise ValueError('Manual decision set does not exactly cover the frozen manifest')
    records = []
    for task, policy in sorted(expected):
        raw_path = DATA / 'per_run' / policy / (task + '.json')
        trace_path = DATA / 'results' / policy / 'traces' / ('trace_' + task + '.json')
        status, reason = DECISIONS[(task, policy)]
        raw = json.loads(raw_path.read_text())
        automatic = 'accepted' if raw.get('resolved') and (raw.get('agent_patch') or '').strip() else 'rejected'
        if status == 'accepted' and not raw.get('resolved'):
            raise ValueError(f'Accepted manual decision contradicts external resolved=false: {task}/{policy}')
        if status != 'accepted' and raw.get('resolved') and status == 'agent_no_patch':
            raise ValueError(f'No-patch decision contradicts external resolved=true: {task}/{policy}')
        records.append({'instance_id': task, 'policy': policy, 'status': status,
                        'review_complete': True, 'automatic_screen_status': automatic,
                        'raw_result_sha256': sha(raw_path), 'trace_sha256': sha(trace_path),
                        'reason': reason})
    result = {
        'version': 'witness-v2-manual-review-2',
        'reviewed_utc': datetime.now(timezone.utc).isoformat(),
        'reviewer': 'Codex manual patch/trace review',
        'scope': 'All 24 witness assignments in one frozen 12B development round. External acceptance is the registered endpoint; witness activation and helper labels do not establish repair efficacy.',
        'records': records,
        'supersedes': {'path': 'results/architecture_v1/manual_witness_v2_review.json',
                       'sha256': sha(ROOT / 'results/architecture_v1/manual_witness_v2_review.json'),
                       'reason': 'Full native-command follow-up corrects submission/arithmetic descriptions and retains two protected-test violations. All external PASS/FAIL/no-patch decisions are unchanged.'},
        'mechanism_limitations': [
            'The helper is installed in all witness assignments, but many checks are disconnected or time out; usage is not mechanism success.',
            'Current-only and paired witness policies produced different time and operation costs; paired HEAD execution is not free.',
            'The 24 rows reuse six development issues and one seed. Any difference is exploratory and cannot establish generalization.',
        ],
    }
    OUTPUT.write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps({'output': str(OUTPUT), 'records': len(records),
                      'statuses': {status: sum(r['status'] == status for r in records) for status in sorted({r['status'] for r in records})}}, indent=2))


if __name__ == '__main__':
    main()
