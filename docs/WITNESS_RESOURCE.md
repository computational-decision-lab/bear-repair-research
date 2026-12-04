# BEAR witness diagnostics: local research resource

The resource is a standalone Python helper for testing whether a purported
behavioral check executes repository code, detects a defect in starting source,
and remains fresh after editing. It requires Python 3.12+ and Git, with no
third-party Python packages. It is a private reviewable artifact; preparing its
archive does not publish it or constitute a Paper Track submission.

The current implementation is `architecture/witness_ledger_v3.py`. Older helper
versions remain in the main research workspace solely to preserve experimental
provenance. The resource archive ships the current implementation, a deterministic
demo, tests and source hashes, without private traces, datasets or credentials.

## Quick use

```bash
python examples/witness_demo.py
python -m unittest discover -s tests -p test_witness_ledger.py -v
```

Both commands run without a model, GPU, internet or official competition data.
The demo distinguishes copied logic, unaffected behavior and an original defect,
then reruns exactly the same assertion after editing. Its four expected labels
are implementation checks, not four repaired real software issues.

For a real Git repository, create an external Python witness that imports and
calls its actual API, with an explicit `assert` expressing desired behavior.
Place it outside the repository so its bytes do not pollute the patch. Run the
helper from the repository root:

```bash
python /absolute/path/to/architecture/witness_ledger_v3.py check /tmp/check.py
python /absolute/path/to/architecture/witness_ledger_v3.py recheck
python /absolute/path/to/architecture/witness_ledger_v3.py status
```

The packaged `bear_witness_settings.json` enables the HEAD comparison. A program
can also call `evaluate(root, state, witness, compare_baseline=True)` directly.
`recheck` uses the last recorded witness's frozen bytes. `check` with new bytes
creates a distinct witness hash: it does not count as the same-check repair.

## Feedback semantics

| Label | Meaning | What it does not establish |
| --- | --- | --- |
| `disconnected_check` | No qualifying repository function call was recorded from a witness call line | Every possible real invocation is detected |
| `not_demonstrated_sensitive` | HEAD did not fail an explicit witness assertion after recorded repository execution | The patch is wrong, or the check can never be useful |
| `behavior_still_fails` | A grounded check with demonstrated HEAD sensitivity still fails currently | Every failure is caused by the same defect |
| `sensitive_transition` | Same frozen assertion fails on HEAD and passes on current stable source | The assertion is relevant to the issue or hidden tests will pass |
| `current_check_passed` | Grounded current-only check passed | The defect was exercised on starting source |
| `check_execution_failed` | Import/syntax/timeout/runner fault prevented behavioral evidence | A behavioral regression or infrastructure exclusion |
| `source_changed_during_check` | Source fingerprint changed during check execution | Side effects were rolled back |

Raw child diagnostics, module origins, source-call sites, witness SHA256,
before/after source versions and observed wall time accompany the label.
`status` recomputes freshness. A later edit invalidates earlier evidence even
when file size and timestamp are unchanged. Repository Python source is compiled
from bytes to avoid reading stale bytecode; ordinary dependency caches remain.

## Limits that matter in research and deployment

This runs the witness as ordinary sandbox code with its full sandbox permissions;
it is not a sandbox or protection boundary. It does not roll back changes made
by a witness. Use it inside the repair sandbox and inspect reported side effects.
A fresh archive of HEAD is extracted for each baseline execution. That costs time
and space, can differ from a built working tree, and does not preserve untracked
generated assets. It never uses a reference fix or external evaluation label.

The trace heuristic records Python calls from source under the repository root
with a witness call line in the stack. It excludes tests and import-only frames,
but cannot fully establish causality. Multi-expression source lines and unused
helper calls can fool it; asynchronous execution without a witness frame and
native-extension behavior may be missed. The sample is Python-only. A call plus
an unrelated failing assertion is not proof of semantic relevance.

The check runs isolated, source-first subprocesses with eight-second limits.
Different initialization, dependencies or Git-dependent behavior can make the
HEAD control invalid. Such runs are not evidence of defect sensitivity. An
assertion removed under optimized Python, a swallowed error or a changed witness
requires separate scrutiny; this helper uses an ordinary nonoptimized interpreter.

The current model experiment has not established a repair-rate improvement.
The real Requests integration fixture demonstrates diagnostic distinctions and
overhead locally; it does not establish qualified runtime equality or broad
generalization. Credit regression testing and counterfactual checking as prior
practice. The study's prospective question is whether feedback changes agent
repair decisions enough to justify its budget cost.

## Reproducible provenance

`manifest.json` in the archive lists SHA256 and byte length for every payload
file. The ZIP contains original source and generic fixtures under the project's
Apache-2.0 license. Official model/data/harness access is not required to run the
demo, and no competition snapshot or reference answer is redistributed. Research
experiment versions and negative results remain in the full workspace separately.
