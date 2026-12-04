# BEAR architecture revision: executable decisions before value estimation

The original six-task pilot did not execute the adviser. It remains a negative
activation result, not an evaluation of the gain/cost decision rule. These six
tasks are now development data. Their original frozen results are preserved.

The new experiment compares four candidates under E4B, seed 42, temperature
0.2, 240 seconds and 40 tool calls, using the same serving environment, harness,
source-import adapter and external verification. No LoRA is involved.

| Candidate | Change | Question |
| --- | --- | --- |
| fixed | Original frozen control | Reference workflow |
| concise | Short prompt, five native tools | Does a smaller interface help this model execute? |
| transaction | Skill-mediated search/read/edit/test/review; syntax-before-write; read-version checks | Does an executable editing protocol reduce destructive and empty patches? |
| active | Same transactional mechanism plus AST search, exact repeated-action checks, local verification reserve, failure-driven evidence | Does feedback and evidence control add value beyond editing mechanics? |

`architecture/runtime.py` executes within the standard sandbox via
`run_skill_script`. The transactional candidates omit native mutation and shell
tools, so the model must actually use the runtime to edit. This changes tool
affordances as well as instructions. It is an architecture comparison, not a
clean estimate of each guard's isolated causal effect. The runtime is not a
learned repairability model, and its local clock is not the authoritative harness
budget. A fresh local test can still be irrelevant to the hidden behavior.

The runtime checks complete-file syntax before atomically replacing source,
refuses edits based on an unread/stale version, protects tests/configuration,
and returns source-version-aware test status. Test/reproduction source mutation
is rolled back. These guarantees concern the operations exposed by this runtime;
they are not a general security proof or a guarantee of semantic correctness.

Twelve untouched issue IDs were frozen from three repositories using only
IDs/repository names, before new repair results. The CPU controls check empty
patch failure, public-reference success and import origin. A selected candidate
must be frozen before comparison with the fixed control on these tasks. Some
issues share repository history; twelve issues are not twelve independent
repositories. Any additional architecture tuning must treat previously observed
evaluation tasks as development data and allocate a new evaluation set.

All attempted candidates and failures are retained. The primary endpoint is
qualified external patch acceptance; positive/negative controls are never
provided to the agent. A positive heldout difference is an observed advantage,
not automatic evidence of statistical significance or generalization. Report
paired uncertainty, activation, invalid/empty patches, actual request tool schemas
and time separately. Do not select a favorable metric after seeing outcomes.

Inspection of `adk-eval-core==0.1.0` shows that its Skill code executor checks
the native budget and remaining time, but does not itself increment the native
tool-call counter. Thus the identical configured 40-call setting is not an
identical debit rule for all interfaces. Report actual ATIF workspace-operation
counts as well as the native counter; flag trials above 40 observed operations.
The authoritative equal resource in this comparison is the 240-second agent
time limit. Do not present unequal primitive work or a mismatched accounting
rule as a gain from the evidence policy.

The follow-up runner additionally measures the complete agent-sandbox phase,
including its setup and cleanup but excluding external verification, with a
symmetric observational timer around the unmodified harness method. The original
development run retains its original source and only provides a last-recorded
ATIF agent-time bound. Do not combine those different timing measures. The
observer does not alter agent assets, model requests, patches or verification.

Reproduction commands:

```bash
python3 -m unittest discover -s tests -v
python3 scripts/build_architecture_kernel.py --stage development
python3 scripts/build_architecture_kernel.py --stage qualification
```

The builders retain frozen build records and intentionally reject an existing
record. New revisions require new versioned records rather than overwriting a
failed attempt. All Kaggle runs are private and offline for inference. A kernel
marked RUNNING or COMPLETE is not itself evidence of a model repair.
