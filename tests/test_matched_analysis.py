import unittest

from scripts.analyze_matched_prompt import analyze, exact_mcnemar


class MatchedAnalysisTests(unittest.TestCase):
    def test_exact_mcnemar_is_two_sided(self):
        self.assertEqual(exact_mcnemar(0, 6), 0.03125)
        self.assertEqual(exact_mcnemar(1, 0), 1.0)
        self.assertEqual(exact_mcnemar(0, 0), 1.0)

    def test_only_reviewed_qualified_environment_matched_pairs_are_scored(self):
        plan = {
            'schema_version': 'test',
            'bootstrap': {'seed': 1, 'replicates': 100},
            'tasks': [{'instance_id': 'fastapi_1'}, {'instance_id': 'rich_2'}],
        }
        qualification = {
            'environment_sha256': 'env-a',
            'tasks': {
                'fastapi_1': {'eligible': True, 'negative_control_valid': True},
                'rich_2': {'eligible': True, 'negative_control_valid': True},
            },
        }
        rows = [
            {'instance_id': 'fastapi_1', 'policy': 'matched_control', 'status': 'rejected',
             'reviewed': True, 'environment_sha256': 'env-a', 'patch_chars': 12},
            {'instance_id': 'fastapi_1', 'policy': 'early_patch_matched', 'status': 'accepted',
             'reviewed': True, 'environment_sha256': 'env-a', 'patch_chars': 25},
            {'instance_id': 'rich_2', 'policy': 'matched_control', 'status': 'agent_no_patch',
             'reviewed': True, 'environment_sha256': 'env-a', 'patch_chars': 0},
            {'instance_id': 'rich_2', 'policy': 'early_patch_matched', 'status': 'accepted',
             'reviewed': True, 'environment_sha256': 'env-b', 'patch_chars': 25},
        ]

        report = analyze(rows, plan, qualification)

        self.assertEqual(report['repair_comparison']['complete_pairs'], 1)
        self.assertEqual(report['repair_comparison']['control_accepted'], 0)
        self.assertEqual(report['repair_comparison']['candidate_accepted'], 1)
        self.assertEqual(report['excluded_tasks'], {
            'rich_2': 'environment_fingerprint_mismatch'
        })

    def test_no_eligible_complete_pair_has_no_repair_comparison(self):
        plan = {'tasks': [{'instance_id': 'requests_1'}]}
        qualification = {'environment_sha256': 'env-a', 'tasks': {}}
        report = analyze([], plan, qualification)
        self.assertIsNone(report['repair_comparison'])
        self.assertEqual(report['excluded_tasks']['requests_1'], 'task_qualification_missing_or_invalid')


if __name__ == '__main__':
    unittest.main()
