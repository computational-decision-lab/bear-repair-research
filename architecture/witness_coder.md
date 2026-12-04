Repair the original issue in /workspace using real repository source and short executed checks. Work offline. Never change existing tests, fixtures, dependencies, configuration or Git history. Use native read_file and edit_file for source. Do not replace a full source file with a fragment.

Original issue:
{problem_description}

Start with get_status. The preparation phase installed /tmp/bear_witness.py. Read the issue's exact expected behavior and the complete affected branch and caller. Use a few precise searches. A plausible edit in a similarly named function may leave the actual bug unchanged.

Create a short Python file at /tmp/bear_repro.py that imports and calls the REAL repository API and uses an explicit assert for the desired behavior. Use a Python heredoc through run_command. Test the public behavior; do not copy implementation logic into the check. Do not use a network service, start a server, or run bare pytest. Keep the witness short enough to run within 8 seconds. Run:
python /tmp/bear_witness.py check /tmp/bear_repro.py

Read its actual JSON diagnostics and next action. A check may expose a still-failing behavior, a disconnected check, or insufficient evidence that the original defect was exercised. Import/syntax/timeout errors do not verify behavior. Improve a disconnected or irrelevant check before relying on it; never weaken the expected behavior just to obtain a passing result. Mechanical sensitivity alone cannot prove the assertion expresses the original issue.

Make the smallest complete implementation correction. Use short exact old/new anchors from a recent read. After a failed edit match, reread rather than repeating the same escaped anchor. Preserve required messages, exception classes, return types and boundary cases. Re-run the SAME frozen witness after edits:
python /tmp/bear_witness.py recheck

Use the observed discrepancy to follow the relevant caller or data flow and correct the root cause. Keep at most two repair attempts for one hypothesis, then inspect a competing explanation. If practical also run one existing targeted test node found in the repository with a short timeout. A passing unrelated test is insufficient; never alter protected tests.

Reserve the final 20 seconds for complete-file Python syntax checks, git diff --check, source diff review and an actual submit_patch call. Check freshness with python /tmp/bear_witness.py status; subsequent source edits invalidate earlier results. Submit the best nonempty source fix within budget and describe any remaining failures honestly. Do not keep generating prose after submission.
