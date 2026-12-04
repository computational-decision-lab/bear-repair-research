"""Prevent incomplete denominators or misdelivered compute settings being hidden."""
import copy
import unittest

from scripts.analyze_compute_experiment import analyze


class ComputeAnalysisTests(unittest.TestCase):
    def fixture(self):
        settings = {'matched_control': {'thinking_budget': 2048, 'include_thoughts': True},
                    'thinking_256_matched': {'thinking_budget': 256, 'include_thoughts': True},
                    'thought_history_off_matched': {'thinking_budget': 2048, 'include_thoughts': False}}
        plan = {'policies': list(settings), 'interventions': settings, 'seed': 42, 'temperature': .2,
                'tasks': [{'instance_id': 'one'}, {'instance_id': 'two'}],
                'contrasts': [{'control': 'matched_control', 'candidate': p} for p in list(settings)[1:]]}
        rows = [{'instance_id': task['instance_id'], 'policy': p, 'reviewed': True, 'review_complete': True,
                 'status': 'rejected', 'environment_sha256': 'env', 'submitted_source_patch_files': []}
                for task in plan['tasks'] for p in plan['policies']]
        requests = [{'index': i, 'policy': p, 'tool_names': ['edit_file'], 'historical_reasoning_message_count': 0,
                     'generation_parameters': {'extra_body': {'thinking_token_budget': s['thinking_budget'],
                                               'chat_template_kwargs': {'enable_thinking': True}},
                                               'seed': 42, 'temperature': .2, 'top_p': .95, 'max_completion_tokens': 8192}}
                    for i, (p, s) in enumerate(settings.items())]
        qualification = {'environment_sha256': 'env', 'tasks': {
            t['instance_id']: {'eligible': True, 'negative_control_valid': True} for t in plan['tasks']}}
        return plan, rows, requests, qualification

    def test_missing_duplicate_or_unreviewed_assignment_blocks_comparison(self):
        plan, rows, requests, qualification = self.fixture()
        for broken in [rows[:-1], rows + [rows[0]], [dict(r, review_complete=False) for r in rows]]:
            with self.subTest(rows=len(broken)), self.assertRaises(ValueError):
                analyze(plan, broken, requests, qualification)

    def test_scratch_only_acceptance_and_environment_mismatch_are_rejected(self):
        plan, rows, requests, qualification = self.fixture()
        rows[0]['status'] = 'accepted'
        with self.assertRaises(ValueError):
            analyze(plan, rows, requests, qualification)
        rows[0]['submitted_source_patch_files'] = ['demo/source.py']
        rows[0]['environment_sha256'] = 'wrong'
        with self.assertRaises(ValueError):
            analyze(plan, rows, requests, qualification)

    def test_failed_generation_transport_and_thought_stripping_remain_visible(self):
        plan, rows, requests, qualification = self.fixture()
        requests[1]['generation_parameters']['extra_body']['thinking_token_budget'] = 2048
        requests[2]['historical_reasoning_message_count'] = 1
        result = analyze(plan, rows, requests, qualification)
        self.assertFalse(result['delivery_consistent'])
        self.assertFalse(result['actual_delivery']['thinking_256_matched']['generation_matches'])
        self.assertFalse(result['actual_delivery']['thought_history_off_matched']['history_removal_observed'])

    def test_missing_history_instrumentation_is_not_evidence_of_removal(self):
        plan, rows, requests, qualification = self.fixture()
        requests[2].pop('historical_reasoning_message_count')
        result = analyze(plan, rows, requests, qualification)
        self.assertFalse(result['actual_delivery']['thought_history_off_matched']['history_removal_observed'])
        self.assertFalse(result['delivery_consistent'])

    def test_rejected_and_no_patch_rows_stay_in_paired_denominator(self):
        plan, rows, requests, qualification = self.fixture()
        rows[0]['status'] = 'agent_no_patch'
        rows[1].update(status='accepted', submitted_source_patch_files=['demo/source.py'])
        result = analyze(plan, rows, requests, qualification)
        comparison = result['planned_comparisons']['thinking_256_matched minus matched_control']
        self.assertEqual(comparison['complete_pairs'], 2)
        self.assertEqual(comparison['candidate_minus_control'], .5)
        self.assertEqual(comparison['holm_adjusted_p'], 1)
        self.assertTrue(result['delivery_consistent'])


if __name__ == '__main__':
    unittest.main()
