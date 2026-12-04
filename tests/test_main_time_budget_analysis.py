import hashlib
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / 'scripts/analyze_main_time_budget.py'
sys.path.insert(0, str(SCRIPT.parent))
from stage_main_time_budget import stage

REGISTERED = json.loads((ROOT / 'configs/architecture_reserved23_v1.json').read_text())
TASKS = REGISTERED['tasks']
FROZEN = REGISTERED['frozen_selection']
ENVIRONMENT = FROZEN['environment_sha256']
SOURCE_ROOTS = {'rich': 'rich', 'fastapi': 'fastapi', 'requests': 'src/requests'}


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value))


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def source_trace(path):
    return {'schema_version': 'ATIF-v1.7', 'steps': [
        {'step_id': 1, 'tool_calls': [{
            'tool_call_id': 'edit', 'function_name': 'edit_file',
            'arguments': {'filepath': path}, 'extra': {'elapsed_s': 14},
        }]},
        {'step_id': 2, 'observation': {
            'tool_call_id': 'edit', 'content': '{"status":"ok"}', 'extra': {'elapsed_s': 15},
        }},
    ]}


def write_study(directory, minutes, *, winners, seconds, startup=120, excluded=None,
                broken=None, verification_failure=None, staged_plan=None, changed_asset=False,
                changed_limit=False, changed_tasks=False):
    policies = [f'time_{minute}m' for minute in minutes]
    assets = {policy: {'agent.yaml': 'a' * 64, 'eval_config.yaml': digest_text(policy)} for policy in policies}
    order = {task['instance_id']: policies[index % len(policies):] + policies[:index % len(policies)]
             for index, task in enumerate(TASKS)}
    plan = {'policies': policies, 'per_policy_minutes': dict(zip(policies, minutes)),
            'tasks': TASKS, 'model': 'gemma-4-31b-it-qat-w4a16-ct', 'environment_sha256': ENVIRONMENT,
            'qualification_sha256': FROZEN['qualification_sha256'],
            'expected_built_agent_hashes': assets, 'policy_order_by_task': order}
    if staged_plan:
        plan = staged_plan
        assets = plan['expected_built_agent_hashes']
        order = plan['policy_order_by_task']
    if changed_asset:
        assets['time_5m']['agent.yaml'] = 'b' * 64
    limits = {policy: {'timeout_seconds': 60, 'max_tool_calls': 40, 'max_time_minutes': minute, 'max_turns': 60}
              for policy, minute in zip(policies, minutes)}
    if changed_limit:
        limits['time_5m']['max_tool_calls'] = 41
    manifest_path = directory / 'run_manifest.json'
    write_json(manifest_path, {'plan': plan, 'environment_sha256': ENVIRONMENT,
                              'server_startup_seconds': startup, 'built_agent_hashes': assets,
                              'tasks_sha256': ('0' * 64 if changed_tasks else
                                               digest(ROOT / 'data/official/tasks.jsonl')),
                              'finished_utc': '2026-11-30T00:00:00Z', 'effective_evaluation': limits})
    summaries, phase, reviews = [], [], []
    for index, task in enumerate(TASKS):
        instance = task['instance_id']
        for policy in order[instance]:
            key = (policy, index)
            if key == excluded:
                continue
            path = SOURCE_ROOTS[instance.split('_')[0]] + '/module.py'
            passed = index in winners.get(policy, [])
            if key == broken:
                path = 'tests/test_module.py'
            patch = f'diff --git a/{path} b/{path}\n--- a/{path}\n+++ b/{path}\n@@ -1 +1 @@\n-old\n+new\n'
            if not passed:
                patch = ''
            raw = {'instance_id': instance, 'policy': policy, 'repo': task['repo'],
                   'environment_sha256': ENVIRONMENT, 'resolved': passed,
                   'test_exit_code': 0 if passed else -1, 'test_output': '10 passed' if passed else '',
                   'error_message': '' if passed else 'Agent exceeded session timeout (4.0 min)',
                   'agent_patch': patch, 'external_wall_seconds': 400}
            status = 'accepted' if passed and key != broken else 'rejected' if passed else 'agent_no_patch'
            if key == verification_failure:
                raw.update(resolved=False, test_exit_code=2, test_output='ERROR collecting: SyntaxError')
                status = 'rejected'
            entry = {'policy': policy, 'instance_id': instance,
                     'seconds_including_setup_and_cleanup': seconds[policy]}
            raw['agent_phase_metrics'] = entry
            raw_path = directory / 'per_run' / policy / f'{instance}.json'
            trace_path = directory / 'results' / policy / 'traces' / f'trace_{instance}.json'
            write_json(raw_path, raw)
            write_json(trace_path, source_trace(path) if passed else {'schema_version': 'ATIF-v1.7', 'steps': []})
            summaries.append({k: raw[k] for k in ['instance_id', 'policy', 'environment_sha256', 'resolved',
                                                   'test_exit_code', 'external_wall_seconds', 'error_message']}
                             | {'status': 'verification_requires_review' if key == verification_failure else
                                'accepted' if passed else 'agent_no_patch', 'patch_chars': len(patch)})
            phase.append(entry)
            reviews.append({'policy': policy, 'instance_id': instance, 'review_complete': True,
                            'raw_result_sha256': digest(raw_path), 'trace_sha256': digest(trace_path),
                            'status': status, 'reason': 'Reviewed independent verification and source patch.'})
    write_json(directory / 'architecture_runs.json', summaries)
    (directory / 'agent_phase_metrics.jsonl').write_text(''.join(json.dumps(item) + '\n' for item in phase))
    review = directory / 'review.json'
    write_json(review, {'manifest_sha256': digest(manifest_path), 'records': reviews})
    return review


def run_analysis(directory, review=None):
    output = directory / 'analysis.json'
    args = [sys.executable, str(SCRIPT), str(directory), '--output', str(output)]
    if review:
        args.extend(['--review', str(review)])
    result = subprocess.run(args, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    return json.loads(output.read_text())


def digest_text(text):
    return hashlib.sha256(text.encode()).hexdigest()


class BudgetAnalysisTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def test_reviewed_study_uses_staged_plan_and_prefers_shorter_qualifying_alternative(self):
        _, staged = stage(self.root / 'staged', 'test-time-budget')
        directory = self.root / 'download'
        review = write_study(directory, [4, 5, 8], staged_plan=staged['plan'],
                             winners={'time_4m': [0, 1], 'time_5m': [0, 2, 3, 4], 'time_8m': [0, 2, 3, 4]},
                             seconds={'time_4m': 230, 'time_5m': 280, 'time_8m': 300})
        report = run_analysis(directory, review)
        pair = report['comparisons']['time_5m']
        self.assertEqual((pair['candidate_only'], pair['control_only'], pair['net_wins'], pair['qualified_pairs']),
                         (3, 1, 2, 23))
        self.assertEqual(report['arms']['time_4m']['source_edit_timing']['median_observed_seconds'], 15)
        self.assertEqual(report['arms']['time_4m']['raw_failure_counts']['agent_no_patch'], 21)
        self.assertEqual(report['projected_repository_task_counts'],
                         {'Textualize/rich': 42, 'fastapi/fastapi': 42, 'psf/requests': 36})
        self.assertEqual(report['arms']['time_5m']['runtime_projection']['p95_seconds'], 33_720)
        self.assertEqual(report['gate']['selected_policy'], 'time_5m')
        self.assertTrue(report['gate']['qualifies_for_submission'])

    def test_p95_at_limit_and_net_one_each_keep_control(self):
        review = write_study(self.root, [4, 5, 8],
                             winners={'time_5m': [0], 'time_8m': [0, 1, 2]},
                             seconds={'time_4m': 230, 'time_5m': 280, 'time_8m': 359})
        report = run_analysis(self.root, review)
        projection = report['arms']['time_8m']['runtime_projection']
        self.assertEqual(projection['p95_seconds'], 43_200)
        self.assertEqual(projection['fraction_at_or_above_12h'], 1)
        self.assertFalse(projection['fits_under_12h'])
        self.assertEqual(report['gate']['selected_policy'], 'time_4m')
        self.assertFalse(report['gate']['qualifies_for_submission'])

    def test_gate_closes_for_missing_assignment_or_absent_review(self):
        review = write_study(self.root, [4, 5], winners={'time_5m': [0, 1, 2]},
                             seconds={'time_4m': 230, 'time_5m': 280}, excluded=('time_5m', 22))
        partial = run_analysis(self.root, review)
        self.assertEqual(partial['comparisons']['time_5m']['qualified_pairs'], 22)
        self.assertIsNone(partial['arms']['time_5m']['runtime_projection'])
        self.assertFalse(partial['gate']['qualifies_for_submission'])
        complete = self.root / 'complete'
        write_study(complete, [4, 5], winners={'time_5m': [0, 1, 2]},
                    seconds={'time_4m': 230, 'time_5m': 280})
        unreviewed = run_analysis(complete)
        self.assertEqual(unreviewed['comparisons']['time_5m']['qualified_pairs'], 23)
        self.assertFalse(unreviewed['gate']['qualifies_for_submission'])

    def test_independent_pass_with_only_test_edits_is_not_a_win(self):
        review = write_study(self.root, [4, 5], winners={'time_5m': [0, 1]},
                             seconds={'time_4m': 230, 'time_5m': 280}, broken=('time_5m', 0))
        report = run_analysis(self.root, review)
        record = next(row for row in report['records'] if row['policy'] == 'time_5m'
                      and row['instance_id'] == TASKS[0]['instance_id'])
        self.assertEqual(record['runner_status'], 'accepted')
        self.assertEqual(record['status'], 'rejected')
        self.assertEqual(record['repository_source_paths'], [])
        self.assertIsNone(record['first_successful_repo_source_edit_elapsed_s'])
        self.assertEqual(report['comparisons']['time_5m']['net_wins'], 1)
        self.assertFalse(report['gate']['qualifies_for_submission'])

    def test_review_cannot_accept_an_independent_failure(self):
        review = write_study(self.root, [4, 5], winners={'time_5m': [0, 1, 2]},
                             seconds={'time_4m': 230, 'time_5m': 280}, verification_failure=('time_5m', 0))
        report = run_analysis(self.root, review)
        self.assertEqual(report['comparisons']['time_5m']['net_wins'], 2)
        self.assertTrue(report['gate']['qualifies_for_submission'])
        reviews = json.loads(review.read_text())
        decision = next(r for r in reviews['records'] if r['policy'] == 'time_5m'
                        and r['instance_id'] == TASKS[0]['instance_id'])
        decision['status'] = 'accepted'
        write_json(review, reviews)
        with self.assertRaisesRegex(AssertionError, 'independent test acceptance'):
            run_analysis(self.root, review)

    def test_nonbudget_asset_change_closes_gate(self):
        review = write_study(self.root, [4, 5], winners={'time_5m': [0, 1, 2]},
                             seconds={'time_4m': 230, 'time_5m': 280}, changed_asset=True)
        report = run_analysis(self.root, review)
        self.assertIn('nonbudget_agent_assets_differ', report['gate']['issues'])
        self.assertFalse(report['gate']['qualifies_for_submission'])

    def test_effective_limit_change_closes_gate(self):
        review = write_study(self.root, [4, 5], winners={'time_5m': [0, 1, 2]},
                             seconds={'time_4m': 230, 'time_5m': 280}, changed_limit=True)
        report = run_analysis(self.root, review)
        self.assertIn('effective_evaluation_missing_or_mismatched', report['gate']['issues'])
        self.assertFalse(report['gate']['qualifies_for_submission'])

    def test_mounted_task_input_change_closes_gate(self):
        review = write_study(self.root, [4, 5], winners={'time_5m': [0, 1, 2]},
                             seconds={'time_4m': 230, 'time_5m': 280}, changed_tasks=True)
        report = run_analysis(self.root, review)
        self.assertIn('mounted_task_input_mismatch', report['gate']['issues'])
        self.assertFalse(report['gate']['qualifies_for_submission'])
