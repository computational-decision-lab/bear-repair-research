"""Protect the repair metric from setup and collection failures."""
import importlib.util
from pathlib import Path
import unittest

path = Path(__file__).resolve().parents[1] / 'scripts/pilot_results.py'
spec = importlib.util.spec_from_file_location('pilot_results', path)
pilot = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pilot)


class PilotResultTests(unittest.TestCase):
    def test_resolved_requires_actual_passing_tests(self):
        self.assertEqual(pilot.classify({'resolved': True, 'test_exit_code': 0,
                                       'test_output': '7 passed in 1.2s'}), 'accepted')
        self.assertEqual(pilot.classify({'resolved': True, 'test_exit_code': 0,
                                       'test_output': 'no tests ran'}), 'verification_requires_review')

    def test_setup_failure_is_not_rejected_patch(self):
        self.assertEqual(pilot.classify({'resolved': False, 'test_exit_code': -1,
                                       'error_message': 'Snapshot file not found'}), 'infrastructure_error')

    def test_behavioral_failures_can_be_scored(self):
        self.assertEqual(pilot.classify({'resolved': False, 'test_exit_code': 1,
                                       'test_output': 'FAILED tests/test_bug.py::test_bug\n1 failed'}), 'rejected')

    def test_collection_failure_needs_review(self):
        self.assertEqual(pilot.classify({'resolved': False, 'test_exit_code': 1,
                                       'test_output': 'ERROR collecting tests/test_bug.py\nModuleNotFoundError'}),
                         'verification_requires_review')
        self.assertEqual(pilot.classify({'resolved': False, 'test_exit_code': 1,
                                       'test_output': 'AssertionError: ujson must be installed\n4 failed'}),
                         'verification_requires_review')

    def test_incomplete_pairs_are_excluded(self):
        rows = [{'instance_id': 'a', 'policy': 'fixed', 'status': 'accepted'},
                {'instance_id': 'a', 'policy': 'bear', 'status': 'infrastructure_error'},
                {'instance_id': 'b', 'policy': 'fixed', 'status': 'rejected'},
                {'instance_id': 'b', 'policy': 'bear', 'status': 'accepted'}]
        for row in rows:
            row.update(environment_sha256='env', patch_chars=100)
        qualification = {'environment_sha256': 'env', 'tasks': {
            name: {'eligible': True} for name in ['a', 'b']}}
        summary = pilot.summarize(rows, qualification)
        self.assertEqual(summary['excluded_incomplete_or_infrastructure_pairs'], ['a'])
        self.assertEqual(summary['valid_paired_tasks'], [{'instance_id': 'b', 'fixed': False, 'bear': True}])

    def test_empty_patch_pass_or_wrong_environment_never_counts_as_repair(self):
        rows = [{'instance_id': 'a', 'policy': policy, 'status': 'accepted',
                 'patch_chars': 10, 'environment_sha256': 'env'} for policy in ['fixed', 'bear']]
        self.assertFalse(pilot.summarize(rows)['valid_paired_tasks'])
        qualification = {'environment_sha256': 'env', 'tasks': {
            'a': {'eligible': False, 'reason': 'empty_patch_already_passes'}}}
        self.assertFalse(pilot.summarize(rows, qualification)['valid_paired_tasks'])
        qualification['tasks']['a']['eligible'] = True
        qualification['environment_sha256'] = 'different-env'
        self.assertFalse(pilot.summarize(rows, qualification)['valid_paired_tasks'])
        qualification['environment_sha256'] = 'env'
        rows[0]['patch_chars'] = 0
        self.assertFalse(pilot.summarize(rows, qualification)['valid_paired_tasks'])

    def test_server_timeout_is_not_agent_budget_exhaustion(self):
        row = {'resolved': False, 'test_exit_code': -1, 'agent_patch': '',
               'error_message': 'Inference server request timed out'}
        self.assertEqual(pilot.classify(row), 'infrastructure_error')
        row['error_message'] = 'Agent exceeded session timeout (4.0 min)'
        self.assertEqual(pilot.classify(row), 'agent_no_patch')

    def test_model_termination_without_submission_remains_a_failure(self):
        row={'resolved':False,'test_exit_code':-1,'agent_patch':'','total_llm_calls':8,
             'error_message':'Agent completed execution without calling submit_patch.'}
        self.assertEqual(pilot.classify(row),'agent_no_patch')
        row['total_llm_calls']=0
        self.assertEqual(pilot.classify(row),'infrastructure_error')
