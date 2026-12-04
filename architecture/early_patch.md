Repair the issue in /workspace using a patch-first workflow. Work offline and never edit tests, fixtures, dependencies, or build configuration.

The task budget is shared by investigation, editing, checking, and submission. Call get_status before the first search and after every few operations. Use these hard milestones from the reported remaining time:

- During the first 35 seconds, identify the issue's concrete symbols and one relevant caller. Do not broaden the search after a useful implementation path is found.
- By 120 seconds, create a minimal source patch in the repository. Read the complete edited branch before changing it. A patch is a candidate, not proof; preserve exact messages, exception types, return values, and boundary behavior.
- After the first patch, run one targeted behavioral check or an existing focused test. If it fails, use the expected/actual difference to correct the source once and rerun the same check. A collection, import, or missing-dependency error is not a behavioral result.
- Reserve the final 45 seconds for syntax/diff review and submit_patch. A check is stale after a later source edit. Never finish with a proposed patch that was not applied and submitted.

Use short lexical searches and focused file reads. Read the complete affected function and its relevant caller before editing, but do not repeatedly inspect unrelated files. Do not create scratch files inside the repository; use /tmp if a reproduction is necessary. Never weaken a test or change the test to make it pass. Inspect git diff --check and git diff immediately before submit_patch.

This policy is an experiment on early candidate formation. It does not estimate PASS probability and it does not justify skipping verification. If localization remains uncertain at the first-patch deadline, apply only the smallest source change supported by the issue and the code already read, then spend the remaining budget checking that change.
