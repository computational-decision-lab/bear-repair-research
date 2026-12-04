# BEAR Matched-Prompt Pilot: Review-Complete Update

**Research update v8 · 17 November 2026 · Post-deadline, not a Kaggle Paper Track submission**

## Scope

This note reports the review-complete follow-up to v7. It does not modify the
deadline-frozen v6 paper or the v7 holdout report. The study asks a narrow
mechanism question: with Gemma 4 12B, tools, skills, sampling, environment,
and a 240-second task budget held fixed, does adding one advisory instruction
to submit a first source patch by 120 seconds change repair outcomes?

The two policies were run once on the same twelve qualified issues, six from
FastAPI and six from Rich. The twelve issues were frozen before this matched
build. All 24 raw per-run files and ATIF traces are retained. The completion
identity check passed and all runs use environment fingerprint
`717935cdc0acf5c6d34414a3897447128c50eb0b37dd039c481302fda4915868`.
The structured review was performed from the saved patches, runner records,
and traces by Codex; it is not a second independent annotator study.

## Registered contrast

The control is `matched_control`, the frozen original agent. The candidate is
`early_patch_matched`, byte-identical except for the registered instruction:

> Apply a minimal source patch by 120 seconds from task start. Reserve the
> final 45 seconds for a focused check and submission.

The evaluator does not enforce that sentence. First observed successful source
editing is therefore a mechanism endpoint, not a randomized hard deadline.
The primary endpoint is a nonempty repository-source patch accepted by the
independent external checks. Reproducer files, tests, protected files, and
scratch-only edits are not source repairs.

## Review-complete results

| Policy | Accepted | Rejected | No submitted patch | Acceptance |
|---|---:|---:|---:|---:|
| matched control | 2/12 | 4/12 | 6/12 | 16.67% |
| early-patch prompt | 3/12 | 5/12 | 4/12 | 25.00% |

The complete paired comparison has two both-accepted pairs, nine neither, no
control-only pair, and one candidate-only pair. The candidate minus control
acceptance difference is **+1/12 (+8.33 percentage points)**. The exact
two-sided McNemar p-value is **1.0**. An exploratory issue-resampled 95%
percentile interval is **[0, +25.00] percentage points**. This is a small,
single-seed mechanism pilot: it is compatible with a positive effect, but does
not establish superiority, statistical significance, equivalence, or hidden
task generalization.

The candidate had four no-patch outcomes versus six for control, a paired
difference of −2/12 (−16.67 percentage points). This reduction is descriptive
and is not itself evidence of a better repair rate. Two candidate assignments
with failed external tests submitted patches but had no observed successful
repository-source edit; they remain rejected rather than being recoded as
no-patch.

The companion v1 run is reported separately because it changed the prompt,
tools, and skills together. It accepted 1/12 for both arms, with the same
paired issue accepted by both; exact two-sided McNemar p=1.0. The joint
intervention produced five no-patch outcomes versus four for its fixed control.
Its candidate arm observed five source edits (three by 120 seconds and two
after), while control observed three, but this cannot identify which component
caused the timing or outcome pattern. The v1 result is therefore a joint
intervention diagnostic, not a matched prompt test and not evidence for a BEAR
architecture advantage.

## Timing and provenance audit

The timing audit joins each tool call to its observation by ATIF
`tool_call_id`, records the raw file hashes, and counts only successful native
or structured runtime edits in repository implementation paths. Shell writes
are retained as low-confidence candidates and are not promoted to source-edit
evidence.

| Policy | Observed successful source edits | First edit within 120 s | First edit after 120 s | No successful edit observed |
|---|---:|---:|---:|---:|
| matched control | 6 | 3 | 3 | 6 |
| early-patch prompt | 5 | 4 | 1 | 7 |

The advisory prompt was not a hard deadline: one candidate's first observed
source edit occurred at about 206.7 seconds. The timing pattern is consistent
with earlier editing, but it cannot by itself show that earlier editing caused
the extra accepted repair. Two candidate runs attempted to edit protected test
files (`tests/test_circular_router.py` and `tests/test_console.py`); those
attempts are retained as protocol violations and were not counted as source
repairs.

## Pre-registered next step

The v3 45-issue confirmatory queue was frozen before v2 outcomes: 29 FastAPI
and 16 Rich issues, balanced policy order, the same 12B model, one seed, 240
seconds per assignment, and 90 total assignments. Its launch gate required
review-complete identity plus candidate acceptance not lower than control and a
lower candidate no-patch count. The review-complete v2 satisfies that gate
(3 versus 2 accepted; 4 versus 6 no-patch), so the queue is eligible to launch.

Eligibility is not a result. The v3 run has **not** been launched because the
current machine's Kaggle SDK cannot authenticate: no `~/.kaggle/kaggle.json`
or accepted username/key pair is available. The existing local access-token
file is not accepted by the installed SDK. No GPU quota or hidden result is
being inferred from this blocker. Once valid Kaggle authentication and a
completion buffer are available, launch must use the frozen config and
schedule without changing tasks, prompts, budgets, or stopping rules.

## Evidence boundary

The immutable raw data are under `results/architecture_next_v2_remote/`.
Review decisions are in
`results/architecture_next_v2_manual_review_20261117.json`; the derived rows
used for analysis are in
`results/architecture_next_v2_reviewed_runs_20261117.json`; the statistical
output is
`results/architecture_next_v2_analysis_20261117.json`; and the ATIF timing
audit is `results/architecture_next_v2_trace_timing_20261117.json`. The v2
identity record remains an artifact-identity check and is not a comprehension
or repair-validity certificate. The companion v1 review and analysis are
`results/architecture_next_v1_manual_review_20261117.json` and
`results/architecture_next_v1_manual_analysis_20261117.json`.

