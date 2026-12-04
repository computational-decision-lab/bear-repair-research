# BEAR: Budgeted Evidence And Repair

BEAR is a research toolkit for studying repository-repair agents under task time limits. It packages a declarative coding agent, audits task and source evidence, runs frozen experiments, and checks submitted patches in an independent test environment. The goal is to distinguish a useful source repair from a plausible explanation, scratch-only change, stale test result, or empty patch.

The repository is not a hosted coding service, trading system, database application, or production repair product. It has command-line tools and offline experiment runners. Compute, model weights, evaluation data, and the competition harness are external dependencies.

As of 2026-12-04, the Gemma 4 competition submission windows have closed. Kaggle records the 12B baseline at 0.05 and two 31B submissions at 0.13 public score each. These scores do not establish that the BEAR workflow caused an improvement. The paired development studies below are separate experiments.

## System Context

```mermaid
flowchart LR
    Researcher[Researcher] --> BEAR[BEAR tools and experiment plans]
    Competition[Kaggle task data, snapshots, graphs, model mount] --> BEAR
    BEAR --> Agent[Declarative agent package]
    Agent --> Runner[Offline ADK and swegemma runner]
    Model[Local vLLM Gemma service] <--> Runner
    Runner --> Workspace[Task workspace and patch]
    Workspace --> Verifier[Independent patch verifier]
    Runner --> Records[Raw result and trace records]
    Verifier --> Records
    Records --> Review[Hash-bound review and paired analysis]
    Review --> Researcher
```

The evaluator, official data, and model are outside this repository. BEAR stages a private offline run on the competition platform, validates frozen assets before inference, and analyzes downloaded results afterward. There is no public HTTP API, database, message queue, persistent daemon, or independent deployment target.

## Architecture

```mermaid
flowchart TB
    subgraph Protocol[Experimental protocol]
        Qualification[Task and environment qualification]
        Plan[Frozen tasks, policies, order, limits]
        Qualification --> Plan
    end
    subgraph Package[Agent package]
        YAML[agent.yaml and eval_config.yaml]
        Prompt[Prompts and sampling]
        Skill[BEAR retrieval and adviser]
    end
    subgraph Execution[Evaluation run]
        Stage[Build and offline bootstrap]
        Compile[ADK validation and tool declarations]
        Inference[Sequential task runner]
        Patch[Workspace patch extraction]
        Verify[Fresh independent test environment]
        Stage --> Compile --> Inference --> Patch --> Verify
    end
    subgraph Evidence[Review and analysis]
        Hashes[Input, environment and asset hashes]
        Trace[ATIF traces and request audit]
        Decisions[Per-assignment review]
        Paired[Paired outcomes and runtime projection]
        Hashes --> Decisions
        Trace --> Decisions
        Decisions --> Paired
    end
    Plan --> Stage
    YAML --> Compile
    Prompt --> Compile
    Skill --> Compile
    Inference --> Trace
    Patch --> Decisions
    Verify --> Decisions
```

| Component | Responsibility | Implementation and boundary |
| --- | --- | --- |
| Qualification and audit | Test empty-patch/reference controls, source import origin, graph coverage, and environment identity before interpreting repair runs. | [`qualify_pilot.py`](scripts/qualify_pilot.py), [`audit_evidence.py`](scripts/audit_evidence.py), [`audit_snapshot.py`](scripts/audit_snapshot.py). Qualification is evidence about the evaluation setup, not agent accuracy. |
| Agent package | Declare model, tools, prompts, sampling settings, Skill scripts, and task limits. | [`submission/agent.yaml`](submission/agent.yaml), [`submission/eval_config.yaml`](submission/eval_config.yaml), and [`build_submission.py`](scripts/build_submission.py). |
| BEAR Skill | Retrieve Python symbols by lexical/AST overlap and optionally rank actions using a per-task heuristic. | [`bear.py`](submission/skills/bear-tools/scripts/bear.py). The adviser uses hand-authored priors and is not a calibrated probability or enforceable global scheduler. |
| Offline runtime | Materialize the package, validate declarations, start a local model server, and evaluate frozen assignments. | [`bootstrap_runtime.py`](kaggle/bootstrap_runtime.py), [`run_architecture.py`](kaggle/run_architecture.py), and [`stage_architecture_experiment.py`](scripts/stage_architecture_experiment.py). Requires Kaggle infrastructure and competition assets. |
| Review and analysis | Classify independent test outcomes, check source scope and artifact identity, and compare paired runs. | [`pilot_results.py`](scripts/pilot_results.py), [`check_architecture_identity.py`](scripts/check_architecture_identity.py), and [`analyze_main_time_budget.py`](scripts/analyze_main_time_budget.py). The analysis gate requires complete reviewed results. |
| Check diagnostics | Record whether a Python check executed against current and HEAD source and whether an assertion has a supported syntactic link to an observed call. | [`bearcheck` documentation](docs/BEARCHECK_PACKAGE.md). This is a bounded diagnostic, not a sandbox or semantic oracle. |

### Run Lifecycle

```mermaid
sequenceDiagram
    participant E as Experiment plan
    participant S as Stager
    participant K as Kaggle runner
    participant M as Local model server
    participant A as Agent and task workspace
    participant V as Independent verifier
    participant R as Reviewer and analyzer
    E->>S: freeze policies, assignments, input hashes
    S->>K: upload private offline experiment
    K->>K: install pinned cache and validate environment
    K->>M: load competition model
    loop Frozen assignments in registered order
        M-->>A: model response and tool calls
        A->>A: locate, edit, test and submit
        A->>V: source patch
        V-->>K: independent test result
        K->>K: persist raw result and trace
    end
    K-->>R: terminal run artifacts
    R->>R: identity checks, review, paired analysis
```

Each experiment is versioned in a new staging directory. The runner checks frozen model and asset identity, logs actual model request parameters and per-task phase duration, writes results as it progresses, and stops the server in a `finally` block. A collector waits for a terminal platform status before downloading. The collector currently has no automatic recovery if terminal download or identity verification fails; collection must then be retried manually without rerunning inference.

## Design and Evidence

### Correctness and data integrity

An accepted harness result alone is not sufficient for architectural analysis. The project separately checks for a non-empty repository implementation patch, independent test acceptance, a qualified task, a matching environment, and intact raw/trace assets. Review decisions bind to raw result and trace SHA-256 hashes. Incomplete or infrastructure-failed pairs remain visible and close the analysis gate.

The qualification process uses an empty-patch negative control, a passing public reference-patch control, and workspace-source import checks. Those checks reduce known evaluation errors but do not prove the external test suite is a complete semantic oracle.

### Observability

Run artifacts include:

| Artifact | Recorded evidence |
| --- | --- |
| `run_manifest.json` | Plan, model/runtime versions, task-file hash, environment identity, source and built-agent hashes |
| `architecture_runs.json` | One compact result per policy/task assignment |
| `per_run/<policy>/<task>.json` | Raw patch, test output, status, tool counts, elapsed time |
| `results/<policy>/traces/` | ATIF tool calls and observations |
| `model_request_audit.jsonl` | Tool declarations, request generation settings, request status and time |
| `agent_phase_metrics.jsonl` | Agent phase duration including per-task setup/cleanup, excluding external verification |
| review JSON | Per-assignment decision bound to the raw result and trace hashes |

Platform kernel state is the run health signal. There is no application health endpoint, alerting integration, or service-level dashboard.

### Performance methodology

The runner serializes frozen task assignments while the model server uses the platform's four-L4 tensor-parallel configuration. There is no horizontally scalable task queue or measured concurrent-throughput guarantee. Timing reports separate model startup, Agent phase, request calls, and independent verification. The official overall time budget and the per-task Agent limit are different clocks.

The 31B budget study used 23 public development issues and 10,000 bootstrap draws stratified by repository to project 120 sequential tasks. The estimated 95th-percentile totals were 7.48, 8.77, and 11.05 hours for 4-, 5-, and 8-minute limits. The 8-minute estimate had 1 of 10,000 draws at or above 12 hours. These estimates are not measurements of the hidden competition run and do not constitute a service SLO.

The CPU benchmark [`benchmark_runtime_cost.py`](scripts/benchmark_runtime_cost.py) measures source snapshot/fingerprint/search overhead only. It does not run Gemma, repair tasks, or establish end-to-end latency or throughput.

## Research Results

| Evaluation | Observed result | Interpretation |
| --- | --- | --- |
| Kaggle public submissions | 12B baseline 0.05; 31B fixed 0.13; 31B early-modification prompt 0.13 | Model size and prompt differ from baseline. No causal BEAR gain is established. |
| 12B frozen 23-issue holdout | Fixed 9/23; official-prompt adaptation 9/23; staged-history 9/23; staged-compact 8/23 | The selected staged approach did not outperform fixed. The paired interval is wide and includes a modest gain and a meaningful deficit. |
| 31B time-budget comparison | 4 minutes 12/23; 5 minutes 10/23; 8 minutes 11/23 | Neither longer budget achieved the registered net gain of two tasks. |
| 129-task localization audit | BM25 changed-module hit@10: 85/129 | This is retrieval coverage, not repair success. |
| `bearcheck` designed cases | 64 structured templates across supported, negative, and unsupported forms | These are related designed cases, not 64 independent repairs or an accuracy estimate. |
| Real-check replay | 10 retrospective invocations; no added contract certificates | Applicability was limited on the observed checks. This is an exposed-development replay, not a held-out accuracy estimate. |

The BEAR adviser was not called in the initial six-task adaptive pilot. No current experiment demonstrates that its budget decisions improve repair acceptance. LoRA training and cross-task global scheduling have not been implemented.

For details see the [v7 holdout report](revisions/20261117_v7/research_update.md), [v8 matched-prompt report](revisions/20261117_v8/research_update.md), [23-issue reviewed results](docs/RESERVED23_REVIEW_20261113_ZH.md), [31B budget analysis](results/main_time_budget_31b_final_analysis_20261201.json), and [competition status](docs/MAIN_COMPETITION_NEXT_STEPS_ZH.md).

## Capability Status

| Capability | Status | Constraint |
| --- | --- | --- |
| Graph/source audits and qualification | **Implemented** | Raw task data and repository snapshots must be acquired under competition terms. |
| Declarative agent packaging | **Implemented** | Package builds locally; official scoring requires the external evaluator. |
| Lexical/AST retrieval | **Implemented** | Python-only, token-overlap heuristic; no trained semantic retriever. |
| Per-task adviser | **Experimental** | Hand-authored priors, uncalibrated, advisory only, not globally budget-aware. |
| Hash-bound experiment runner and analysis | **Implemented** | Requires official model/data/dependency mounts and platform execution. |
| `bearcheck` partial execution diagnostics | **Partially implemented** | Supports a restricted syntax subset and conservatively abstains. Cannot decide semantic relevance. |
| Production service, REST API, database, auth system | **Not implemented** | The repository is a research CLI/experiment toolkit. |
| Automated backups, alerts, HA or crash-resume | **Not implemented** | Platform state and versioned artifacts support manual investigation only. |
| LoRA, calibrated repair model, global scheduler | **Planned research** | No trained model or validated implementation is included. |

## Getting Started

### Dependency-light local checks

Python 3.10+ and Git are sufficient for the evidence audit fixture and generic diagnostic demo. From the repository root:

```bash
python3 -m unittest discover -s tests -p 'test_evidence_audit.py' -v
python3 scripts/verify_results.py
python3 examples/assertion_contract_demo.py
```

The package builder needs PyYAML:

```bash
python3 -m pip install PyYAML
python3 scripts/build_submission.py --policy fixed --output artifacts/local_fixed
unzip -t artifacts/local_fixed.zip
```

Build the standalone diagnostic package:

```bash
python3 scripts/build_bearcheck_package.py --output /tmp/bearcheck-local.zip
bearcheck_dir="$(mktemp -d)"
unzip -q /tmp/bearcheck-local.zip -d "$bearcheck_dir"
(cd "$bearcheck_dir" && python3 -m bearcheck --help)
```

### Official data and offline evaluation

Raw data retrieval needs an installed Kaggle SDK and an account with competition data access. The client reads `KAGGLE_API_TOKEN` or `~/.kaggle/access_token`. It writes to `data/official/`, excluded from Git.

```bash
python3 scripts/fetch_competition.py --download tasks.jsonl HARNESS_README.md
python3 scripts/fetch_competition.py --group graphs
python3 scripts/audit_evidence.py
python3 scripts/verify_results.py
```

Full snapshot symbol-coverage reproduction additionally needs `snapshots/httpx_3672.tgz` and `snapshots/fastapi_14479.tgz`. The full historical ADK tests require Python 3.12, `adk-submission` 0.2.13, `google-adk` 1.36.1, `swegemma` 0.2.11, and their dependencies. There is no root requirements/lock file. `vendor/`, `.venv/`, official task data, and model weights are intentionally absent from the release. Several integration tests also require private historical traces/results and official task manifests; they are not clean-clone tests.

GPU experiments require an authorized platform account, current accelerator quota, offline model and data mounts, and the pinned CPU-built runtime cache. The staged runner uses sequential assignment order, hashes the actual mounted task file and writes terminal records under a versioned output directory. A session status alone is not a score. See [runtime reproduction](docs/PILOT.md) and [experiment reproduction](docs/ARCHITECTURE_REPRODUCTION.md).

## Reliability and Security Boundaries

- Runtime bootstrap verifies cached wheel hashes and creates an isolated Python 3.12 environment. The experiment runner records device/runtime identity, validates built-agent hashes and shuts down the model server in a `finally` block.
- Frozen schedules and complete-artifact checks prevent silent assignment drift. Agent failures are not automatically retried. Transient request retries are supplied by the external harness, not a BEAR-wide recovery controller.
- The result collector waits for terminal status and checks identity, but a failed download currently needs manual recovery. There is no alerting or automatic resume.
- Kaggle credentials must remain outside source, experiment packages and logs. Private tokens should be revoked if pasted into chat, code, shell history or artifacts.
- `bearcheck` runs supplied Python with the caller's permissions. It is neither a sandbox nor a security boundary. Use only trusted checks inside the separately configured workspace.
- The release repository is curated. It does not include official raw task content, hidden tests, source snapshots, raw model traces, wheelhouse binaries or credentials.

## Repository Map

```text
architecture/       Runtime and diagnostic implementations
configs/            Frozen plans, schedules and qualifications
docs/               Reproduction, design, results and evidence boundaries
examples/            Generic local demonstrations
kaggle/              Offline bootstrap, evaluator runners and kernel metadata
manuscript/          Paper source and selected figures
resources/           Bearcheck source package and generic reproduction helpers
results/              Allowlisted derived audit and analysis records
revisions/            Frozen paper and post-deadline research snapshots
scripts/              Build, qualify, stage, collect, review and analysis CLIs
submission/           Agent YAML, prompts, sampling and BEAR Skill
tests/                Unit, compiler-contract, trace and analysis tests
```

Results are curated, not copied wholesale from the development workspace. Some dated experiment documents preserve status as of their own timestamp; prefer the final hash-bound analysis for the 31B budget study and the v7/v8 reports for post-deadline research. The v6 paper is the frozen Paper Track artifact.

## Roadmap

1. Make the default test suite reproducible without private raw-run artifacts; isolate private-data integration tests behind an explicit target.
2. Make result collection resumable after download/identity failures and validate mounted task identity in the generic collector.
3. Add a reproducible dependency manifest for the local ADK test environment.
4. Reassess adviser activation with pre-registered multi-repository, multi-seed experiments before calibrating or training a repairability model.
5. Consider global task-budget scheduling or LoRA only after an independent repair-acceptance gain is established.

## Further Reading and License

- [Architecture experiments and interpretation](docs/ARCHITECTURE_EXPERIMENTS.md)
- [Reproduction and provenance](docs/ARCHITECTURE_REPRODUCTION.md)
- [BEARcheck scope and evidence](docs/BEARCHECK_PACKAGE.md)
- [Evidence contract](docs/EVIDENCE_CONTRACT_V1.md)
- [Data sources and terms](docs/SOURCES.md)
- [Frozen v6 paper](revisions/20261112_v6/kaggle_writeup.md) and [post-deadline v7 report](revisions/20261117_v7/research_update.md)

Original BEAR source, derived research records and manuscript material are licensed under Apache-2.0. Official competition data, model weights and third-party dependencies retain their own terms. See [LICENSE](LICENSE) and [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
