#!/usr/bin/env python3
"""Extract observed source-edit timing from ATIF traces.

This is a read-only audit.  It reports the first *observed successful* edit
whose target is in the repository implementation tree.  A tool call only
proves that the edit completed when its matched observation is available; the
actual edit lies between the call and observation elapsed times.  Arbitrary
shell commands are therefore reported separately and never silently promoted
to a strong edit event.

Examples::

    python3 scripts/analyze_trace_timing.py --directory data/architecture_next_v1
    python3 scripts/analyze_trace_timing.py --trace path/to/trace.json \
        --raw-result path/to/per_run.json
"""

from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import shlex
from typing import Any, Iterable


REPO_PREFIXES = {
    "fastapi": ("fastapi/",),
    "requests": ("src/requests/", "requests/"),
    "rich": ("rich/",),
    "httpx": ("httpx/",),
}
NON_SOURCE_PARTS = {
    "tests", "test", "docs", "docs_src", "scripts", "examples",
}


def _json(value: Any) -> Any:
    """Decode nested JSON wrappers used by ADK tool observations."""
    if isinstance(value, str):
        try:
            return json.loads(value)
        except (TypeError, ValueError):
            return value
    return value


def _walk_json(value: Any) -> Iterable[Any]:
    value = _json(value)
    yield value
    if isinstance(value, dict):
        for child in value.values():
            yield from _walk_json(child)
    elif isinstance(value, list):
        for child in value:
            yield from _walk_json(child)


def _status_is_success(value: Any) -> bool:
    """Accept the status vocabulary used by native tools and skill wrappers."""
    statuses = {
        str(item.get("status")).lower()
        for item in _walk_json(value)
        if isinstance(item, dict) and item.get("status") is not None
    }
    return bool(statuses & {"ok", "success", "returned"}) and not statuses & {
        "error", "failed", "failure"
    }


def _normalise_path(value: Any) -> str | None:
    if not isinstance(value, str) or not value.strip():
        return None
    path = value.strip().replace("\\", "/")
    for prefix in ("/workspace/", "a/", "b/"):
        if path.startswith(prefix):
            path = path[len(prefix):]
    # Shell fragments and absolute paths outside the task workspace are not
    # source paths even if their suffix happens to match a repository file.
    if path.startswith("/") or ".." in Path(path).parts:
        return None
    return path


def _repo_name(instance_id: str | None, raw: dict[str, Any] | None) -> str | None:
    if instance_id:
        return instance_id.split("_", 1)[0].lower()
    repo = str((raw or {}).get("repo") or "").lower()
    return repo.rsplit("/", 1)[-1] or None


def _is_source_path(path: Any, repo: str | None) -> bool:
    normal = _normalise_path(path)
    if normal is None:
        return False
    parts = Path(normal).parts
    if any(part in NON_SOURCE_PARTS or part.startswith("test_") for part in parts):
        return False
    prefixes = REPO_PREFIXES.get(repo or "")
    if prefixes:
        return any(normal.startswith(prefix) for prefix in prefixes)
    # Unknown repositories cannot be classified safely.  Keep this conservative
    # and let the report say that source-root mapping is unavailable.
    return False


def _elapsed(item: Any) -> float | None:
    if not isinstance(item, dict):
        return None
    value = (item.get("extra") or {}).get("elapsed_s")
    return float(value) if isinstance(value, (int, float)) else None


def _join_calls(trace: dict[str, Any]) -> list[dict[str, Any]]:
    """Join calls with observations without guessing ambiguous tool IDs."""
    calls: list[dict[str, Any]] = []
    by_id: dict[str, dict[str, Any]] = {}
    pending: list[dict[str, Any]] = []
    for step in trace.get("steps", []):
        for call in step.get("tool_calls", []) or []:
            item = {
                "call": call,
                "step_id": step.get("step_id"),
                "call_elapsed_s": _elapsed(call) or _elapsed(step),
                "call_timestamp": (call.get("extra") or {}).get("timestamp"),
                "observation": None,
                "observation_step_id": None,
                "observation_elapsed_s": None,
                "observation_timestamp": None,
                "ambiguous_observation": False,
            }
            calls.append(item)
            pending.append(item)
            call_id = call.get("tool_call_id")
            if call_id:
                # Duplicate IDs make the trace invalid for this audit rather
                # than silently assigning an observation to the wrong call.
                if call_id in by_id:
                    raise ValueError(f"duplicate tool_call_id: {call_id}")
                by_id[call_id] = item
        observation = step.get("observation")
        if not observation:
            continue
        match = by_id.get(observation.get("tool_call_id"))
        if match is None:
            tool_name = (observation.get("extra") or {}).get("tool_name")
            candidates = [
                item for item in pending
                if item["observation"] is None
                and (not tool_name or item["call"].get("function_name") == tool_name)
            ]
            if len(candidates) == 1:
                match = candidates[0]
            elif len(candidates) > 1:
                for item in candidates:
                    item["ambiguous_observation"] = True
        if match is not None:
            match["observation"] = observation.get("content")
            match["observation_step_id"] = step.get("step_id")
            match["observation_elapsed_s"] = _elapsed(observation) or _elapsed(step)
            match["observation_timestamp"] = (observation.get("extra") or {}).get("timestamp")
            if match in pending:
                pending.remove(match)
    return calls


def _nested_records(value: Any) -> Iterable[dict[str, Any]]:
    for item in _walk_json(value):
        if isinstance(item, dict):
            yield item


def _runtime_edit_paths(call: dict[str, Any], observation: Any) -> list[str]:
    """Return paths only for a successful structured runtime edit."""
    outer = _json(observation)
    records = list(_nested_records(outer))
    edits: list[str] = []
    for record in records:
        execution = record.get("execution")
        operation = execution.get("operation") if isinstance(execution, dict) else None
        if operation != "edit" or record.get("changed") is not True:
            continue
        paths = record.get("paths")
        if paths is None:
            paths = [record.get("path")]
        if isinstance(paths, str):
            paths = [paths]
        if isinstance(paths, list):
            edits.extend(path for path in paths if isinstance(path, str))
    return sorted(set(edits))


def _command_edit_paths(call: dict[str, Any], observation: Any) -> tuple[list[str], str | None]:
    """Infer only explicit Bear-runtime edits made through run_command.

    Generic shell redirection, Python one-liners and heredocs are deliberately
    left as ``unstructured_shell_edit`` because trace text cannot prove which
    bytes changed.  This prevents a false first-edit timestamp.
    """
    command = str((call.get("arguments") or {}).get("command") or "")
    if not command or not _status_is_success(observation):
        return [], None
    runtime_paths = _runtime_edit_paths(call, observation)
    if runtime_paths:
        return runtime_paths, "structured_runtime_edit"
    try:
        tokens = shlex.split(command)
    except ValueError:
        tokens = []
    if not tokens or "--op" not in tokens:
        shell_write = re.search(
            r"(?:^|\s)(?:>|>>|tee\s|sed\s+-i|perl\s+-i|apply_patch|"
            r"cp\s+|mv\s+|patch\s+-p)|"
            r"\bopen\s*\([^,\n]+,\s*['\"](?:w|a|x|\+)|"
            r"\.write_(?:text|bytes)\s*\(",
            command,
        )
        if shell_write:
            return [], "unstructured_shell_edit"
        return [], None
    try:
        operation = tokens[tokens.index("--op") + 1]
    except (IndexError, ValueError):
        return [], None
    if operation not in {"edit", "patch"}:
        return [], None
    # The command text alone does not establish that this was the runtime
    # operation or that it changed source bytes; its output must carry the
    # structured execution/change record above.
    return [], "unstructured_shell_edit"


def _file_sha256(path: Path | None) -> str | None:
    return hashlib.sha256(path.read_bytes()).hexdigest() if path is not None else None


def extract(trace: dict[str, Any], raw: dict[str, Any] | None = None,
            instance_id: str | None = None, *, trace_path: Path | None = None,
            raw_result_path: Path | None = None) -> dict[str, Any]:
    raw = raw or {}
    instance_id = instance_id or raw.get("instance_id")
    repo = _repo_name(instance_id, raw)
    calls = _join_calls(trace)
    edits: list[dict[str, Any]] = []
    unstructured: list[dict[str, Any]] = []
    for item in calls:
        call = item["call"]
        name = call.get("function_name")
        observation = item["observation"]
        if observation is None or item["ambiguous_observation"]:
            continue
        paths: list[str] = []
        evidence: str | None = None
        if name in {"edit_file", "write_file"} and _status_is_success(observation):
            paths = [str((call.get("arguments") or {}).get("filepath") or "")]
            evidence = "native_file_tool"
        elif name == "run_skill_script":
            paths = _runtime_edit_paths(call, observation)
            if paths:
                evidence = "structured_runtime_edit"
        elif name == "run_command":
            paths, evidence = _command_edit_paths(call, observation)
            if evidence == "unstructured_shell_edit":
                unstructured.append({
                    "step_id": item["step_id"],
                    "call_elapsed_s": item["call_elapsed_s"],
                    "observation_elapsed_s": item["observation_elapsed_s"],
                    "command_prefix": str((call.get("arguments") or {}).get("command") or "")[:300],
                })
                continue
        source_paths = sorted({
            _normalise_path(path) for path in paths
            if _is_source_path(path, repo)
        })
        source_paths = [path for path in source_paths if path is not None]
        if not source_paths:
            continue
        # The edit completes no later than its matched observation.  Report the
        # interval and use the observation time as the conservative observed
        # timestamp; callers should not treat it as an exact causal instant.
        edits.append({
            "step_id": item["step_id"],
            "observation_step_id": item["observation_step_id"],
            "tool": name,
            "paths": source_paths,
            "evidence": evidence,
            "call_elapsed_s": item["call_elapsed_s"],
            "observation_elapsed_s": item["observation_elapsed_s"],
            "edit_elapsed_interval_s": [item["call_elapsed_s"], item["observation_elapsed_s"]],
            "observed_successful_edit_elapsed_s": item["observation_elapsed_s"],
        })
    # ATIF step order is authoritative for ordering calls.  Elapsed time is
    # optional; when absent, keep the event but do not invent a completion time.
    edits.sort(key=lambda row: row["step_id"] if row["step_id"] is not None else float("inf"))
    signatures = Counter(
        (call["call"].get("function_name"), json.dumps(call["call"].get("arguments", {}), sort_keys=True, default=str))
        for call in calls
    )
    all_elapsed = [
        value for item in calls
        for value in (item["call_elapsed_s"], item["observation_elapsed_s"])
        if isinstance(value, (int, float))
    ]
    patch = str(raw.get("agent_patch") or "")
    patch_files = re.findall(r"^diff --git a/(\S+) b/\S+$", patch, re.MULTILINE)
    final_source_files = sorted({
        _normalise_path(path) for path in patch_files if _is_source_path(path, repo)
    })
    final_source_files = [path for path in final_source_files if path is not None]
    return {
        "schema_version": "trace_timing_audit.v1",
        "instance_id": instance_id,
        "repo": repo,
        "trace_schema_version": trace.get("schema_version"),
        "trace_file_sha256": _file_sha256(trace_path),
        "raw_result_sha256": _file_sha256(raw_result_path),
        "calls": len(calls),
        "unmatched_calls": sum(item["observation"] is None for item in calls),
        "ambiguous_observations": sum(item["ambiguous_observation"] for item in calls),
        "repeated_identical_call_arguments": sum(max(0, count - 1) for count in signatures.values()),
        "trace_last_observed_elapsed_s": max(all_elapsed) if all_elapsed else None,
        "agent_patch_nonempty": bool(patch.strip()) if "agent_patch" in raw else None,
        "first_successful_repo_source_edit_elapsed_s": edits[0]["observed_successful_edit_elapsed_s"] if edits else None,
        "first_successful_repo_source_edit": edits[0] if edits else None,
        "successful_repo_source_edits": edits,
        "final_patch_source_files": final_source_files,
        "final_patch_has_repo_source": bool(final_source_files) if "agent_patch" in raw else None,
        "unstructured_shell_edit_candidates": unstructured,
        "no_successful_repo_source_edit_observed": not edits,
        "no_patch_is_unknown_without_raw_result": "agent_patch" not in raw,
        "interpretation": (
            "Observed edit completion time; the actual write lies between call_elapsed_s "
            "and observation_elapsed_s. The reported first-edit time is the completion "
            "observation time and remains null when the trace omits it. Native/runtime events are strong evidence. "
            "Generic shell edits are retained as low-confidence candidates and are not "
            "counted. No observed edit is not proof that no source bytes changed."
        ),
    }


def _iter_runs(directory: Path) -> Iterable[tuple[str, str, Path, Path | None]]:
    for raw_path in sorted(directory.glob("per_run/*/*.json")):
        policy = raw_path.parent.name
        instance = raw_path.stem
        raw = json.loads(raw_path.read_text())
        trace_path = directory / "results" / policy / "traces" / f"trace_{instance}.json"
        if not trace_path.exists() and raw.get("trace_path"):
            candidate = Path(str(raw["trace_path"]))
            trace_path = candidate if candidate.is_absolute() else directory / candidate
        yield policy, instance, raw_path, trace_path if trace_path.exists() else None


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--trace", type=Path)
    source.add_argument("--directory", type=Path)
    parser.add_argument("--raw-result", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    records: list[dict[str, Any]] = []
    if args.trace:
        trace = json.loads(args.trace.read_text())
        raw = json.loads(args.raw_result.read_text()) if args.raw_result else {}
        records.append(extract(trace, raw, raw.get("instance_id"),
                               trace_path=args.trace, raw_result_path=args.raw_result))
    else:
        for policy, instance, raw_path, trace_path in _iter_runs(args.directory):
            if trace_path is None:
                records.append({"policy": policy, "instance_id": instance, "missing_trace": True})
                continue
            raw = json.loads(raw_path.read_text())
            record = extract(json.loads(trace_path.read_text()), raw, instance,
                             trace_path=trace_path, raw_result_path=raw_path)
            record.update({"policy": policy, "raw_result_path": str(raw_path), "trace_path": str(trace_path)})
            records.append(record)
    result = {
        "schema_version": "trace_timing_audit.v1",
        "records": records,
        "summary": {
            "runs": len(records),
            "observed_source_edits": sum(bool(r.get("successful_repo_source_edits")) for r in records),
            "no_successful_repo_source_edit_observed": sum(r.get("no_successful_repo_source_edit_observed", False) for r in records),
            "unstructured_shell_edit_candidates": sum(len(r.get("unstructured_shell_edit_candidates", [])) for r in records),
        },
    }
    text = json.dumps(result, indent=2) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text)
    print(text, end="")


if __name__ == "__main__":
    main()
