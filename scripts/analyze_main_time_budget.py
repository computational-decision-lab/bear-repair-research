#!/usr/bin/env python3
"""Analyze the paired Gemma 31B time-budget study from downloaded artifacts.

Pass --review with a JSON object containing manifest_sha256 and a records list.
Each decision contains policy, instance_id, raw_result_sha256, trace_sha256,
review_complete=true, status (accepted, rejected, or agent_no_patch), and reason.
Inspect the independent verification output and source patch for each decision.
For a verification failure due to the patch, record how it caused that failure.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import hashlib
from itertools import combinations
import json
import math
from pathlib import Path
import random
import re
from statistics import median

from analyze_trace_timing import _is_source_path, extract
from pilot_results import SCORED_STATUSES, classify
from review_pilot import patch_paths

ROOT = Path(__file__).resolve().parents[1]
FROZEN_COHORT = ROOT / 'configs/architecture_reserved23_v1.json'
QUALIFICATION = ROOT / 'results/architecture_v1/expanded_qualifications_v1.json'
QUALIFIED_TASKS_SHA256 = 'e4b3fd60f69dbc2b9213e54eeb9636db78aefe92c1d06269d73d9f5f8f3c8ad6'
MODEL = 'gemma-4-31b-it-qat-w4a16-ct'
CONTROL = 'time_4m'
POLICY_MINUTES = {CONTROL: 4, 'time_5m': 5, 'time_8m': 8}
HIDDEN_TASKS = 120
WALL_LIMIT = 43_200
REQUIRED_NET_WINS = 2
BOOTSTRAP_SEED = 20261130
BOOTSTRAP_DRAWS = 10_000
SOURCE_HUNK = re.compile(r'^@@ .*? @@(?: .*)?\n(?:[ ][^\n]*\n)*[+-]', re.MULTILINE)


def read_json(path):
    return json.loads(path.read_text())


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def assignment(row):
    return row['policy'], row['instance_id']


def index_rows(rows, expected, label):
    indexed = {}
    for row in rows:
        key = assignment(row)
        if key in indexed or key not in expected:
            raise ValueError(f'{label} contains a duplicate or unregistered assignment: {key}')
        indexed[key] = row
    return indexed


def study_design(manifest):
    plan = manifest['plan']
    frozen = read_json(FROZEN_COHORT)
    policies = plan['policies']
    if (set(policies) not in ({CONTROL, 'time_5m'}, set(POLICY_MINUTES))
            or len(policies) != len(set(policies))
            or plan['per_policy_minutes'] != {policy: POLICY_MINUTES[policy] for policy in policies}):
        raise ValueError('Expected the registered 4/5-minute or 4/5/8-minute policies and budgets')
    tasks = plan['tasks']
    identity_fields = ('instance_id', 'repo', 'base_commit')
    identities = [tuple(task[field] for field in identity_fields) for task in tasks]
    reference = {tuple(task[field] for field in identity_fields) for task in frozen['tasks']}
    if set(identities) != reference or len(identities) != len(reference):
        raise ValueError('Study task identities differ from the frozen reserved23 cohort')
    if plan.get('model') != MODEL:
        raise ValueError(f'Expected the registered model {MODEL}')

    frozen_hash = frozen['frozen_selection']['qualification_sha256']
    qualification = read_json(QUALIFICATION)
    qualification_sha = sha256(QUALIFICATION)
    qualification_matches = (qualification_sha == frozen_hash == plan.get('qualification_sha256')
                             and qualification['environment_sha256'] == manifest.get('environment_sha256')
                             == plan.get('environment_sha256'))
    qualified_tasks = {task['instance_id'] for task in tasks
                       if qualification_matches and all(
                           qualification['tasks'].get(task['instance_id'], {}).get(field) is True
                           for field in ('eligible', 'negative_control_valid'))}
    return policies, tasks, qualification_sha, qualified_tasks


def execution_integrity(manifest, tasks, policies, summaries):
    plan = manifest['plan']
    problems = []
    if not manifest.get('finished_utc'):
        problems.append('manifest_incomplete')
    if manifest.get('tasks_sha256') != QUALIFIED_TASKS_SHA256:
        problems.append('mounted_task_input_mismatch')
    assets = plan.get('expected_built_agent_hashes') or {}
    if (set(assets) != set(policies) or assets != manifest.get('built_agent_hashes')
            or any(not {'agent.yaml', 'eval_config.yaml'} <= entries.keys() for entries in assets.values())):
        problems.append('built_agent_hashes_missing_or_mismatched')
    else:
        stable = {name: digest for name, digest in assets[CONTROL].items() if name != 'eval_config.yaml'}
        if any({name: digest for name, digest in entries.items() if name != 'eval_config.yaml'} != stable
               for entries in assets.values()):
            problems.append('nonbudget_agent_assets_differ')
        if len({entries['eval_config.yaml'] for entries in assets.values()}) != len(policies):
            problems.append('budget_config_hashes_are_not_distinct')
    expected_limits = {policy: {'timeout_seconds': 60, 'max_tool_calls': 40, 'max_turns': 60,
                                'max_time_minutes': POLICY_MINUTES[policy]} for policy in policies}
    if manifest.get('effective_evaluation') != expected_limits:
        problems.append('effective_evaluation_missing_or_mismatched')
    order = plan.get('policy_order_by_task') or {}
    instances = [task['instance_id'] for task in tasks]
    if (set(order) != set(instances)
            or any(set(value) != set(policies) or len(value) != len(policies) for value in order.values())):
        problems.append('registered_policy_order_missing_or_invalid')
    else:
        expected_order = [(policy, instance) for instance in instances for policy in order[instance]]
        if list(summaries) != expected_order:
            problems.append('execution_order_incomplete_or_different_from_plan')
    return problems


def source_patch_paths(patch, repo):
    paths = set()
    for chunk in re.split(r'(?=^diff --git )', patch, flags=re.MULTILINE):
        if SOURCE_HUNK.search(chunk):
            paths.update(path for path in patch_paths(chunk) if _is_source_path(path, repo))
    return sorted(paths)


def seconds(value, *, allow_zero=False):
    if type(value) not in (float, int) or not math.isfinite(value) or value < 0:
        return None
    return value if value or allow_zero else None


def review_status(decision, row, raw):
    if decision is None or row['artifact_issues'] or not row['task_qualified']:
        return row['automatic_status'], False
    key = assignment(row)
    if (decision.get('review_complete') is not True or not str(decision.get('reason') or '').strip()
            or any(decision.get(field) != row[field] for field in ('raw_result_sha256', 'trace_sha256'))):
        raise ValueError(f'Review must be complete and bound to the raw result and trace: {key}')
    status = decision.get('status')
    if status == 'accepted' and row['automatic_status'] != 'accepted':
        raise ValueError(f'Acceptance requires independent test acceptance and a repository source patch: {key}')
    if status == row['automatic_status'] and status in SCORED_STATUSES:
        return status, True
    if status == 'rejected' and row['automatic_status'] == 'accepted':
        return status, True
    if (status == 'rejected' and row['automatic_status'] == 'verification_requires_review'
            and row['repository_source_paths'] and raw.get('resolved') is False
            and raw.get('test_output') and raw.get('test_exit_code') in {1, 2}):
        return status, True
    raise ValueError(f'Review decision is incompatible with the recorded evidence: {key}')


def trial_record(directory, policy, task, summary, phase, decision, environment, qualified_tasks):
    instance = task['instance_id']
    raw_path = directory / 'per_run' / policy / f'{instance}.json'
    trace_path = directory / 'results' / policy / 'traces' / f'trace_{instance}.json'
    raw = read_json(raw_path) if raw_path.is_file() else None
    trace = read_json(trace_path) if trace_path.is_file() else None
    issues = []
    if summary is None:
        issues.append('summary_missing')
    if raw is None:
        issues.append('raw_result_missing')
    if trace is None:
        issues.append('trace_missing')
    elif trace.get('schema_version') != 'ATIF-v1.7' or not isinstance(trace.get('steps'), list):
        issues.append('invalid_trace')
    runner_status = (summary or {}).get('status')
    if not environment or any(doc.get('environment_sha256') != environment
                              for doc in (raw, summary) if doc is not None):
        issues.append('environment_mismatch')
    if raw is not None and ((raw.get('policy'), raw.get('instance_id')) != (policy, instance)
                            or raw.get('repo') != task['repo']):
        issues.append('raw_assignment_mismatch')

    patch = (raw or {}).get('agent_patch') or ''
    if raw is not None and summary is not None and (
            any(summary.get(key) != raw.get(key) for key in ('resolved', 'test_exit_code', 'external_wall_seconds'))
            or summary.get('patch_chars') != len(patch)
            or runner_status != classify(raw)):
        issues.append('summary_disagrees_with_raw_result')

    phase_seconds = seconds((phase or {}).get('seconds_including_setup_and_cleanup'))
    embedded_phase = (raw or {}).get('agent_phase_metrics')
    if embedded_phase is not None and (assignment(embedded_phase) != (policy, instance)
                                       or embedded_phase.get('seconds_including_setup_and_cleanup') != phase_seconds):
        issues.append('phase_disagrees_with_raw_result')
        phase_seconds = None

    timing = extract(trace, raw, instance) if trace is not None and 'invalid_trace' not in issues else {}
    repo = task['repo'].rsplit('/', 1)[-1].lower()
    source_paths = source_patch_paths(patch, repo)
    automatic = classify(raw) if raw is not None else runner_status or 'missing'
    external_pass = automatic == 'accepted' and type(raw.get('test_exit_code')) is int
    if automatic == 'accepted' and not (external_pass and source_paths):
        automatic = 'rejected' if external_pass else 'verification_requires_review'
    error = (raw or summary or {}).get('error_message') or ''
    row = {'policy': policy, 'instance_id': instance, 'repo': task['repo'],
           'task_qualified': instance in qualified_tasks, 'artifact_issues': issues,
           'runner_status': runner_status, 'automatic_status': automatic,
           'raw_result_sha256': sha256(raw_path) if raw is not None else None,
           'trace_sha256': sha256(trace_path) if trace is not None else None,
           'raw_resolved': (raw or summary or {}).get('resolved'),
           'test_exit_code': (raw or summary or {}).get('test_exit_code'),
           'independent_test_accepted': external_pass,
           'agent_patch_nonempty': bool(patch.strip()), 'repository_source_paths': source_paths,
           'raw_error_message': error, 'session_timeout_reported': 'session timeout' in error.lower(),
           'raw_error_type': (summary or {}).get('error_type'),
           'agent_phase_seconds_including_setup_and_cleanup': phase_seconds,
           'external_wall_seconds': seconds((raw or summary or {}).get('external_wall_seconds')),
           'first_successful_repo_source_edit_elapsed_s': timing.get('first_successful_repo_source_edit_elapsed_s'),
           'first_successful_repo_source_edit': timing.get('first_successful_repo_source_edit'),
           'unstructured_shell_edit_candidates': len(timing.get('unstructured_shell_edit_candidates', []))}
    row['status'], row['reviewed'] = review_status(decision, row, raw)
    row['review_reason'] = decision['reason'] if row['reviewed'] else None
    row['outcome_qualified'] = (row['task_qualified'] and not issues and row['status'] in SCORED_STATUSES)
    return row


def repository_allocation(tasks):
    counts = Counter(task['repo'] for task in tasks)
    quotas = {repo: divmod(HIDDEN_TASKS * count, len(tasks)) for repo, count in sorted(counts.items())}
    allocation = {repo: quotient for repo, (quotient, _) in quotas.items()}
    extra = HIDDEN_TASKS - sum(allocation.values())
    by_remainder = sorted(quotas, key=lambda repo: (-quotas[repo][1], repo))
    for repo in by_remainder[:extra]:
        allocation[repo] += 1
    return allocation


def runtime_projection(rows, allocation, startup):
    if startup is None or any(row['agent_phase_seconds_including_setup_and_cleanup'] is None for row in rows):
        return None
    pools = defaultdict(list)
    for row in rows:
        pools[row['repo']].append(row['agent_phase_seconds_including_setup_and_cleanup'])
    rng = random.Random(BOOTSTRAP_SEED)
    draws = sorted(startup + math.fsum(
        value for repo, count in allocation.items() for value in rng.choices(pools[repo], k=count))
                   for _ in range(BOOTSTRAP_DRAWS))
    p95 = draws[math.ceil(.95 * BOOTSTRAP_DRAWS) - 1]
    return {'p50_seconds': median(draws), 'p95_seconds': p95, 'fits_under_12h': p95 < WALL_LIMIT,
            'fraction_at_or_above_12h': sum(draw >= WALL_LIMIT for draw in draws) / len(draws),
            'observed_agent_phase_seconds': math.fsum(value for values in pools.values() for value in values),
            'observed_agent_phase_seconds_by_repository': pools}


def arm_report(rows, allocation, startup):
    edits = [row['first_successful_repo_source_edit_elapsed_s'] for row in rows
             if row['first_successful_repo_source_edit_elapsed_s'] is not None]
    return {'assigned': len(rows), 'qualified': sum(row['outcome_qualified'] for row in rows),
            'reviewed': sum(row['reviewed'] for row in rows),
            'outcomes': dict(Counter(row['status'] for row in rows)),
            'raw_failure_counts': dict(Counter(row['runner_status'] or 'missing' for row in rows
                                               if row['runner_status'] != 'accepted')),
            'raw_session_timeouts': sum(row['session_timeout_reported'] for row in rows),
            'external_wall_seconds_observed_total': math.fsum(row['external_wall_seconds'] for row in rows
                                                              if row['external_wall_seconds'] is not None),
            'source_edit_timing': {'elapsed_time_observed': len(edits),
                                   'elapsed_time_unavailable': len(rows) - len(edits),
                                   'median_observed_seconds': median(edits) if edits else None,
                                   'first_observed_by_120_seconds': sum(value <= 120 for value in edits)},
            'runtime_projection': runtime_projection(rows, allocation, startup)}


def paired_comparison(control, candidate, tasks, trials):
    pairs, excluded = [], []
    for task in tasks:
        instance = task['instance_id']
        baseline, variant = trials[control, instance], trials[candidate, instance]
        if baseline['outcome_qualified'] and variant['outcome_qualified']:
            pairs.append({'instance_id': instance, 'repo': task['repo'],
                          'control_accepted': baseline['status'] == 'accepted',
                          'candidate_accepted': variant['status'] == 'accepted'})
        else:
            excluded.append(instance)
    wins = sum(pair['candidate_accepted'] and not pair['control_accepted'] for pair in pairs)
    losses = sum(pair['control_accepted'] and not pair['candidate_accepted'] for pair in pairs)
    both = sum(pair['control_accepted'] and pair['candidate_accepted'] for pair in pairs)
    return {'control': control, 'candidate': candidate, 'qualified_pairs': len(pairs),
            'candidate_only': wins, 'control_only': losses, 'net_wins': wins - losses,
            'both_accepted': both, 'neither_accepted': len(pairs) - both - wins - losses,
            'candidate_accepted': both + wins, 'control_accepted': both + losses,
            'excluded_instances': excluded, 'pairs': pairs}


def analyze(directory, review_path=None):
    manifest_path = directory / 'run_manifest.json'
    summary_path = directory / 'architecture_runs.json'
    phase_path = directory / 'agent_phase_metrics.jsonl'
    manifest = read_json(manifest_path)
    manifest_sha = sha256(manifest_path)
    policies, tasks, qualification_sha, qualified_tasks = study_design(manifest)
    expected = {(policy, task['instance_id']) for policy in policies for task in tasks}
    summaries = index_rows(read_json(summary_path) if summary_path.is_file() else [], expected, 'Run summary')
    phase_lines = phase_path.read_text().splitlines() if phase_path.is_file() else []
    phases = index_rows((json.loads(line) for line in phase_lines if line.strip()), expected, 'Agent phase metrics')
    decisions = {}
    if review_path is not None:
        review = read_json(review_path)
        if review.get('manifest_sha256') != manifest_sha:
            raise ValueError('Review manifest hash differs from the downloaded run manifest')
        decisions = index_rows(review['records'], expected, 'Review')

    environment = manifest.get('environment_sha256')
    trials = {}
    for policy in policies:
        for task in tasks:
            key = policy, task['instance_id']
            trials[key] = trial_record(directory, policy, task, summaries.get(key), phases.get(key),
                                       decisions.get(key), environment, qualified_tasks)
    allocation = repository_allocation(tasks)
    startup = seconds(manifest.get('server_startup_seconds'), allow_zero=True)
    arms = {policy: arm_report([row for row in trials.values() if row['policy'] == policy], allocation, startup)
            for policy in policies}
    comparisons = {policy: paired_comparison(CONTROL, policy, tasks, trials) for policy in policies if policy != CONTROL}
    alternatives = sorted(comparisons, key=POLICY_MINUTES.get)
    additional = {f'{b} minus {a}': paired_comparison(a, b, tasks, trials) for a, b in combinations(alternatives, 2)}

    issues = execution_integrity(manifest, tasks, policies, summaries)
    if len(qualified_tasks) != len(tasks):
        issues.append('task_or_environment_qualification_incomplete')
    if not all(row['outcome_qualified'] for row in trials.values()):
        issues.append('paired_outcomes_incomplete')
    if not all(row['reviewed'] for row in trials.values()):
        issues.append('review_incomplete')
    if any(arm['runtime_projection'] is None for arm in arms.values()):
        issues.append('runtime_projection_incomplete')
    candidates = sorted((policy for policy, comparison in comparisons.items()
                         if comparison['net_wins'] >= REQUIRED_NET_WINS
                         and arms[policy]['runtime_projection'] is not None
                         and arms[policy]['runtime_projection']['fits_under_12h']),
                        key=lambda policy: (-comparisons[policy]['net_wins'], POLICY_MINUTES[policy], policy))
    selected = (candidates or [CONTROL])[0] if not issues else None
    return {'schema_version': 'main_time_budget_analysis.v1',
            'manifest_sha256': manifest_sha, 'environment_sha256': environment,
            'mounted_tasks_sha256': manifest.get('tasks_sha256'),
            'architecture_runs_sha256': sha256(summary_path) if summary_path.is_file() else None,
            'agent_phase_metrics_sha256': sha256(phase_path) if phase_path.is_file() else None,
            'qualification_sha256': qualification_sha,
            'review_sha256': sha256(review_path) if review_path is not None else None,
            'policies': {policy: POLICY_MINUTES[policy] for policy in policies},
            'sample_repository_task_counts': dict(Counter(task['repo'] for task in tasks)),
            'projected_repository_task_counts': allocation,
            'bootstrap': {'seed': BOOTSTRAP_SEED, 'draws': BOOTSTRAP_DRAWS, 'sequential_tasks': HIDDEN_TASKS,
                          'server_startup_seconds': startup, 'wall_limit_seconds': WALL_LIMIT,
                          'method': 'Each draw samples task agent-phase durations with replacement within each repository. '
                                    'The fixed 120-task mix uses largest-remainder rounding of the sample repository proportions. '
                                    'The sum includes one model startup. Agent-phase time includes task sandbox setup and '
                                    'cleanup and excludes external verification. P95 uses the nearest rank.'},
            'arms': arms, 'comparisons': comparisons, 'additional_pairwise_comparisons': additional,
            'records': list(trials.values()),
            'gate': {'control_policy': CONTROL, 'selected_policy': selected,
                     'minimum_net_wins': REQUIRED_NET_WINS, 'qualifies_for_submission': selected not in (None, CONTROL),
                     'issues': issues, 'eligible_alternatives': candidates if not issues else []},
            'interpretation': 'The reserved23 sample is a development comparison. Runtime projections assume the sample '
                              'repository mix and empirical durations describe the hidden tasks. Native and structured tool '
                              'observations establish source-edit timing. Generic shell edits provide weaker evidence.'}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('directory', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--review', type=Path)
    args = parser.parse_args()
    try:
        report = analyze(args.directory, args.review)
    except (OSError, KeyError, ValueError) as error:
        parser.exit(1, f'{error}\n')
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, allow_nan=False) + '\n')
    print(json.dumps(report['gate'], indent=2))


if __name__ == '__main__':
    main()
