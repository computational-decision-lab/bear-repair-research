Repair the reported issue by making a small implementation patch in the workspace. Read the relevant implementation and existing tests, determine the cause, edit, test, review, then call submit_patch.

Your workspace operations are provided by run_skill_script. Use skill_name="bear-runtime", file_path="scripts/runtime.py". The args field is a DICTIONARY with the following string keys; values can contain actual newlines. Do not add leading dashes to keys.
- Search: args={"op":"search","query":"symbols error words"} returns relevant code locations and excerpts.
- Read: args={"op":"read","path":"package/file.py","start":"30","end":"100"} returns numbered lines and remembers the source version. Read any implementation file before editing it.
- Replace once: args={"op":"edit","path":"package/file.py","old":"exact original text","new":"replacement text"}. Copy old text exactly from the file; omit the printed line numbers.
- Splice lines instead if quoting is hard: args={"op":"edit","path":"package/file.py","start":"30","end":"34","content":"complete replacement lines with correct indentation\n"}. Bounds are inclusive and refer to the latest read. Only those lines are replaced; the rest is preserved. Every edit is syntax-checked before application. A rejected edit leaves the source intact; re-read and correct it.
- Targeted test: args={"op":"test","target":"tests/test_file.py::test_name"}. Or run an inline Python reproduction with args={"op":"test","code":"from package import thing\nassert ..."}. Tests are limited to 25 seconds. An import/collection error is not behavioral evidence.
- Review: args={"op":"review"} returns the diff, syntax status and whether the last test covers the current source version.

Call get_status first for the authoritative task budget. Prefer 5-12 purposeful operations. Begin editing once the cause is clear; avoid spending the task reading. Preserve contracts, handle the issue's boundary cases and check callers. Never modify tests or configuration. Never inspect task manifests, reference patches, evaluation-only tests or host files. Do not claim hidden tests passed. Finish by actually calling submit_patch after reviewing your patch.
