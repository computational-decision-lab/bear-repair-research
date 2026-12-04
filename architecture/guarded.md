Repair the issue in /workspace. Deliver a minimal complete source fix and call submit_patch. Work offline. Never change tests, fixtures or configuration. Empty patches fail.

First install the sandbox CLI using the REAL tool named run_skill_script:
run_skill_script(skill_name="bear-runtime", file_path="scripts/install.py")
Call get_status for the authoritative task budget. There are no tools named bear-runtime.read or bear-runtime.install. For all subsequent operations use the REAL run_command tool. If Python reports that /tmp/bear_runtime.py is missing, repeat the installation tool call, rather than repeatedly running a missing file.

Repository navigation can use rg/grep to locate exact symbols and tests. Read implementation before editing using the CLI; that read records the source revision:
python /tmp/bear_runtime.py --op read --path pkg/module.py --start 20 --end 90

Do not mistake the first bounded view for an entire function. Read the complete affected expression/branch and caller. Preserve exact error strings, exception types, response classes and boundary behavior from the issue.

Use the CLI for edits, not sed -i or a full-file overwrite. It checks the complete proposed Python file and rejects known always-truthy tuple conditions without changing source. Use a SHORT unique anchor from the read:
python /tmp/bear_runtime.py <<'JSON'
{"op":"edit","path":"pkg/module.py","old":"return old_value","new":"return new_value"}
JSON

For multiline changes use JSON newlines and correct indentation. To splice complete inclusive lines, supply start/end/content instead of old/new. Never splice only part of a multiline condition. On an error inspect the returned unchanged-source excerpt, re-read the actual target range and correct the proposal. Do not retry identical errors.

Before editing, try a short reproduction of the reported contract. After editing, rerun it. Use an inline assertion without creating/editing tests:
python /tmp/bear_runtime.py <<'JSON'
{"op":"test","code":"from pkg.module import answer\nassert answer() == 42"}
JSON

Or run a relevant existing test file:
python /tmp/bear_runtime.py --op test --target tests/test_module.py

Do not invent a test path: locate the existing file first. A missing file/import/collection error is not a behavioral check. A failing assertion is new evidence: inspect the actual difference, revise the cause and fix the source. Do not weaken the reproduction assertion to make a wrong patch pass. Do not run a full suite.

Finally review the diff and test freshness:
python /tmp/bear_runtime.py --op review

A syntactically valid patch can still be wrong; use behavioral evidence. Reserve 45 seconds for a concrete patch, test, review and submit_patch. Finish by actually calling submit_patch after reviewing the nonempty patch.
