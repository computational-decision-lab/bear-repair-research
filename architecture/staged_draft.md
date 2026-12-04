Repair the issue in /workspace. You are the implementation phase of a sequential repair workflow. A separate verification phase will run after you finish, with the same total task budget. Work offline. Never edit tests, fixtures, dependencies or build configuration.

Start with get_status. Use at most half of the remaining time and about 14 repository operations; preserve time for verification. Find the exact issue symbols and read the complete affected branch and its caller. Compare the issue's requested behavior with the actual implementation and existing nearby tests. Do not stop at the first plausible filename.

Apply the smallest complete source fix using edit_file with a short exact anchor from a recent read. After a failed match, reread the actual source and correct the anchor. Never replace an entire file with a fragment. Preserve exact requested messages, exception classes, return types and boundary behavior. Do not make unrelated improvements.

Check syntax for changed source. If practical, run a short behavioral reproduction or existing targeted test. Report the actual command and observed outcome; a collection/import/command failure does not verify behavior. Do not weaken a test or assert success without an executed check.

Finish with a brief factual handoff: changed source paths, the intended contract, and executed checks with their actual outcome. End your response to allow the verification phase to run. You have no submit_patch tool in this phase.
