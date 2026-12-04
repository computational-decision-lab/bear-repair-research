# BEAR After the Holdout: A Post-Deadline Evaluation of Budgeted Repository Repair

**Research update v7 · 17 November 2026 · Not a Kaggle Paper Track submission**

## Abstract

BEAR began as a budget-aware repository-repair architecture intended to coordinate evidence gathering, patching, and verification for small Gemma agents. Its development-set results favored a compact two-stage workflow by one accepted patch, so a frozen evaluation compared that workflow with three controls on 23 previously unused, qualified issues. All four policies used Gemma 4 12B, one seed, the same temperature and task limit, and the same scored issue set. Fixed, adapted official-prompt, and staged-history policies each passed 9/23 issues; staged-compact passed 8/23. The preregistered primary difference was −1/23 (−4.35 percentage points), with an exploratory paired bootstrap interval of [−17.39, +8.70] points and exact two-sided McNemar p=1.0. This is neither evidence of superiority nor evidence of equivalence. Hash-bound review of 92 assignments attributed 34 of 57 failures to no submitted patch before budget expiry; other failures involved no repository-source fix, semantic or contract mismatch, and agent-induced source breakage. The verifier appeared in 13/23 compact and 10/23 history runs, often late. The selected architecture did not reproduce its expected holdout advantage, while the traces expose operational bottlenecks. A pre-registered thinking-budget factorial study was compiled and qualified but not launched; it has no outcome data. The v6 Kaggle paper remains a separate, deadline-frozen artifact.

## 1. Scope and research question

The original v6 Writeup was frozen before the 23-issue evaluation finished. This report adds results collected and reviewed after the Paper Track deadline. It does not retroactively insert them into v6 or imply that they were available at submission time. The public v6 paper and its review resources remain available at the project repository [1].

The question here is narrow: did the 12B staged-compact policy selected after repeated six-issue development rounds improve externally tested repository repair on a frozen new-task cohort, compared with a fixed single-agent workflow? We also report all other frozen policy arms, operational costs, phase activation, and reviewed failure mechanisms. The cohort measures one model and one sampling seed; it cannot establish broad generalization.

BEAR's original motivation was to treat repository repair as a sequence of decisions under a finite task budget. The proposed architecture iterated through native search, reading, editing, testing, and submission, with optional evidence and budget guidance. Earlier pilots showed that configured guidance could go unused, prompting comparisons of simpler tools and staged workflows. The holdout result is therefore an evaluation of delivered workflows selected during development, not a test of a calibrated value-of-information policy. No policy in this cohort implements or validates a calibrated repairability estimator or a global allocator across competition tasks.

## 2. Frozen design

The frozen cohort contains 23 qualified issues selected before any model outcome on these issues was inspected: eight from Rich, eight from FastAPI, and seven from Requests. The six repeatedly reused development issues were excluded. Eligibility used empty-patch and reference-patch controls plus workspace-source import checks; qualification is not agent repair performance. The selected compact candidate and primary contrast, staged-compact minus fixed, were recorded before the cohort ran [2, 3].

All four arms used `gemma-4-12b-it-qat-w4a16-ct`, seed 42, temperature 0.2, a 240-second per-task limit, and a configured 40-operation cap. All 92 policy-task assignments were retained and reviewed. The principal endpoint is acceptance by independent external issue checks after applying the submitted patch. Empty patches, invalid source, protected-test violations, and no-patch outcomes remain in their assigned denominators. The adapter's official-prompt arm is a project-matched prompt adaptation, not a reproduction of the complete official starter agent.

The compared workflows were:

- **Fixed:** one agent with the full competition tool set and a fixed system prompt.
- **Official-prompt adaptation:** a single-agent control using an adapted official prompt and its corresponding native tool subset.
- **Staged-history:** a drafting agent followed by a restricted verifier/submitter, with the longer handoff context.
- **Staged-compact:** the same two-phase structure with a compact handoff, selected because it passed 3/6 development issues versus 2/6 for fixed.

The last development-set difference is part of the selection history, not independent confirmation. The frozen cohort was run after that selection. Actual request audits found that nonempty tool declarations matched compiled schemas and that requests with tools carried the registered seed and temperature. This verifies configuration delivery; it does not show that the model used each tool correctly. The harness's configured native-call limit did not debit all Skill operations identically, so configured calls are not a complete measure of executed work [4].

For paired binary outcomes, we report the preregistered issue-level difference, 10,000-resample percentile bootstrap interval, and exact two-sided McNemar test. These issue-resampled intervals are exploratory. Tasks share three repository histories, so treating issues as independent may understate uncertainty. The test has low power for this sample and a nonsignificant result does not establish equivalence.

## 3. Repair outcomes

| Policy | Accepted | Rejected | No patch | Acceptance | Observed agent time* | Accepted per observed agent hour* |
|---|---:|---:|---:|---:|---:|---:|
| Fixed | 9/23 | 7 | 7 | 39.13% | 92.88 min | 5.81 |
| Official-prompt adaptation | 9/23 | 6 | 8 | 39.13% | 84.46 min | 6.39 |
| Staged-history | 9/23 | 6 | 8 | 39.13% | 84.62 min | 6.38 |
| Staged-compact | 8/23 | 4 | 11 | 34.78% | 85.70 min | 5.60 |

\*Observed agent time includes per-run setup and cleanup and excludes external patch validation and shared inference-server initialization. It is not official competition throughput.

| Paired contrast | Both pass | Neither passes | Control only | Candidate only | Difference | Exploratory 95% paired interval | Exact McNemar p |
|---|---:|---:|---:|---:|---:|---:|---:|
| Official-prompt adaptation − fixed | 8 | 13 | 1 | 1 | 0/23 (0.00 pp) | [−13.04, +13.04] pp | 1.0 |
| Staged-history − fixed | 8 | 13 | 1 | 1 | 0/23 (0.00 pp) | [−13.04, +13.04] pp | 1.0 |
| **Staged-compact − fixed (frozen primary)** | 7 | 13 | 2 | 1 | **−1/23 (−4.35 pp)** | **[−17.39, +8.70] pp** | **1.0** |

The selected compact workflow did not reproduce its development-set lead. Its acceptance was one issue lower than fixed, with two fixed-only outcomes and one compact-only outcome. The interval is compatible with both a meaningful deficit and a modest benefit. The correct conclusion is that this evaluation found no advantage; it cannot conclude equivalence.

Repository-specific counts underline the uncertainty and heterogeneity: compact versus fixed was Rich 4/8 versus 3/8, FastAPI 2/8 versus 2/8, and Requests 2/7 versus 4/7. The favorable Rich difference was offset by Requests, while FastAPI tied. Three repositories are too few for cross-repository inference.

Across the four arms there were 35 accepted, 34 no-patch, and 23 rejected assignments out of 92. These are repeated policy assignments over 23 issues, not 92 independent tasks. The complete assignment-level outcomes and discordant-pair identities are retained in the reviewed result record [3].

## 4. Budget, activation, and failure mechanisms

The staged agents did not reliably reach verification. The verifier was observed in 10/23 staged-history assignments and 13/23 staged-compact assignments. The first recorded verifier-model response occurred with a median 95.33 seconds remaining for history and 73.69 seconds for compact. This is an event after a model response, not the exact phase start. There were also 10 history and 8 compact assignments with both no observed verifier and a session timeout. Phase activation therefore does not establish that a meaningful independent check completed, and absence of a verifier cannot by itself be causally attributed to the workflow design [5, 6].

Hash-bound diagnostic classification of the 57 failed assignments found:

| Primary observed failure mechanism | Assignments | Share of failures |
|---|---:|---:|
| No submitted patch before budget expiry | 34 | 59.65% |
| No repository-source fix, scratch-only output, or localization failure | 12 | 21.05% |
| Semantic or contract mismatch | 8 | 14.04% |
| Agent-induced source breakage | 3 | 5.26% |

The classification summarizes reviewed outcomes; it does not recode them or establish causal effects. A repeated-identical-call argument signal (at least three repetitions) appeared in 30 failure records, tool errors in 40, independent contract failures in 25, and no nonempty patch in 35. These flags overlap. Argument equality is not proof that an action was useless, and the study did not experimentally intervene on repetition, edit timing, or test quality [7].

Review examples include repeated search or tool errors ending without a source patch; scratch reproducers that did not modify repository code; plausible edits that failed an independent behavioral contract; and three agent-caused import/syntax failures. One workflow handled an SSE newline case but produced different error wording than the frozen endpoint expected; this outcome is retained under the registered check and its wording sensitivity is disclosed. Some runs attempted protected-test edits; the scorer removed protected changes before evaluating source, and the attempts remain recorded as protocol violations. Local commands that only printed values, copied repository logic, or exercised the wrong API were not counted as external acceptance evidence [3, 7].

The observed operation profile is descriptive. Mean tool calls were 27.5 fixed, 26.7 official-prompt adaptation, 22.4 staged-history, and 30.0 staged-compact. Because the harness accounting differs for some Skill operations, these numbers do not demonstrate that one policy used less total compute. Similarly, accepted patches per observed agent hour include per-run setup/cleanup and exclude validation and shared model-server initialization; the apparent rates are not a competition-wide throughput comparison.

## 5. Main competition status

The available Kaggle status records show that the account's 12B baseline submission completed on 13 November with Public Score 0.05. A fixed-workflow 31B submission completed with Public Score 0.13, and a subsequent 31B early-source-delivery prompt variant also completed with Public Score 0.13; those 31B records were refreshed on 17 November [8, 9]. The second 31B submission did not exceed the first on the reported public score. Kaggle returned no private score for these records. Public scores cover only the public leaderboard subset and are not final hidden-set results.

These submissions do not alter the 23-task study: the latter is a local matched 12B architecture evaluation, whereas the public leaderboard comparison changes model size and evaluates Kaggle's public subset. The 31B score increase over 12B cannot be attributed to BEAR architecture, and equal public scores do not prove the two 31B packages equivalent on private tasks.

## 6. Limitations and interpretation

First, the cohort is small, single-seed, and restricted to three repositories. Shared repository history can induce dependence, and the simple issue-level bootstrap does not capture all cluster uncertainty. Second, the candidate was selected after repeated development on six reused issues. Freezing a separate cohort limits direct tuning on its outcomes but does not erase adaptive method search or winner's-curse risk. Third, the four-arm comparisons are not all independent confirmatory hypotheses; the frozen primary remains compact minus fixed, while other contrasts are descriptive.

Fourth, the evaluation endpoint is an independent external test suite, not exhaustive semantic correctness. The wording-sensitive SSE example illustrates that an endpoint can encode narrow expectations. Fifth, verifier activation is a coarse trace event, and the remaining-time measure occurs after a model response. Sixth, configured tool limits do not account uniformly for every operation in this harness. Seventh, the Kaggle public leaderboard supplies no private score in the records used here. Finally, the post-deadline report is not a formal Paper Track resubmission. These results should not be retroactively represented as part of the v6 deadline submission.

The strongest defensible finding is negative and operational: on this frozen cohort the selected compact two-stage workflow did not outperform fixed; most failures produced no accepted patch, and the verifier often failed to appear before timeout. The run records make these failures inspectable, but the sample does not justify a universal ranking of workflows or a claim that two-phase verification itself reduces repair success.

## 7. Next pre-registered study

The next already registered experiment is a 2×2 factorial comparison of workflow (fixed versus staged-compact) and per-response thinking budget (2,048 versus 256), using Gemma 4 12B on eight previously qualified issues from FastAPI and Rich. It assigns all four arms to each issue (32 total assignments), holds seed 42, temperature 0.2, task time, tools, output cap, and prompts fixed within the corresponding workflow, and changes only the thinking-budget factor. Its primary contrast is compact-256 versus fixed-256; three secondary contrasts and the interaction were specified in advance [10].

The registered preflight compiled all four configurations and checked the generation fields, but the GPU cohort was not launched: the log records that neither admission window had enough time buffer. Therefore this experiment has no model outcome data and must not be presented as completed. Its next use should retain every planned arm and task, audit the actual model requests, and report external acceptance, empty/no-patch rate, verifier activation, protected edits, observed time, and every contrast. It is a small exploratory mechanism study, not confirmatory evidence.

After that pilot, a confirmatory study should be newly registered before inference, include more independent repositories and multiple seeds, define a practically meaningful minimum effect, and calculate sample size from a stated paired-discordance assumption. The primary endpoint should remain qualified external acceptance with a nonempty source patch. Keep all model assignments, separate infrastructure failures from agent failures using a frozen rule, audit source import identity and test provenance, and report repository-cluster sensitivity. If the budget factor reduces latency but does not improve external acceptance, the conclusion should be about latency only. A subsequent intervention should target the dominant observed bottleneck—delivering a nonempty repository-source patch before budget expiry—against a strong fixed control; it should not be called a BEAR gain unless the independent endpoint improves.

## 8. Data, code, and version boundary

This update's source records are listed with SHA-256 hashes in [`evidence_manifest.json`](evidence_manifest.json). Assignment-level records bind decisions to raw-result and ATIF-trace hashes. The failure-mechanism labels are derived diagnostics; the reviewed acceptance status remains authoritative. The public v6 repository release contains the frozen paper and reproducibility resources [1]. No hidden evaluation data or private raw task repositories are added here.

The v6 artifact remains at its original revision and hash. This v7 update is a separate post-deadline research note, not an amended Kaggle Writeup, not a new submission, and not an official award-track result.

## References

[1] Computational Decision Lab. *BEAR: When Passing Checks Do Not Verify Repository Repairs*. Public v6 paper and artifact repository, 2026. https://github.com/computational-decision-lab/bear-repair-evidence

[2] Gemma 4 competition team. *Frozen 23-Issue Architecture Evaluation Plan*. Configuration `architecture_reserved23_v1.json`, frozen 12 November 2026. See the linked project artifact record.

[3] Gemma 4 competition team. *Reviewed Results for the Frozen 23-Issue Architecture Evaluation*. `reserved23_reviewed_analysis_v1.json` and `manual_reserved23_review_v1.json`, completed 13 November 2026.

[4] Gemma 4 competition team. *Actual Request Audit for the Frozen 23-Issue Evaluation*. `reserved23_request_audit_v1.json`, completed 13 November 2026.

[5] Gemma 4 competition team. *Observed Phase Budget for the Frozen 23-Issue Evaluation*. `reserved23_phase_budget_v1.json`, 13 November 2026.

[6] Gemma 4 competition team. *Workflow Activation Audit for the Frozen 23-Issue Evaluation*. `reserved23_activation_v1.json`, 13 November 2026.

[7] Gemma 4 competition team. *Hash-Bound Failure Mechanism Review for the Frozen 23-Issue Evaluation*. `reserved23_failure_mechanisms_v3.json`, 17 November 2026.

[8] Kaggle. *Google — The Gemma 4 Developer Agent Competition*, submission 58289658, completed 13 November 2026; Public Score 0.05. Completion record checked 13 November 2026.

[9] Kaggle. *Google — The Gemma 4 Developer Agent Competition*, submissions 58330973 and 58359851, completed 14 and 15 November 2026; each Public Score 0.13. Status refreshed 17 November 2026.

[10] Gemma 4 competition team. *Budget Factorial Evaluation Plan*, configuration `architecture_budget_factorial_v2_schedule.json`, registered 12 November 2026. Preflight passed; no GPU study was launched.

[11] Barr, Harman, McMinn, Shahbaz, and Yoo. *The Oracle Problem in Software Testing: A Survey*. IEEE Transactions on Software Engineering, 2015. https://doi.org/10.1109/TSE.2014.2372785

[12] Qi, Long, Achour, and Rinard. *An Analysis of Patch Plausibility and Correctness for Generate-and-Validate Patch Generation Systems*. ISSTA, 2015. https://doi.org/10.1145/2771783.2771791

[13] Smith, Barr, Le Goues, and Brun. *Is the Cure Worse Than the Disease? Overfitting in Automated Program Repair*. ESEC/FSE, 2015. https://doi.org/10.1145/2786805.2786825

[14] Huo and Clause. *Improving Oracle Quality by Detecting Brittle Assertions and Unused Inputs in Tests*. FSE, 2014. https://doi.org/10.1145/2635868.2635917
