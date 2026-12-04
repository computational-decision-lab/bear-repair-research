"""Prevent workflow audit from mistaking declarations or weak checks for proof."""
import sys
from pathlib import Path
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from workflow_activation import inspect_trace, joined_calls


class WorkflowActivationTests(unittest.TestCase):
    def test_compiled_phase_is_not_activation(self):
        trace = {'steps': [{'step_id': 1, 'source': 'agent', 'message': 'verify instructions',
                            'extra': {'event_type': 'system_instruction', 'author': 'bear_verify'}}]}
        self.assertFalse(inspect_trace(trace)['verify_phase_observed'])

    def test_zero_exit_collection_only_stays_a_candidate(self):
        trace = {'steps': [{'step_id': 1, 'source': 'agent', 'extra': {'author': 'bear_verify'},
                            'tool_calls': [{'function_name': 'run_command', 'tool_call_id': 'a',
                                            'arguments': {'command': 'pytest src/library.py'}}],
                            'observation': {'tool_call_id': 'a',
                                            'content': '{"status":"ok","exit_code":0,"stdout":"no tests ran"}'}}]}
        result = inspect_trace(trace)
        self.assertTrue(result['verify_phase_observed'])
        self.assertEqual(len(result['candidate_behavioral_commands_for_review']), 1)
        self.assertNotIn('behavior_verified', result)

    def test_ambiguous_missing_identifier_does_not_attach_wrong_result(self):
        trace = {'steps': [{'step_id': 1, 'tool_calls': [
            {'function_name': 'run_command', 'tool_call_id': 'a', 'arguments': {}},
            {'function_name': 'run_command', 'tool_call_id': 'b', 'arguments': {}}],
            'observation': {'extra': {'tool_name': 'run_command'}, 'content': '{"exit_code":0}'}}]}
        calls, uncertain = joined_calls(trace)
        self.assertEqual(uncertain, 1)
        self.assertTrue(all(c['observation'] is None for c in calls))

    def test_cross_phase_no_id_observation_uses_author(self):
        trace = {'steps': [
            {'step_id': 1, 'extra': {'author': 'bear_draft'}, 'tool_calls': [
                {'function_name': 'run_command', 'tool_call_id': 'a', 'arguments': {}}]},
            {'step_id': 2, 'extra': {'author': 'bear_verify'}, 'tool_calls': [
                {'function_name': 'run_command', 'tool_call_id': 'b', 'arguments': {}}],
             'observation': {'extra': {'tool_name': 'run_command', 'author': 'bear_verify'},
                             'content': '{"exit_code":1}'}}]}
        calls, uncertain = joined_calls(trace)
        self.assertEqual(uncertain, 0)
        self.assertIsNone(calls[0]['observation'])
        self.assertEqual(calls[1]['observation'], '{"exit_code":1}')


if __name__ == '__main__':
    unittest.main()
