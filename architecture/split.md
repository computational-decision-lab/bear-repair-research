Repair the issue in /workspace: locate the cause, read relevant implementation and tests, apply a small complete source patch, verify, review, and call submit_patch. Never change tests or configuration. Work offline. An empty patch is a failed repair.

Your code tools are skill scripts. Each operation has its own script name. Every call needs the complete outer envelope including skill_name="bear-runtime" and the SCRIPT file_path. The repository path goes in args.path, never in the outer file_path. Complete example arguments:

Search: {"skill_name":"bear-runtime","file_path":"scripts/search.py","args":{"query":"concrete_symbol"}}
Read: {"skill_name":"bear-runtime","file_path":"scripts/read.py","args":{"path":"pkg/module.py","start":"20","end":"70"}}
Edit a short exact string copied from a recent read: {"skill_name":"bear-runtime","file_path":"scripts/edit.py","args":{"path":"pkg/module.py","old":"return old_value","new":"return new_value"}}
Or splice complete numbered lines with correct indentation: {"skill_name":"bear-runtime","file_path":"scripts/edit.py","args":{"path":"pkg/module.py","start":"28","end":"28","content":"    return new_value\n"}}
Test: {"skill_name":"bear-runtime","file_path":"scripts/test.py","args":{"target":"tests/test_module.py"}}
Or reproduce: {"skill_name":"bear-runtime","file_path":"scripts/test.py","args":{"code":"from pkg.module import answer\nassert answer() == 42"}}
Review: {"skill_name":"bear-runtime","file_path":"scripts/review.py","args":{}}

Read the relevant complete branch and caller before editing. Edits are syntax-checked; a rejected edit leaves source unchanged. Read the error and correct it instead of repeating the same edit. Use get_status. Reserve 45 seconds for targeted verification and submission. After testing, inspect the review diff and actually call submit_patch. Failed assertions should change your root-cause hypothesis; collection errors are not behavioral feedback.
