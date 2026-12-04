## Abstract

Repository repair requires choosing evidence and verification actions under a deadline. We present BEAR, a prototype with a task-budget adviser, evidence ledger, source-sensitive repetition detection, and AST fallback. Its gain scores are declared heuristics, not calibrated probabilities. Across 129 public Gemma 4 competition tasks and 127 distinct graphs, issue-only BM25 retrieves a reference-changed Python module in its top ten for 85 tasks; every changed module is represented in the inferred namespace for 106 tasks. Two source snapshots contain graph IDs for 798 of 809 synchronous functions but none of 139 asynchronous functions. Empty-patch controls find two apparent successes importing an installed package instead of workspace source in the development backend. A six-issue E4B pilot yields five complete pairs: fixed workflow accepts one patch, adaptive prompting none. Crucially, none of six adaptive runs invokes the adviser, preventing an evaluation of its decision rule. The artifact provides executable code, derived records, and reproducible statistics. Our findings motivate checking evidence, verification provenance, and policy activation before claiming budget-control gains.

## 1. Introduction

Software engineering agents must navigate repositories, form causal explanations, edit code, and check the result. These operations compete for limited inference time. A correct localization reached too late may leave insufficient time to produce and verify a patch. Conversely, a cheap patch based on incomplete evidence can fail its validation tests.

The Gemma 4 competition makes this constraint explicit: agents share a 12-hour execution allowance across tasks, including setup, while patch validation is excluded [1]. The official task-level time limit measures a different interval: the agent loop starts after sandbox setup. Optimizing one clock does not automatically optimize the other.

We study evidence acquisition as a decision problem. BEAR asks whether another search, code slice, or diagnostic test is worth its predicted cost, while preserving editing and verification time. We contribute an inspectable implementation, a source-checked evidence audit, verification controls, and a qualified paired pilot. We distinguish the desired repairability estimator from the implemented heuristic and its availability from actual invocation. These distinctions make a negative activation result informative without attributing it to an unexecuted algorithm.

## 2. Related work

SWE-bench evaluates patches against real repository issues [3]. SWE-agent shows that agent-computer interfaces affect repository navigation and repair [4]. Agentless offers a simple localization, repair, and validation pipeline, providing a useful alternative to increasingly complex orchestration [5]. Our fixed-workflow control is a small matched implementation, not a reproduction of these systems.

Fixer-Guided Localization scores candidate contexts using a frozen fixer's likelihood of a verified patch [6]. It directly motivates separating code that is changed from evidence needed for repair. BEAR does not claim to introduce that distinction or reproduce FGL training. It extends the intended decision scope to additional searches, tests, and stopping, but a trained extension remains future work.

Choosing computations by their expected improvement in decision quality is established metareasoning [7]. Our contribution is its concrete operationalization and auditing in a restricted developer-agent harness. A gain/cost rule alone is neither a new theory of metareasoning nor a generally optimal policy.

## 3. Decision framework and executable prototype

Let the state be $s_t=(I,E_t,H_t,P_t,b_t)$: issue, collected evidence, root-cause hypotheses, current patch, and remaining task time. Available actions include lexical search, AST retrieval, graph navigation, symbol-similarity search, reading, editing, testing, verification, and submission. The competition objective is

$$
\max_\pi\;\mathbb{E}\!\left[\sum_{i=1}^{N}Y_i\right],
\qquad T_{\rm setup}+\sum_i T_{i,\rm agent}\le B,
$$

where $Y_i$ is external patch acceptance and $B$ is the shared execution allowance. Unattempted tasks provide no accepted patch. The prototype implements task-level advice; the published `get_status()` response does not expose a global remaining-task count. We therefore do not claim that it implements the full allocation problem.

For task-level evidence acquisition, a desired estimator would predict the improvement in acceptance probability after an action and a subsequent repair policy:

$$
\widehat g(s,a)=\mathbb{E}[\Delta\widehat p_{\rm accept}\mid s,a],
\qquad q(s,a)=\widehat g(s,a)/\widehat c(s,a).
$$

Such estimates require outcome-based calibration on held-out trajectories. Model confidence and patch-file overlap do not supply that calibration. The released v0 substitutes explicit phase-specific priorities for $\widehat g$ and prior costs for $\widehat c$. Its output labels these values `uncalibrated_priority_v0`. It is an auditable heuristic instantiation, not a learned repairability model.

**Feasibility and stopping.** The adviser rejects exploratory actions when their predicted cost plus a reserve exceeds reported remaining time. Locate, repair, and recovery phases reserve 80 seconds for subsequent work; the testing phase reserves 35 seconds. Prior costs are 8 seconds for lexical/AST retrieval, 10 for graph navigation, 12 for symbol similarity, 15 for reading, 45 for editing, and 30 for testing/verification. These are disclosed design choices, not measurements or guarantees. The external harness enforces the actual four-minute task cap. If no positive-priority action is feasible, the adviser recommends inspecting and submitting the best available patch.

**Evidence and repetition.** The agent keeps hypotheses, supporting locations, counterevidence, and test outcomes in its context. The sandbox script logs reported phase, operation key, outcome, remaining time, and an independently computed source fingerprint. Two reported empty, unchanged, or erroneous repetitions of the same key at the same source revision suppress that exploratory action family. A source change permits a fresh check. This coarse suppression can also discard a useful query; it is an ablation target. Phase and outcome summaries are agent reports, not independently verified telemetry.

**Fallback and test feedback.** A source-only Python AST retriever indexes classes and both synchronous and asynchronous functions, returning locations rather than modifications. It handles malformed files without aborting the scan. A failed assertion prompts the agent to retain its expected/actual difference and inspect a distinguishing caller, boundary, or exception path. This is a structured prompting procedure, not an implemented Bayesian likelihood model. The adviser recommends actions through an ADK skill; it does not intercept or force every native tool call. Adherence must be measured from traces.

```text
observe issue, repository, and task budget
repeat until submission or the harness deadline:
    retain evidence, hypothesis, patch revision, and test result
    at an adviser checkpoint:
        remove predicted-infeasible and repeated exploratory actions
        rank remaining actions by declared priority / prior cost
    execute a useful feasible native action
    after a behavioral test failure, revise the hypothesis
inspect the diff, verify as time permits, and submit the patch
```

There is no optimality guarantee. If two evidence fragments each have zero immediate value but jointly enable a repair, a purely myopic rule may stop before acquiring either. We include this counterexample as an executable check. Similarly, underestimated costs can consume the intended verification reserve.

## 4. Experiments and provenance

**Public corpus.** We downloaded the official task manifest and graphs using the authorized Kaggle API on November 12, 2026. There are 67 FastAPI, 48 Rich, 13 Requests, and one HTTPX task. Two tasks reuse graph snapshots, yielding 127 distinct graphs. Every task has a corresponding graph file. Dataset and graph hashes are included in the audit artifact.

**Localization proxy.** Candidate modules are inferred from dotted graph definition IDs, removing enclosing class names and a leading `src` namespace. `__init__.py` labels map to their package. We group graph text by inferred module and rank it with BM25 ($k_1=1.5$, $b=0.75$), using only the problem statement. Ties break lexicographically. Evaluation labels are non-test Python paths changed by the public reference patch. Reference patches, test patches, and hints do not enter retrieval. A hit means that at least one changed module appears in the first $K$ candidates. This is not recall over causal root locations, proof that a context supports repair, or an acceptance metric. Missing or newly introduced modules can limit this proxy.

**Source checks.** We independently parse production packages in the `httpx_3672` and `fastapi_14479` source snapshots. HTTPX includes both `httpx` and `ahttpx`. Qualified class/function IDs derived from source ASTs are compared with graph node IDs. The check reads archive members without extracting executable content. It covers these snapshots and packages only.

**Paired repair protocol.** Six issues were selected by a deterministic SHA-256 ordering: two each from FastAPI, Rich, and Requests. `fastapi_15661` was excluded because its reference patch had been viewed during setup. The HTTPX singleton is outside this paired pilot. The comparison uses Gemma 4 E4B W4A16, no LoRA, seed 42, temperature 0.2, identical tool access, 40 tool calls, and four minutes per task. Policy order alternates by issue. Both conditions have the same AST helper; their policy prompts differ. We use the official subprocess development backend, separate patch verification, and ATIF traces. This single-seed comparison cannot establish generalization or isolate component effects. Failed starts are never counted as repaired tasks.

**Verification qualification.** Before attributing a PASS to repair, we run external tests with an empty patch, then with the public reference patch, and probe the target package's `__file__` in each sandbox. Reference patches are used only by the evaluation control. Eligible tasks must fail with an empty patch and pass with the reference, using workspace source. Missing dependencies, empty-patch successes, and unverified imports are excluded. Agent and qualification runs must share a recorded environment fingerprint. This supplement was recorded before any repair outcome; original prompts, controller, sampling, and task selection remain fixed.

## 5. Results

The completed corpus audit finds a gap between graph availability and evidence coverage. Although every task has a graph, only 123 have any reference-changed source module represented, and only 106 have every such module represented in the inferred namespace.

| Repository | Tasks | Any represented | All represented | Hit@1 | Hit@5 | Hit@10 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| FastAPI | 67 | 63 | 50 | 15 | 31 | 43 |
| Rich | 48 | 46 | 42 | 7 | 22 | 28 |
| Requests | 13 | 13 | 13 | 7 | 12 | 13 |
| HTTPX | 1 | 1 | 1 | 1 | 1 | 1 |
| Total | 129 | 123 | 106 | 30 | 66 | 85 |

The pooled hit@10 is 65.9%, but differs substantially between repositories. The HTTPX row is a single descriptive observation. We provide counts rather than treating overlapping repository snapshots as independent samples from an unseen population. The table does not establish that Requests issues are easier to repair.

![Issue-only BM25 changed-module hit rate. The vertical axis is a localization proxy, not patch resolution.](figures/localization_proxy.pdf)

Source checks identify a more specific representation gap:

| Snapshot and packages | Class IDs | Sync IDs | Async IDs |
| --- | ---: | ---: | ---: |
| HTTPX: `httpx`, `ahttpx` | 75/75 | 520/521 | 0/100 |
| FastAPI: `fastapi` | 123/123 | 278/288 | 0/39 |

All 100 asynchronous HTTPX definitions belong to `ahttpx`; that package's 37 class IDs and 202 synchronous function IDs are present. This makes a wholesale package-name mismatch an inadequate explanation. FastAPI graph node texts contain `async def` in 70 nodes despite the absent independent async IDs. Therefore, absent symbol IDs do not imply that all associated code is invisible: some code may be embedded in larger node texts. The demonstrated limitation is exact symbol addressability. The audit does not identify the graph builder's cause or measure the effect on accepted patches.

![Exact source-definition ID coverage in two base snapshots. Counts are printed above bars.](figures/definition_coverage.pdf)

The immediate engineering implication is to resolve symbols against current source and retain lexical/AST fallbacks. An empty exact-node lookup can reflect a representation limitation rather than disprove a root-cause hypothesis. It also cautions against using graph-call frequency as evidence that useful graph information was acquired.

**Empty-patch and import controls.** Of six frozen pilot tasks, three fail behavioral assertions with an empty patch, one FastAPI task cannot collect tests because `inline_snapshot` is absent, and both Requests tasks pass. Import probes show that the Requests runs load the cached installation's `requests/__init__.py`, outside the workspace; FastAPI and Rich load workspace packages. The inspected subprocess backend prepends only the workspace root to `PYTHONPATH` and skips editable installation, leaving Requests' `src/requests` unaddressed. These two successes cannot measure agent repair. We release a development adapter that prepends existing source roots and applies identically to both policies and verification, alongside dependency and import checks. These findings concern our subprocess environment and do not establish a defect in the official Docker scorer.

With source precedence and the completed dependency cache, all six empty patches fail and all six reference patches pass, with workspace imports confirmed in both controls. An intermediate environment still lacks `ujson` and `orjson`; its FastAPI failure is excluded rather than scored against an agent.

| Environment | Valid negatives | Empty PASS | Reference PASS | Source imports |
| --- | ---: | ---: | ---: | ---: |
| Native subprocess | 3/6 | 2/6 | Not run | 4/6 |
| Corrected, partial | 5/6 | 0/6 | 5/6 | 6/6 |
| Corrected, complete | 6/6 | 0/6 | 6/6 | 6/6 |

**Repair and activation pilot.** Both agents compile with the same 13 tool declarations. Recorded system instructions match the built prompts after removing outer whitespace; runtime fingerprints match the controls. The original outcomes are:

| Task | Fixed | Adaptive prompt |
| --- | --- | --- |
| fastapi_14479 | FAIL, empty | FAIL, empty |
| fastapi_14962 | FAIL | FAIL |
| rich_2725 | PASS | FAIL, empty |
| rich_3935 | FAIL, empty | FAIL, syntax |
| requests_7315 | FAIL | FAIL |
| requests_7433 | Infrastructure | PASS |

A CUDA worker failure prevents the final fixed trial's first model call, excluding that original pair. Across five complete pairs, acceptance is 1/5 fixed versus 0/5 adaptive: difference $-20$ percentage points, exploratory paired-bootstrap 95% interval $[-60,0]$, exact two-sided McNemar $p=1$. These tiny-sample statistics establish no general advantage. The unpaired adaptive PASS is reported without crediting it as a paired win.

A separate server restart recovers only that zero-call trial, preserving prompts, model, sampling, budgets, and environment. Its nonempty patch fails external verification. The recovered six-pair sensitivity analysis yields 1/6 for each policy: difference 0 points, exploratory 95% interval $[-50,50]$, McNemar $p=1$. This is not evidence of equivalence; the original five-pair analysis remains primary.

None of six adaptive runs calls the adviser; neither condition calls the AST helper. Thus this measures the delivered prompt policies, not the adviser's efficacy. Four submitted patches are empty. One source overwrite introduces an `IndentationError`, counted as a failed repair rather than an environment exclusion. A fixed-policy run also edits a test; the harness removes protected changes before scoring. Trace review exposes these departures from the intended workflow.

Code, derived records, and provenance accompany the [companion notebook](https://www.kaggle.com/code/colinwangasia/gemma-bear-evidence-audit-reproduce). It independently recomputes corpus audits and recomputes pilot statistics from released outcomes; it does not independently rerun inference. Raw reference patches and test output are not redistributed.

## 6. Limitations and next evaluation

The pilot establishes no budget-control benefit because the adviser was never invoked. Runtime qualification, compilation, and actual activation are separate requirements. Released records retain startup failures, original outcomes, and reviewed classifications. Local implementation checks are not an agent benchmark.

The corpus audit uses changed-file labels, which can omit useful evidence and penalize alternative correct repairs. Definition-based module inference can omit data-only files and is not a full inventory of graph-addressable files. Newly introduced modules also need not appear in a base-snapshot graph. The source checks cover two snapshots, not all 127 graphs. BEAR v0 uses hand-set priorities, agent-reported state, and soft recommendations; it has no calibrated repairability estimator or global allocator. A matched pilot compares the full policy package, not the independent causal contributions of scoring, feedback, and stopping.

The next evaluation must ensure adviser activation before testing its value. Larger repeated runs, repository-held-out calibration, and component ablations are needed before asserting improved repairability or efficiency. End-to-end task duration includes external verification and cannot directly measure competition passes per agent-hour. Training a LoRA now would introduce another variable.

## 7. Conclusion

BEAR makes evidence acquisition and verification costs explicit in an executable prototype. Graph-file availability does not ensure symbol coverage; apparent test success does not ensure workspace provenance; and a configured adviser need not execute. These measured distinctions provide a reproducible foundation for studying budget-aware repair without claiming an unobserved performance gain.

## References

[1] Markowitz et al. *Google — The Gemma 4 Developer Agent Competition*. Kaggle, 2026. https://www.kaggle.com/competitions/gemma-4-developer-agent

[2] Markowitz et al. *Google — The Gemma 4 Developer Agent Paper Track*. Kaggle, 2026. https://www.kaggle.com/competitions/gemma-4-developer-agent-paper

[3] Jimenez et al. *SWE-bench: Can Language Models Resolve Real-World GitHub Issues?* ICLR, 2024. https://arxiv.org/abs/2310.06770

[4] Yang et al. *SWE-agent: Agent-Computer Interfaces Enable Automated Software Engineering*. 2024. https://arxiv.org/abs/2405.15793

[5] Xia et al. *Agentless: Demystifying LLM-based Software Engineering Agents*. 2024. https://arxiv.org/abs/2407.01489

[6] Hennara et al. *Let the Fixer Decide: Training a Code Localizer from the Fixer's Likelihood*. 2026. https://arxiv.org/abs/2611.12164

[7] Hay, Russell, Tolpin, and Shimony. *Selecting Computations: Theory and Applications*. UAI, 2012. https://arxiv.org/abs/1207.5879
