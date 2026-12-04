# BEAR paired pilot and verification controls

The six-task selection, sampling, prompts, and controller contents remain
frozen. The Skill directory/config path was corrected from `bear_tools` to
`bear-tools` after a compilation failure and before any repair model call.
All runs use E4B without LoRA. Runtime corrections
are shared by fixed and BEAR policies and are recorded independently of policy
changes. This is an exploratory study, not a leaderboard score.

## Completed diagnostics

The native subprocess backend (`swegemma==0.2.11`) produced:

| Task | Empty-patch result | Imported target source |
| --- | --- | --- |
| fastapi_14479 | 4 failed | Workspace |
| fastapi_14962 | Collection error: inline_snapshot missing | Workspace |
| rich_2725 | 4 failed, 15 passed | Workspace |
| rich_3935 | 2 failed, 20 passed | Workspace |
| requests_7315 | 1 passed | Cached installation, outside workspace |
| requests_7433 | 337 passed, 1 skipped, 1 xfailed | Cached installation, outside workspace |

See `results/pilot/test_qualification_v2.json` for derived records and raw-result
hashes. Raw test outputs and public reference patches are retained privately in
`data/`, outside the research-package allowlist.

The backend places the repository root on `PYTHONPATH`, skips editable package
installation, and exposes host dependencies. Requests uses `src/requests`, so
those two PASS results do not test the intended source. This finding concerns
this development backend and runtime, not the official Docker scorer.

`scripts/sandbox_checks.py` prepends an existing `workspace/src` plus the workspace
root for each subprocess command. It edits no source or test file and applies
equally during inference and external verification. `environment_identity()`
records the Python version, distributions, cached dependency hashes, official
wheel names, and import-adapter hash.

Pilot v6 loaded weights on four L4s but did not reach API readiness because
FastAPI 0.141.1 and the metrics middleware were incompatible. It completed zero
repair trials. The replacement runtime pins FastAPI 0.128.0, and the test cache
adds inline-snapshot. Cache/source versions and startup failures are recorded
under `results/pilot/`.

Pilot v7 reached server readiness but all twelve agent initializations stopped
before inference because the Skill directory did not match its frontmatter
name. `results/pilot/packaging_revision.json` records the shared packaging fix
and verifies that prompt/controller bytes are unchanged. The runner now compiles
both agents and serializes actual tool declarations before starting vLLM.
Rebuilds stage a clean directory and preserve the old output as a backup.

## Completed paired inference: version 8

The server loaded on four L4s and became ready after 297.4 seconds. All 13
launch asset hashes match, and the environment matches qualification v5:
`717935cdc0acf5c6d34414a3897447128c50b0eb37dd039c481302fda4915868`.
Graph, embedding, snapshot, and model-config hashes are retained in
`results/pilot/startup_v8.json`.

| Task | Fixed | Adaptive prompt |
| --- | --- | --- |
| fastapi_14479 | Rejected, empty patch | Rejected, empty patch |
| fastapi_14962 | Rejected | Rejected |
| rich_2725 | Accepted | Rejected, empty patch |
| rich_3935 | Rejected, empty patch | Rejected, agent-created syntax error |
| requests_7315 | Rejected | Rejected |
| requests_7433 | Server failed before first model call | Accepted |

Five original complete pairs yield fixed 1/5 versus adaptive prompting 0/5;
paired difference −0.2, exploratory bootstrap interval [−0.6, 0.0], exact
two-sided McNemar p = 1.0. The other adaptive acceptance is unpaired and is
retained descriptively. No population-level advantage or equivalence follows.

None of the six adaptive runs invokes `run_skill_script`, `load_skill`, or
`list_skills`; neither policy uses the AST helper. The recorded policy instruction
matches the built prompt after removing outer whitespace. Compilation verifies
tool availability, but this pilot supplies no adviser-effect estimate. The
control policy is also only a delivered prompt, with observed workflow departures.

One adaptive `write_file` overwrites `rich/padding.py` with an indented fragment;
external verification fails while importing that changed source. It is a failed
repair, overriding the conservative automatic infrastructure classification.
One fixed run edits `tests/test_adapters.py` twice despite the prompt prohibition;
the harness removes those protected changes from the scored patch. The failed
trial and protocol violation remain in the report. Four submitted patches are
empty. Trace token counts are available even though the harness result's token
field remains zero; use the explicitly labelled trace-derived fields when needed.

The final fixed trial has zero model/tool calls and fails after the server's
recorded CUDA worker exception. `scripts/build_retry_kernel.py` constructs a
single-trial infrastructure retry from the exact v8 source. Its selection is
based on the zero-call failure, not repair success; policies, sampling, budget,
and shared runtime are unchanged. `results/pilot/retry_plan.json` records the
parent hashes. Preserve the original five-pair comparison as primary and label
any recovered six-pair comparison as sensitivity analysis.

The single retry completed and its source-only patch failed external verification
(336 passed, one behavioral failure). All frozen asset/input/environment hashes
match v8. `results/pilot/recovered_v8_analysis.json` reports six complete recovered
pairs, fixed 1/6 and adaptive 1/6: difference 0, exploratory interval [-0.5, 0.5],
exact McNemar p = 1.0. This is not equivalence evidence. Original five-pair
statistics are preserved; the retry's patch and trace have their own hash-bound
review. The recovery kernel and exact source are included with the companion.

## Qualification and analysis

`configs/analysis_plan.json` is the original plan. The environment qualification
supplement and its timestamp/hash appear in `configs/qualification_plan.json`
and `results/pilot/qualification_plan_freeze.json`. Both precede any repair result.

To qualify a task, the empty patch must fail behavioral assertions on workspace
source, and the public reference patch must pass the same verification. Reference
patches are supplied only to the CPU evaluation control, never an inference
agent. Collection faults or wrong imports exclude the task. Paired inference
must use the same environment fingerprint as the qualification controls.

After downloading the completed verification and GPU outputs:

```bash
python3 scripts/qualify_pilot.py data/qualified_controls --version VERSION \
  --output results/pilot/test_qualification.json
python3 scripts/review_pilot.py data/pilot_v8 --version 8 \
  --decisions results/pilot/manual_review_v8.json \
  --output results/pilot/trace_review_v8.json \
  --runs-output results/pilot/paired_v8.json
python3 scripts/analyze_pilot.py results/pilot/paired_v8.json \
  --qualification results/pilot/test_qualification.json \
  --output results/pilot/paired_analysis_v8.json
```

Review per-run patches, external test outcomes, and traces before citing any
repair result. Check model access stays within the allowed workspace. A harness
PASS with an empty agent patch is not credited as repair. Generic server
timeouts are not classified as agent budget exhaustion. Report missing and
excluded pairs, rather than converting them to behavioral failures.

The bootstrap interval and exact McNemar test are exploratory for six selected
issues. Shared repository histories and a single seed prevent a general
performance or cross-repository claim. End-to-end task duration includes external
verification, unlike the competition's agent-time allowance.
