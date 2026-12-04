# BEAR source-bound check diagnostics, local artifact v2

This is a small Python/Git resource for inspecting behavioral checks during
repository repair. It ships helper v4, generic fixtures and source hashes.
It requires Python 3.10+ and Git, with no third-party Python dependencies.
Preparing this archive is not a public release or a competition submission.

## Run the example and independent fixtures

```bash
python examples/witness_demo_v2.py
python -m unittest discover -s tests -p test_witness_resource_v2.py -v
```

The example checks copied logic, unaffected API behavior, a real source defect,
and a direct repository-API exception before the final assertion. It repeats
identical check bytes after editing. The eleven fixture methods additionally
cover import faults, witness-local faults, initialization errors, timeouts,
source side effects and equal-size/equal-timestamp edits. These are diagnostic
checks, not eleven software issues repaired by a model.

## Use with a repository

Write an external Python script that imports and calls the repository's real
API, then asserts the desired behavior. Keep it outside the repository so the
check does not pollute the implementation patch. From the Git repository root:

```bash
python /absolute/path/to/architecture/witness_ledger_v4.py check /tmp/check.py
python /absolute/path/to/architecture/witness_ledger_v4.py recheck
python /absolute/path/to/architecture/witness_ledger_v4.py status
```

The packaged settings enable a HEAD comparison. The programmatic entry point is
`evaluate(root, state, witness, compare_baseline=True)`. It returns a JSON-ready
record and appends a hash-bound record to the caller's evidence directory.
`recheck` executes the last check's frozen bytes; changing the script produces
a different check identity. `status` reports whether current source still
matches the last observation.

| Status | What was observed |
| --- | --- |
| `disconnected_check` | No qualifying repository function call from a check call line |
| `not_demonstrated_sensitive` | Starting-source behavior did not establish the accepted failure condition |
| `behavior_still_fails` | Starting-source sensitivity is observed and current execution still fails |
| `sensitive_transition` | Identical check bytes fail on HEAD and pass on stable current source |
| `current_check_passed` | A current-only grounded check passes; no baseline claim |
| `check_execution_failed` | Import, syntax, timeout or runner failure blocks behavioral evidence |
| `source_changed_during_check` | Source changed while checking; freshness is invalid |

`baseline_failure_kind` distinguishes a check assertion from a direct
`repository_api_exception`. Import/syntax failures, import initialization and
check-local exceptions do not become direct API evidence. Exception origin in
a third-party dependency needs separate review. Raw child diagnostics, observed
source calls, check SHA256, source versions and elapsed time accompany labels.

## Limits

These are partial execution and sensitivity diagnostics. They do not decide
whether an assertion expresses the reported issue, establishes causality, or
predicts hidden-test acceptance. A real API call plus an unrelated assertion,
or a narrow check of the wrong requirement, can mislead the heuristic. Python
stack tracing can miss asynchronous and native-extension behavior.

The helper runs as ordinary code inside an existing sandbox. It is not itself
a security boundary, does not protect source from a malicious check, and does
not roll back side effects. Each paired execution extracts HEAD to a fresh
directory; build products, untracked generated assets and Git-dependent behavior
can differ. Use ordinary nonoptimized Python: optimized interpreters can remove
assertions. Child executions have eight-second limits.

Repository source is compiled from current bytes, avoiding stale bytecode on
same-size, same-timestamp edits. Dependency caches remain enabled. Whole-source
fingerprinting and fresh HEAD extraction cost time and space; measure these
costs in the actual target environment.

This version fixes a false negative in helper v3: a valid defect reproduction
can raise directly inside the real API before reaching the explicit assertion.
The original v3 resource and frozen model experiments remain separate and are
not silently updated. Real Requests/FastAPI replays and CPU compiler checks
support limited integration properties. They do not establish agent repair
superiority or universal diagnostic accuracy.

## Provenance and citation

`manifest.json` lists SHA256 and byte lengths for every payload. Generic source
and fixtures use the accompanying Apache-2.0 license. No model weights,
competition repositories, reference fixes, external tests, raw private traces
or credentials are included. `CITATION.cff` identifies this local software
version; add a stable public location only after an authorized release.

Original-to-fixed testing and coverage checks are established in Agentless and
SWT-Bench. This resource is an auditable implementation with specific limits,
not a claim to invent regression testing or a new semantic verification oracle.
