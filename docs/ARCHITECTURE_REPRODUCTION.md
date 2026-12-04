# Architecture experiments: reproduction and provenance

The original paper/pilot archives are frozen historical artifacts. The live
workspace also contains subsequent exploratory architecture search. Do not
interpret original archive reproduction as reproduction of later agent results.
The completed v2 matched-prompt pilot observed 3/12 versus 2/12 accepted
repairs, but its exact paired test is p=1.0 and it does not establish an
architecture advantage. Kaggle accepted the eligible 45-issue v3 confirmation
on 2026-11-18 at 02:48:58 UTC: [private experiment](https://www.kaggle.com/code/colinwangasia/gemma-bear-confirmatory-v3),
version 1, status `RUNNING` at 2026-11-18 03:02 UTC, recorded in
`results/architecture_next_v3_running_status_20261118.json`. The system Python SDK uses the existing
local token successfully; the earlier authentication-blocked conclusion is
corrected in `results/architecture_next_v3_launch_status_20261118.json` while
historical snapshots remain unchanged. No v3 repair results are available yet.

## Dependencies and implementation checks

Core corpus/trace/statistics scripts use Python's standard library. Agent
builders require PyYAML. The full test suite also compiles real ADK agents and
requires the competition's `adk-submission` 0.2.13, `google-adk` 1.36.1 and their
dependencies. The prepared local `.venv` uses Python 3.12.15. It is a local test
environment, not the complete GPU serving environment or a distributed binary.

```bash
.venv/bin/python -m unittest discover -s tests -v
```

At the corrected source-bound witness freeze, 69 checks pass, followed by the
two real-ADK transport/permission checks for the corrected helper. These cover source
preservation, stale verification, transport, phase permissions, actual ADK
transitions, ambiguous observations and selection logic. None is an issue repair
score. GPU trials must independently complete inference and external validation.

For GPU reproduction, use the offline caches/bootstrap described in `PILOT.md`.
Kaggle dependency/model/data access is required. Private cache kernels are not
publicly reusable artifacts: reproduce cache construction under your own account
before running the frozen sources. Never copy credentials into an agent archive.

## Frozen sources and launch records

Each `configs/architecture_*.json` plan names the model, policies, issues, shared
time/call limits and interpretation. Each staged `kaggle/architecture_*/` folder
contains the exact experiment source, private metadata and `asset_hashes.json`.
Old sources must not be rebuilt over after outcomes. Actual Kaggle slugs can
differ from requested metadata IDs; use the response in the corresponding launch
record under `results/architecture_v1/`.

New future experiments can be staged, then privately launched, with:

```bash
python3 scripts/stage_architecture_experiment.py --help
python3 scripts/kaggle_experiment.py --help
```

The v2 review-complete audit can be reproduced without inference:

```bash
python3 scripts/build_reviewed_matched_runs.py results/architecture_next_v2_remote/architecture_runs.json \
  --review results/architecture_next_v2_manual_review_20261117.json \
  --output results/architecture_next_v2_reviewed_runs_20261117.json
PYTHONPATH=. python3 scripts/analyze_matched_prompt.py results/architecture_next_v2_reviewed_runs_20261117.json \
  --plan configs/architecture_next_v2.json \
  --qualification results/architecture_v1/public_qualifications_v1.json \
  --output results/architecture_next_v2_analysis_20261117.json
python3 scripts/check_v3_gate.py \
  --identity results/architecture_next_v2_identity_20261117.json \
  --review results/architecture_next_v2_manual_review_20261117.json \
  --analysis results/architecture_next_v2_analysis_20261117.json
```

The v3 staged kernel is frozen at `kaggle/architecture_next_v3_confirmatory/`.
Its embedded plan contains all 45 policy-order assignments, bound to
`results/architecture_next_v3_confirmatory_schedule.json`; the runner fails
before inference if any task assignment is missing or malformed. Its Kaggle
metadata is private and offline. Its accepted launch is recorded in
`results/architecture_next_v3_launch_20261118.json`; use that response's actual
slug rather than the requested metadata ID. Do not launch a duplicate or push
another version to that slug while the read-only collector is watching it.
Collection details are in `results/architecture_next_v3_watcher_20261118.json`;
the collector downloads terminal artifacts and checks identity only. All 90
assignments still need review after completion, including agent failures. A
session status does not establish completed model requests, validation success
or a score.

Launching a frozen experiment is distinct from publicly releasing a resource or
submitting a competition entry. There are at most two GPU sessions at once.

## Qualification and outcome analysis

The canonical current qualification file is
`results/architecture_v1/expanded_qualifications_v1.json`. It merges original,
replacement and extension controls with one environment fingerprint. Eligible
issues require an empty-patch failure, passing public reference control, workspace
source imports and matching inference/validation environment. Those checks do
not prove complete semantic fidelity of an external oracle.

Download complete output into a new versioned directory. Review patches,
external tests and relevant executed commands, then write a completed decision
for every assignment bound to its raw-result and trace SHA256. The reviewer is
identified explicitly; Codex inspection is not independent human assessment.
Run the analysis/audits against that directory and qualification file:

```bash
python3 scripts/architecture_review_packet.py --help
python3 scripts/analyze_architecture.py --help
python3 scripts/check_architecture_identity.py --help
python3 scripts/check_request_audit.py --help
python3 scripts/protocol_activation.py --help
python3 scripts/workflow_activation.py --help
```

Actual request logs establish tool delivery and sampling. Actual script JSON
establishes runtime activation. Actual phase authors establish phase activation.
A candidate pytest/assert command is only a review aid. Check the assertion's
relevance, import origin, collection/execution outcome and source changes after
it before calling it valid behavioral verification. Shell edits can bypass
edit-tool tracking; the trace audit is not a complete source-version ledger.

Count all assigned agent failures. Correct agent-induced syntax/import faults
to rejection, not infrastructure. Retry only identified pre-model infrastructure
faults without changing assets, retaining original results and labeling recovery
statistics separately. Do not pool reused development issues or different time
limits as independent repair samples.

## Selection and new-task protection

The two registered sequential model rounds must both complete and be reviewed:

```bash
python3 scripts/select_sequential_candidate.py --help
python3 scripts/select_architecture_candidate.py --help
```

The former implements the cross-model ranking after strict within-model
improvement over both controls; it does not infer an architecture gain from a
larger base. The latter freezes a qualifying candidate, exact built-agent hashes,
strong controls, environment and the preselected new tasks. Include the extension
plan and expanded qualification to evaluate all 23 reserved tasks together.

The preparation-only backup is registered but unlaunched. Its launch condition
requires neither registered sequential model round to supply an eligible staged
candidate. It must beat fixed, official adaptation and guarded, rather than only
activate installation. Keep the backup's status separate from completed trials.

A later source-bound witness experiment adds a matched current-only versus HEAD
comparison. Its source-identical CPU preflight passes. A recorded scheduling-only
amendment permits parallel development inference while 12B sequential is still
running; no new-task inference or new model outcome preceded that amendment.
`docs/WITNESS_EXPERIMENT_DESIGN.md` records the endpoint, mechanism limits and
expanded pre-outcome selection pool. Use `scripts/select_architecture_pool.py`
for final pool ranking, then `select_architecture_candidate.py` to freeze the
unique new-task candidate. The original sequential selector still determines
whether the conditional primed fallback must run; its selected entry alone is
not a final cohort freeze after this amendment.

One selected cohort can be allocated before inference across two GPU sessions
using `scripts/shard_architecture_plan.py`. This requires an already frozen
selection and uses task-index modulo shard count. `merge_architecture_shards.py`
requires every shard and every assigned trial; it verifies identical environment,
agent bytes, embedded non-plan execution assets, actual source assets and
compiled declarations. Original per-run/trace bytes are copied unchanged.
Request indices are renumbered only in the derived aggregate, with original
indices/shard identities and original request logs retained. All 23 issues form
one endpoint, not two opportunities to select a favorable batch. The selected
12B compact candidate and all four policies were frozen before the two
`architecture_reserved23_v1` shards were staged and launched at about 13:31 UTC
on 2026-11-12. This cohort is in progress; neither shard alone is a result.

New-task results must not tune the frozen method. Report all task groups,
failures, paired uncertainty, per-repository sensitivity and observed agent time
including setup, separately from external validation. A positive small-sample
difference is an observed advantage; it is not automatically statistically
supported, generalizable, or a predicted leaderboard/award outcome.
