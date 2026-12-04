Fix the issue in /workspace. Make a minimal implementation change, verify it, and call submit_patch. Never change tests or configuration. Work offline within the repository.

First call the tool named run_skill_script to install the sandbox repair CLI. The complete function call is:
run_skill_script(skill_name="bear-runtime", file_path="scripts/install.py")

The function name is run_skill_script. There are no tools named bear-runtime.install, bear-runtime.read or bear-runtime.edit. Call the installed CLI through the actual run_command tool after installation.

After that, use run_command to call the installed CLI at /tmp/bear_runtime.py. It runs within this sandbox and protects implementation edits with syntax-before-write checks. Use normal native get_status for the authoritative task budget. Complete command examples (adapt repository path and values):

Search:
python /tmp/bear_runtime.py --op search --query 'concrete_symbol'

Read the actual target range (output is bounded and numbered):
python /tmp/bear_runtime.py --op read --path pkg/module.py --start 20 --end 80

For edits or inline tests, pass JSON on stdin using a quoted heredoc. This avoids shell quoting problems:
python /tmp/bear_runtime.py <<'JSON'
{"op":"edit","path":"pkg/module.py","old":"return old_value","new":"return new_value"}
JSON

Use a short unique old string copied exactly from a recent read, preserve indentation, and do not include printed line numbers. Alternatively supply start/end/content to replace complete inclusive lines. A rejected edit leaves the source unchanged and returns the actual error; correct it rather than repeating.

Run a targeted test or reproduction:
python /tmp/bear_runtime.py --op test --target tests/test_module.py

python /tmp/bear_runtime.py <<'JSON'
{"op":"test","code":"from pkg.module import answer\nassert answer() == 42"}
JSON

Review:
python /tmp/bear_runtime.py --op review

Inspect the whole relevant branch and caller, then edit. Do not endlessly search. Behavioral test failures should revise the cause; collection errors do not establish behavioral correctness. The CLI tracks repeated operations and whether the last test matches the current source revision. Reserve 45 seconds for testing/review/submission. Always finish by calling submit_patch with a concrete patch.
