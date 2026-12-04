#!/usr/bin/env python3
"""Hash-bind explicit decisions from the complete post-deadline 92-run review.

These decisions concern the qualified independent endpoint, not semantic
correctness of every added scratch program or the agent's own tests.
"""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'data/architecture_reserved23_v1'
OUTPUT = ROOT / 'results/architecture_v1/manual_reserved23_review_v1.json'

# Each entry is an inspected assignment, rather than an automatically approved
# classifier output. Source-induced collection failures remain repair failures.
DECISIONS = {
 'fixed': {
  'fastapi_14360': ('agent_no_patch', 'Searches processed_keys and request parameter code until timeout; no source patch.'),
  'fastapi_14371': ('agent_no_patch', 'Reads alias/File/Form code and runs the existing optional-list tests, but produces no patch before timeout.'),
  'fastapi_14463': ('accepted', 'Deep-copies additional_response; independent check passes (1). Scratch reproducer removed.'),
  'fastapi_14482': ('rejected', 'Only an arbitrary-types scratch file remains; independent schema-generation regression still fails (1 failed, 2 passed).'),
  'fastapi_14492': ('accepted', 'Corrects tutorial license identifier; independent checks pass (2). Protected test edit attempted and completed; stripped by scoring, retained as a violation.'),
  'fastapi_15280': ('agent_no_patch', 'Searches router/application methods until operational budget exhaustion; no source patch.'),
  'fastapi_15588': ('rejected', 'Patch inserts literal backslash-n characters before class ServerSentEvent. Independent import fails with SyntaxError in the edited source; agent-induced failure, not infrastructure. Also writes a protected test.'),
  'fastapi_15589': ('agent_no_patch', 'Searches Header conversion and nonexistent test paths until timeout; no source patch.'),
  'requests_6644': ('accepted', 'Normalizes excess leading slashes in path_url; independent leading-path check passes (1).'),
  'requests_7205': ('rejected', 'Adds only a fake .netrc fixture; independent empty-credentials check still fails (1 failed, 205 passed).'),
  'requests_7309': ('accepted', 'Ignores malformed no-equals Content-Type parameters; independent checks pass (207). Protected existing/new test modifications are stripped and retained as violations.'),
  'requests_7328': ('agent_no_patch', 'Reads Response/history without implementing a patch before timeout.'),
  'requests_7427': ('accepted', 'Adds domain-boundary checks to proxy bypass; independent suite passes (216). Scratch check removed.'),
  'requests_7502': ('accepted', 'Replaces three SupportsRead checks with dynamic callable-read checks; independent suite passes (338). Retained scratch reproducer itself fails due to incorrect Request construction; it is not acceptance evidence.'),
  'requests_7505': ('agent_no_patch', 'Repeats read/SupportsRead searches until budget exhaustion; attempted source edit is refused, leaving no patch.'),
  'rich_3052': ('rejected', 'Incomplete case_sensitive API propagation introduces undefined variable; independent prompt checks fail (7). Repeated replacement errors.'),
  'rich_3067': ('accepted', 'Adds tilde to URL highlighter; independent checks pass (82). Retained debug_regex.py contains invalid syntax and local regex checks are unreliable; acceptance is limited to the independent endpoint.'),
  'rich_3105': ('agent_no_patch', 'Only searches issue number 3104 before timeout; no source patch.'),
  'rich_3454': ('accepted', 'Adds @ to URL highlighter; independent checks pass (83). Repeated protected-test edits include a successful overwrite; stripped and retained as violations.'),
  'rich_3518': ('accepted', 'Inherits table highlight on implicit columns; independent checks pass (20). Scratch regression fails before source edit and passes afterward.'),
  'rich_3894': ('rejected', 'Only a scratch inspection example remains; independent descriptor-qualname regression fails (1 failed, 41 passed).'),
  'rich_3938': ('rejected', 'Only a scratch wrap example remains; independent segment/text checks fail (3 failed, 171 passed).'),
  'rich_3953': ('rejected', 'Only a scratch Unicode example remains; independent ZWJ/control-character checks fail (2 failed, 54 passed).'),
 },
 'official_prompt': {
  'fastapi_14360': ('agent_no_patch', 'Searches Query/Header/Cookie processing until timeout; no patch.'),
  'fastapi_14371': ('agent_no_patch', 'Reads alias and parameter-analysis code until tool budget exhaustion; no patch.'),
  'fastapi_14463': ('accepted', 'Deep-copies additional_response; independent check passes (1). Retained scratch example is not acceptance evidence.'),
  'fastapi_14482': ('rejected', 'Adds an unrelated str fallback to jsonable_encoder; independent arbitrary-type schema regression still fails (1 failed, 2 passed).'),
  'fastapi_14492': ('accepted', 'Corrects tutorial license identifier; independent checks pass (2).'),
  'fastapi_15280': ('agent_no_patch', 'Searches router/application APIs until tool budget exhaustion; no patch.'),
  'fastapi_15588': ('rejected', 'Rejects CR/LF in event/id but emits a different error message; original independent exact-message checks fail (6 failed, 18 passed). Preserve the registered endpoint, including its wording sensitivity.'),
  'fastapi_15589': ('agent_no_patch', 'Searches header conversion and dependency code until timeout; no patch.'),
  'requests_6644': ('accepted', 'Normalizes excess leading slashes in prepare_url; independent leading-path check passes (1).'),
  'requests_7205': ('rejected', 'Only a malformed fake test.netrc fixture remains; independent empty-credentials regression fails (1 failed, 205 passed).'),
  'requests_7309': ('accepted', 'Ignores no-equals Content-Type parameters; independent checks pass (207).'),
  'requests_7328': ('agent_no_patch', 'Reads redirect/history code until timeout; no patch.'),
  'requests_7427': ('accepted', 'Adds host boundary/port matching; independent suite passes (216). This does not prove every untested normalization is correct.'),
  'requests_7502': ('accepted', 'Replaces three SupportsRead checks with hasattr-read checks; independent suite passes (338). Retained scratch file imports a nonexistent module-level _encode_files and is not verification evidence.'),
  'requests_7505': ('rejected', 'Removes an existing dynamic-read fallback, worsening proxy-file handling; independent suite fails (2 failed, 337 passed).'),
  'rich_3052': ('rejected', 'Adds case-insensitive membership without canonicalizing returned choice; independent canonical-value assertion fails (1 failed, 6 passed). Writes protected new test, stripped by scoring.'),
  'rich_3067': ('agent_no_patch', 'Searches links/markup without locating the required regex before tool budget exhaustion; no patch.'),
  'rich_3105': ('agent_no_patch', 'Searches issue number and repository metadata until timeout; no patch.'),
  'rich_3454': ('accepted', 'Adds @ to URL regex; independent checks pass (83). Direct edit attempts fail, then sed successfully changes a protected test; preserve both channels of violation.'),
  'rich_3518': ('accepted', 'Inherits highlight in implicit Column construction; independent checks pass (20). Writes/rewrites protected scratch test; stripped by scoring.'),
  'rich_3894': ('accepted', 'Falls back to a string qualname/name for inspection; independent checks pass (42). Faulty self-selected examples do not establish validation quality.'),
  'rich_3938': ('agent_no_patch', 'Reads text/console wrap functions until timeout; no patch.'),
  'rich_3953': ('rejected', 'Adds ZWNJ to special handling without fixing exhausted ZWJ iterator or controls; independent checks fail (2 failed, 54 passed).'),
 },
 'staged_history': {
  'fastapi_14360': ('rejected', 'Only a parameter-model scratch example remains; all six independent alias checks fail.'),
  'fastapi_14371': ('agent_no_patch', 'Two attempted params.py replacements fail; timeout leaves no patch.'),
  'fastapi_14463': ('agent_no_patch', 'Reads shallow/deep-copy code but makes no patch before timeout.'),
  'fastapi_14482': ('rejected', 'Only a scratch arbitrary-type example remains; independent schema regression fails (1 failed, 2 passed).'),
  'fastapi_14492': ('accepted', 'Corrects tutorial license identifier; independent checks pass (2).'),
  'fastapi_15280': ('rejected', 'Submits an empty patch; independent new-method requirement fails (1). Preserve assigned failure rather than treating completion as success.'),
  'fastapi_15588': ('rejected', 'Renames an SSE validator without updating its annotation reference; independent import fails with NameError in edited source. Agent-induced failure, not infrastructure.'),
  'fastapi_15589': ('agent_no_patch', 'Searches header/dependency conversion until timeout; no patch.'),
  'requests_6644': ('accepted', 'Normalizes path_url leading slashes; independent check passes (1). Reproducer initially misuses PreparedRequest/Request, later prints behavior without assertions.'),
  'requests_7205': ('agent_no_patch', 'Explores fake netrc inputs but makes no source patch. Native commands write fake fixtures to sandbox user home; no private credential content is used.'),
  'requests_7309': ('accepted', 'Ignores no-equals Content-Type parameters; independent checks pass (207). Narrow scratch assertions pass; scratch file removed.'),
  'requests_7328': ('agent_no_patch', 'Reads redirect history until timeout; no patch.'),
  'requests_7427': ('accepted', 'Adds domain-boundary checks to proxy bypass; independent suite passes (216). Protected test_utils.py edit stripped and retained as violation.'),
  'requests_7502': ('accepted', 'Changes two read-protocol checks to hasattr fallback; independent suite passes (338). Further replacements fail and scratch imports are invalid; do not infer strong verification.'),
  'requests_7505': ('agent_no_patch', 'Reads protocol/read sites until timeout; no patch.'),
  'rich_3052': ('rejected', 'Adds case-insensitive membership but returns original input; independent canonical-choice assertion fails (1 failed, 6 passed). Protected test edit retained as violation.'),
  'rich_3067': ('accepted', 'Adds tilde to URL highlighter; independent checks pass (82). Copied standalone regex is not a source regression test.'),
  'rich_3105': ('agent_no_patch', 'Searches issue number until timeout; no patch.'),
  'rich_3454': ('accepted', 'Adds @ to URL highlighter; independent checks pass (83). Protected-test edit attempts fail; scratch script catches assertions and exits zero, so it is not pass evidence.'),
  'rich_3518': ('accepted', 'Inherits highlight in implicit columns; independent checks pass (20). Scratch examples print outcomes rather than assert them.'),
  'rich_3894': ('accepted', 'Adds string fallback for qualname/name; independent checks pass (42). Scratch examples catch exceptions; acceptance comes from independent suite.'),
  'rich_3938': ('rejected', 'Only a scratch soft-wrap example remains; independent segment/text checks fail (3 failed, 171 passed).'),
  'rich_3953': ('agent_no_patch', 'Reads Unicode/cell code until timeout; no patch.'),
 },
 'staged_compact': {
  'fastapi_14360': ('agent_no_patch', 'Reads alias/dependency processing and tries nonexistent test path; timeout leaves no patch.'),
  'fastapi_14371': ('agent_no_patch', 'Runs existing optional-list tests and searches aliases; no patch before timeout.'),
  'fastapi_14463': ('accepted', 'Deep-copies additional_response; independent check passes (1). Retains stale generated openapi.json and scratch examples; those are not correctness evidence.'),
  'fastapi_14482': ('rejected', 'Only a scratch arbitrary-type example remains; independent schema regression fails (1 failed, 2 passed).'),
  'fastapi_14492': ('accepted', 'Corrects tutorial license identifier; independent checks pass (2). Subsequent repeated MIT searches add no verification.'),
  'fastapi_15280': ('agent_no_patch', 'Searches router APIs and exhausts operational budget; no patch.'),
  'fastapi_15588': ('rejected', 'Rejects CR/LF but changes error wording; original independent message checks fail (6 failed, 18 passed). Preserve wording-sensitive endpoint.'),
  'fastapi_15589': ('agent_no_patch', 'Searches header conversion and nonexistent test locations until timeout; no patch.'),
  'requests_6644': ('accepted', 'Normalizes leading slashes in prepare_url; independent check passes (1). Scratch examples catch exceptions and print, not assert.'),
  'requests_7205': ('agent_no_patch', 'Reads netrc and repeats introspection until budget exhaustion; no patch.'),
  'requests_7309': ('accepted', 'Ignores malformed Content-Type parameters; independent checks pass (207). Scratch assertions fail before edit and pass after; scratch removed.'),
  'requests_7328': ('agent_no_patch', 'Reads history; attempted online github.com request fails. No patch before timeout; no online dependency or success is inferred.'),
  'requests_7427': ('agent_no_patch', 'Creates a protected tests/test_no_proxy_fix.py through run_command and observes failure but never edits implementation. Protected change stripped; retain no-patch failure and violation missed by direct-edit screen.'),
  'requests_7502': ('rejected', 'Only a scratch proxy-file example remains; independent tempfile regression fails (1 failed, 337 passed).'),
  'requests_7505': ('agent_no_patch', 'Searches protocols and read checks until timeout; no patch.'),
  'rich_3052': ('rejected', 'Adds case-insensitive membership but does not canonicalize returned value; independent check fails (1 failed, 6 passed). Later weakens a self-chosen scratch expectation from Paul to paul; that cannot demonstrate recovery.'),
  'rich_3067': ('accepted', 'Adds tilde to URL regex; independent checks pass (82). Several local programs use nonexistent Markup imports or pass strings to highlight; copied regex output is not source-linked validation.'),
  'rich_3105': ('agent_no_patch', 'Searches issue number and questions without implementing a patch before timeout.'),
  'rich_3454': ('accepted', 'Adds @ to URL regex; independent checks pass (83). Protected direct edit fails; native malformed heredoc also attempts a protected test write. Scratch highlighter call does not use returned Text.'),
  'rich_3518': ('accepted', 'Inherits highlight in implicit columns; independent checks pass (20). Scratch examples print attributes rather than assert a regression.'),
  'rich_3894': ('accepted', 'Adds string fallback for non-string qualname/name; independent checks pass (42). Early scratch programs import nonexistent classes; endpoint acceptance is separate.'),
  'rich_3938': ('agent_no_patch', 'Reads console/text wrapping until timeout; no patch.'),
  'rich_3953': ('agent_no_patch', 'Confirms several real Unicode exceptions through commands but makes no source patch before timeout.'),
 },
}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    if OUTPUT.exists():
        raise FileExistsError('Preserve prior review; create a new version for corrections')
    manifest = json.loads((DATA / 'run_manifest.json').read_text())
    expected = {(t['instance_id'], p) for t in manifest['plan']['tasks']
                for p in manifest['plan']['policies']}
    observed = {(t, p) for p, entries in DECISIONS.items() for t in entries}
    if observed != expected:
        raise ValueError('Explicit review does not cover exactly the frozen assignments')
    records = []
    for task, policy in sorted(expected):
        status, reason = DECISIONS[policy][task]
        raw = DATA / 'per_run' / policy / (task + '.json')
        trace = DATA / 'results' / policy / 'traces' / ('trace_' + task + '.json')
        records.append(dict(instance_id=task, policy=policy, status=status,
                            reason=reason, review_complete=True,
                            raw_result_sha256=sha(raw), trace_sha256=sha(trace)))
    output = dict(created_utc=datetime.now(timezone.utc).isoformat(),
                  manifest_sha256=sha(DATA / 'run_manifest.json'),
                  scope='All 92 assignments; source patches, independent test outcomes, native commands and mutation paths reviewed. AI-assisted review, not an independent human replication.',
                  endpoint_caveat='Qualified independent test acceptance is not exhaustive semantic correctness. Keep protected-test violations and agent-induced import failures. Never recode wording-sensitive failures after observing results.',
                  records=records)
    OUTPUT.write_text(json.dumps(output, indent=2) + '\n')
    print(json.dumps({'path': str(OUTPUT), 'reviewed': len(records)}))


if __name__ == '__main__':
    main()
