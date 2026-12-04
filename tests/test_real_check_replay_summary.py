"""Summary invariants for the retrospective, all-invocation replay."""
import copy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'resources'))
from reproduce_evidence import real_check_summary


class RealCheckSummaryTests(unittest.TestCase):
    def records(self):
        rows = []
        for step, supported in [(1, False), (2, True)]:
            base = {'status': 'not_demonstrated_sensitive',
                    'current_child_status': 'passed', 'starting_child_status': 'passed',
                    'measured_seconds': .25}
            rows.append({'instance_id': 'example', 'policy': 'candidate',
                         'check_step': step, 'witness_sha256': 'same-script',
                         'outcomes': {'frozen_v4_paired': copy.deepcopy(base),
                                      'assertion_contract_v1_paired': {
                                          **base, 'supported_shape': supported,
                                          'observed_result_link': False,
                                          'mechanical_certificate': False}}})
        return rows

    def test_repeated_scripts_and_unsupported_checks_remain_in_denominator(self):
        result = real_check_summary(self.records())
        self.assertEqual((result['cases'], result['issues'], result['unique_scripts']), (2, 1, 1))
        self.assertEqual(result['comparators']['assertion_contract_v1_paired']['supported_shape'], 1)
        self.assertEqual(result['identical_outer_judgments'], 2)

    def test_duplicate_invocation_is_rejected(self):
        rows = self.records()
        with self.assertRaises(ValueError):
            real_check_summary(rows + [rows[0]])

    def test_missing_comparator_is_rejected(self):
        rows = self.records()
        del rows[0]['outcomes']['frozen_v4_paired']
        with self.assertRaises(ValueError):
            real_check_summary(rows)

    def test_nonfinite_cost_is_rejected(self):
        rows = self.records()
        rows[0]['outcomes']['frozen_v4_paired']['measured_seconds'] = float('nan')
        with self.assertRaises(ValueError):
            real_check_summary(rows)

    def test_child_timeout_is_counted_even_if_outer_label_is_generic(self):
        for status in ['timeout', 'timed_out']:
            with self.subTest(status=status):
                rows = self.records()
                rows[0]['outcomes']['frozen_v4_paired']['current_child_status'] = status
                self.assertEqual(real_check_summary(rows)['child_timeouts'], 1)


if __name__ == '__main__':
    unittest.main()
