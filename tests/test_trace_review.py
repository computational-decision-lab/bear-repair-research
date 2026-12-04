"""Check that adviser attribution requires the real output and a matched call."""
import json
import hashlib
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from review_pilot import review, review_trace


class TraceReviewTests(unittest.TestCase):
    def test_instruction_mentions_do_not_count_as_access(self):
        trace = {'schema_version': 'ATIF-v1.7', 'steps': [
            {'step_id': 1, 'source': 'system', 'message': 'Never read /kaggle/input/tasks.jsonl'},
            {'step_id': 2, 'source': 'agent', 'tool_calls': [
                {'function_name': 'run_command', 'arguments': {'command': 'cat /kaggle/input/tasks.jsonl'}}]},
        ]}
        report = review_trace(trace)
        self.assertEqual(len(report['explicit_access_screen_flags']), 2)
        self.assertEqual(report['tool_calls_in_trace'], 1)

    def test_success_wrapper_is_not_successful_advice(self):
        trace = {'schema_version': 'ATIF-v1.7', 'steps': [
            {'step_id': 1, 'source': 'agent', 'tool_calls': [
                {'tool_call_id': 'a', 'function_name': 'run_skill_script',
                 'arguments': {'args': ['--mode', 'decide']}}],
             'observation': {'tool_call_id': 'a', 'content': json.dumps({'status': 'success', 'stdout': ''})}}
        ]}
        report = review_trace(trace)
        self.assertFalse(report['adviser_calls'][0]['script_returned_advice'])
        trace['steps'][0]['observation']['content'] = json.dumps({
            'status': 'success', 'stdout': json.dumps({
                'estimator': 'uncalibrated_priority_v0', 'action': 'edit', 'source_hash': 'abc'})})
        report = review_trace(trace)
        self.assertTrue(report['adviser_calls'][0]['script_returned_advice'])

    def test_unidentified_observation_never_assigned_to_multiple_calls(self):
        trace = {'schema_version': 'ATIF-v1.7', 'steps': [
            {'step_id': 1, 'source': 'agent', 'tool_calls': [
                {'tool_call_id': name, 'function_name': 'run_skill_script',
                 'arguments': {'args': ['--mode', 'decide']}} for name in ['a', 'b']]},
            {'step_id': 2, 'source': 'system', 'observation': {
                'extra': {'tool_name': 'run_skill_script'},
                'content': json.dumps({'estimator': 'uncalibrated_priority_v0', 'action': 'edit'})}},
        ]}
        report = review_trace(trace)
        self.assertEqual(report['ambiguous_observations'], 1)
        self.assertFalse(any(c['script_returned_advice'] for c in report['adviser_calls']))

    def test_reviewed_agent_fault_is_counted_and_bound_to_the_observed_files(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root/'run_manifest.json').write_text(json.dumps({'pilot': {'tasks': [{'instance_id': 'a'}]}}))
            (root/'paired_runs.json').write_text(json.dumps([
                {'instance_id': 'a', 'policy': policy, 'status': 'verification_requires_review'}
                for policy in ['fixed', 'bear']]))
            decisions = {'version': 8, 'records': []}
            for policy in ['fixed', 'bear']:
                result = root/'per_run'/policy/'a.json'
                trace = root/'results'/policy/'traces/trace_a.json'
                result.parent.mkdir(parents=True); trace.parent.mkdir(parents=True)
                result.write_text(json.dumps({'instance_id': 'a', 'policy': policy,
                                             'resolved': False, 'test_exit_code': 2,
                                             'test_output': 'ERROR collecting: SyntaxError in changed module',
                                             'agent_patch': 'diff --git a/app.py b/app.py\n'}))
                trace.write_text(json.dumps({'schema_version': 'ATIF-v1.7', 'steps': []}))
                decisions['records'].append({
                    'instance_id': 'a', 'policy': policy, 'review_complete': True,
                    'status': 'rejected', 'reason': 'Agent patch introduced invalid syntax.',
                    'raw_result_sha256': hashlib.sha256(result.read_bytes()).hexdigest(),
                    'trace_sha256': hashlib.sha256(trace.read_bytes()).hexdigest()})
            report, rows = review(root, 8, decisions)
            self.assertTrue(all(r['status'] == 'rejected' for r in rows))
            self.assertTrue(all(r['automatic_status'] == 'verification_requires_review' for r in rows))
            result.write_text(result.read_text()+'\n')
            with self.assertRaisesRegex(ValueError, 'hash mismatch'):
                review(root, 8, decisions)


if __name__ == '__main__':
    unittest.main()
