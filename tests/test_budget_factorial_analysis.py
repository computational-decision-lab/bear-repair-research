"""Guard the registered interaction, complete denominator and transport audit."""
import copy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from analyze_budget_factorial import analyze, ARMS, interaction, holm_adjust


class BudgetFactorialTests(unittest.TestCase):
    def fixture(self):
        plan = {'policies': ARMS, 'seed': 42,
                'tasks': [{'instance_id': 'one', 'repo': 'repo1'},
                          {'instance_id': 'two', 'repo': 'repo2'}],
                'primary_contrast': {'control': 'budget_fixed_256', 'candidate': 'budget_compact_256'},
                'secondary_contrasts': []}
        analysis = {'review_complete': True, 'rows': [
            {'instance_id': task, 'policy': policy, 'status': 'rejected', 'reviewed': True}
            for task in ['one', 'two'] for policy in ARMS]}
        requests = [{'index': i, 'policy': policy, 'tool_names': ['read_file'],
                     'generation_parameters': {'extra_body': {'thinking_token_budget': 256 if policy.endswith('_256') else 2048,
                                                              'chat_template_kwargs': {'enable_thinking': True}},
                                               'seed': 42, 'temperature': .2, 'top_p': .95, 'max_completion_tokens': 8192}}
                    for i, policy in enumerate(ARMS)]
        return plan, analysis, requests

    def test_interaction_sign_is_compact_gain_at_low_budget_minus_high_budget(self):
        pairs = [{key: False for key in ARMS}]
        pairs[0]['budget_compact_256'] = True
        self.assertEqual(interaction(pairs)['mean_interaction'], 1)
        pairs[0]['budget_compact_256'] = False
        pairs[0]['staged_compact'] = True
        self.assertEqual(interaction(pairs)['mean_interaction'], -1)

    def test_missing_assignment_prevents_analysis(self):
        plan, analysis, requests = self.fixture()
        analysis['rows'].pop()
        with self.assertRaises(ValueError):
            analyze(plan, analysis, requests)

    def test_wrong_delivered_budget_is_visible(self):
        plan, analysis, requests = self.fixture()
        requests[-1]['generation_parameters']['extra_body']['thinking_token_budget'] = 2048
        result = analyze(plan, analysis, requests)
        self.assertFalse(result['all_generation_delivery_matches'])
        self.assertEqual(result['actual_request_generation'][ARMS[-1]]['mismatching_generation_request_indices'], [3])

    def test_compaction_without_tools_is_retained_separately(self):
        plan, analysis, requests = self.fixture()
        requests.append({'policy': 'budget_compact_256', 'index': 9, 'tool_names': []})
        result = analyze(plan, analysis, requests)
        self.assertTrue(result['all_generation_delivery_matches'])
        self.assertEqual(result['actual_request_generation']['budget_compact_256']['requests'], 2)
        self.assertEqual(result['actual_request_generation']['budget_compact_256']['tool_bearing_requests'], 1)

    def test_holm_adjustment_preserves_monotonicity(self):
        self.assertEqual(holm_adjust({'a': .01, 'b': .03, 'c': .04, 'd': .2}),
                         {'a': .04, 'b': .09, 'c': .09, 'd': .2})


if __name__ == '__main__':
    unittest.main()
