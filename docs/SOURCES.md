# Checked sources

Accessed 2026-11-12. Manuscript claims use primary sources or generated measurements.

| Source | Use | Verification |
| --- | --- | --- |
| https://www.kaggle.com/competitions/gemma-4-developer-agent | Allowed models, tools, 12-hour execution allowance | User-provided overview; official API metadata and official HARNESS_README downloaded |
| https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/overview/submission-requirements | 3,000 words, Writeup, rubric, deadline, required Submit | Full official page retrieved through agent-reach web read; API deadline and separate entry status checked |
| https://www.kaggle.com/code/ryanholbrook/getting-started-gemma-4-developer-agent | Offline bootstrap, serving and evaluation API | Notebook v3 downloaded using official Kaggle SDK |
| https://arxiv.org/abs/2310.06770 | SWE-bench | Primary abstract and identifier read |
| https://arxiv.org/abs/2405.15793 | SWE-agent | Primary abstract and identifier read |
| https://arxiv.org/abs/2407.01489 | Agentless | Primary abstract and identifier read |
| https://arxiv.org/abs/2611.12164 | Fixer-Guided Localization | Primary abstract read; v1 submitted 2026-11-09 |
| https://arxiv.org/abs/1207.5879 | Metareasoning | PMLR primary proceedings entry and bibliographic record checked: https://proceedings.mlr.press/r10/hay12a.html |

No headline result from another entrant is represented as our own. The manuscript does not rely on unverified Chronos scores, leaderboard fluctuations, or an unspecified “How Should Agents See Code?” reference.

Official public task manifest SHA-256: `e4b3fd60f69dbc2b9213e54eeb9636db78aefe92c1d06269d73d9f5f8f3c8ad6`.

All 127 graph hashes: `results/evidence_audit/graphs.json`. Snapshot hashes and matched/missing source IDs: `results/evidence_audit/source_snapshot.json` and `fastapi_14479_source_snapshot.json`. Kaggle independently recomputed these results: `results/reproduction_verification.json`.

The local-backend import finding is measured by the private CPU verification
kernel, version 2. Derived counts, import origins, and raw-output hashes are in
`results/pilot/test_qualification_v2.json`. Its mechanism was checked against the
installed official `swegemma==0.2.11` wheel's subprocess and container-setup code;
the two inspected source-file hashes are in `results/pilot/environment_audit.json`.
This is a finding about the development backend with our runtime, not a claim
about the official Docker scorer. `docs/PILOT.md` describes the controls and the
pre-outcome qualification supplement.

GPU pilot v8 reached inference readiness on four L4s and produced eleven repair
trials plus one zero-model-call connection failure following a CUDA worker error.
Runtime and all 13 frozen asset hashes match the launch/control records.
`results/pilot/startup_v8.json` contains the input/runtime provenance;
`manual_review_v8.json` binds reviewed outcomes to raw-result and trace hashes.
The original five complete pairs yield fixed 1/5 and adaptive prompting 0/5.
All six adaptive traces contain no adviser invocation, so these results do not
measure the decision rule's efficacy. One destructive source overwrite is counted
as rejection, not excluded as infrastructure. The infrastructure retry plan
retains the original primary comparison and targets only the trial with no model
call.

The single-trial recovery kernel completed with the same frozen source, input,
and environment hashes. Its fixed-policy source patch failed external checks.
`recovered_v8_analysis.json` reports the supplementary six pairs (1/6 each,
95% exploratory difference interval [-0.5, 0.5]); original five-pair analysis is
unchanged. Review provenance: `manual_review_retry_v1.json` and
`recovered_v8_provenance.json`.
