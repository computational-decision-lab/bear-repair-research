# BEAR assertion contract: a narrow diagnostic resource

This standalone Python/Git resource helps a repair agent inspect whether a
passing reproducer supplies specific mechanical evidence. It extends the
frozen witness-v4 diagnostic with assertion execution and a small syntactic
backward slice. It is an optional tool, not a sandbox or a correct-patch oracle.
Prepared for review; not a public release or a formally submitted Writeup.

## Quick start

Python 3.10 or newer and Git are sufficient; no downloads, models, credentials
or competition access are needed for the example and synthetic study.

```bash
python examples/assertion_contract_demo.py
python -m unittest discover -s tests -p test_assertion_contract.py -v
python scripts/run_evidence_conformance.py --output results/my_conformance.json
```

For your own Git repository, place an explicit Python assertion script outside
the repository, importing its actual API. Then run:

```bash
python /path/to/architecture/witness_contract_v1.py /tmp/check.py \
  --repository /path/to/repository --state /tmp/my-check-evidence
```

Programmatic API:

```python
from pathlib import Path
import importlib.util

path = Path('/path/to/architecture/witness_contract_v1.py')
spec = importlib.util.spec_from_file_location('bear_contract', path)
contract = importlib.util.module_from_spec(spec)
spec.loader.exec_module(contract)
record = contract.evaluate(Path('/path/to/repository'),
                           Path('/tmp/my-check-evidence'), Path('/tmp/check.py'))
print(record['mechanical_certificate'], record['semantic_relevance'])
```

Each invocation uses an isolated v4 module instance. It freezes check bytes,
checks workspace source freshness and runs identical checks on current and HEAD
source in subprocesses. Records are JSON objects; `contracts.jsonl` is an
append-only record in the caller's chosen state directory. No reference patch
or external acceptance label enters this API.

## What the added contract observes

A `mechanical_certificate=true` requires the existing fail-to-pass/source/freshness
conditions plus an executed, nonliteral explicit assertion with a syntactic
dependency path to an observed repository-call line. Supported script forms are
imports, straight-line name assignments/aliases, standalone calls and assertions.
User-defined helpers, loops, branches, reflection and mutation forms cause an
abstention on the added certificate. Source order matters: reassigning a name
does not change the earlier value stored in an alias.

In addition to v4 diagnostics, the output contains:

| Field | Meaning |
| --- | --- |
| `schema` | Versioned record identifier, `bear-check/assertion-contract/v1` |
| `legacy_status` | Unmodified interpretation of the source-bound behavior check |
| `assertion_contract` | Supported shapes, executed assertions and syntactic linkage |
| `mechanical_certificate` | Whether this narrowly defined obligation was observed |
| `semantic_relevance` | Always `unassessed`; this resource cannot infer user intent |
| `child_executions` | Child status and measured elapsed seconds |
| `witness_sha256`, source versions | Check and source identities from v4 |

`assertion_link_unproven` means a legacy transition was observed but the added
assertion contract was not established. It does not mean the patch is wrong.
Current-only mode never establishes a starting-version transition.

## Registered diagnostic comparison

`configs/evidence_contract_conformance_v1.json` freezes four typed-return
families and sixteen templates before running the complete 64-case matrix.
These are designed related fixtures, not 64 independent projects or an estimate
of how often real agents fail. All outputs and templates are retained.

The local run obtains:

| Category | Cases | Exit zero | Source call + exit zero | Frozen v4 transition | Added assertion contract |
| --- | ---: | ---: | ---: | ---: | ---: |
| Supported positives | 16 | 16 | 16 | 16 | 16 |
| Explicit mechanical negatives | 36 | 28 | 24 | 16 | 0 |
| Known limits / unsupported forms | 12 | 12 | 12 | 12 | 8 |

The last row must stay visible: a check of the wrong requirement and algebraic
cancellation still receive certificates, four variants of each. Four valid
helper-based checks are conservatively unproven. The resource therefore makes
no universal soundness or completeness claim. No p-values or general diagnostic
accuracy are inferred from these constructed counts.

The direct fixed-value assertion examples, unused-call examples and skipped
assertions make the difference inspectable without a model. Seven implementation
checks and the four-family study are distinct from actual repair evaluation.
Running the real Requests 7315 integration replay also preserves the previous
separation of copied logic, unaffected API layer and defect-sensitive assertion;
that is one development integration example, not new repair-rate evidence.

## Boundaries and prior work

Assertion slicing, dynamic taint, unused-input analysis, original-to-fixed
testing and mutation testing are established techniques. OraclePolish studies
assertion dependence and unused inputs; Agentless, SWT-Bench and AssertFlip
study generated reproduction tests and validation. This resource does not claim
to invent those methods. Its contribution is an auditable lightweight contract,
specific executable counterexamples to weaker interpretations, and explicit
abstention semantics for small agent workflows.

A static slice only records syntax: `x - x == 0` depends syntactically on `x`
but does not constrain its value. The tool does not implement dynamic taint,
concolic testing, mutation testing or general Python program slicing. Native
extensions, asynchronous execution, decorators and stateful objects need further
analysis. Tracing one source line can conflate several calls on that line.
Unsupported valid tests may be rejected for the added certificate.

Even perfect execution dependence cannot identify the correct user requirement.
For two different intended specifications with identical observed source and
check executions, a procedure using only those executions receives identical
inputs and cannot distinguish which specification the patch satisfies. Issue
relevance and independent patch tests remain separate obligations. This is the
standard oracle problem, not a new impossibility theorem.

Checks run with ordinary sandbox permissions, may have side effects, and do
not receive rollback guarantees. Fresh HEAD extraction excludes untracked build
assets and can change environment-dependent behavior. Every child has an
eight-second timeout; record timeout faults separately from behavioral failures.
Use the native record's timestamps and measured costs instead of assuming the
added instrumentation is free or improves Agent throughput.

## Reproduce and cite

The archive manifest binds every allowlisted source, plan and generic result by
SHA256. An offline CPU companion can rerun the full matrix from source; comparing
the derived decision table is separate from reproducing host-dependent timings.
Source and generic fixtures are Apache-2.0. No official issues, reference fixes,
third-party repositories, hidden tests, model weights or private traces are
redistributed. `CITATION.cff` records the software version and its limits; no
nonexistent DOI, release URL or outside adoption is claimed.
