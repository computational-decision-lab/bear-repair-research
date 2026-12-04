"""Preserve a meaningful API-exception reproducer without admitting local faults."""
import importlib.util
from pathlib import Path
import subprocess
import unittest

from test_witness_ledger import WitnessTests


def load(name):
    spec = importlib.util.spec_from_file_location(name,
        Path(__file__).resolve().parents[1] / 'architecture' / (name + '.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class ExceptionOriginTests(WitnessTests):
    ledger = load('witness_ledger_v4')

    def commit_source(self):
        subprocess.run(['git', '-C', str(self.root), 'add', '.'], check=True)
        subprocess.run(['git', '-C', str(self.root), '-c', 'user.name=Fixture',
            '-c', 'user.email=fixture@localhost', 'commit', '-qm', 'exception fixture'], check=True)

    def test_real_api_exception_transition_was_rejected_by_v3(self):
        self.source.write_text('def value():\n    raise ValueError("reported defect")\n')
        self.commit_source()
        self.witness.write_text('from demo import value\nassert value() == 2\n')
        before = self.ledger.evaluate(self.root, self.state, self.witness)
        self.assertEqual(before['status'], 'behavior_still_fails')
        self.assertEqual(before['baseline_failure_kind'], 'repository_api_exception')
        self.source.write_text('def value():\n    return 2\n')
        old = load('witness_ledger_v3').evaluate(self.root, self.state/'old', self.witness)
        corrected = self.ledger.evaluate(self.root, self.state, self.witness)
        self.assertEqual(old['status'], 'not_demonstrated_sensitive')
        self.assertEqual(corrected['status'], 'sensitive_transition')
        self.assertFalse(corrected['baseline']['witness_assertion_failed'])
        self.assertTrue(corrected['baseline']['repository_api_exception'])

    def test_exception_in_witness_after_real_call_is_not_api_sensitivity(self):
        self.witness.write_text('from demo import value\nvalue()\n'
            'raise ValueError("local check fault")\nassert True\n')
        result = self.ledger.evaluate(self.root, self.state, self.witness)
        self.assertTrue(result['baseline']['source_function_site_count'])
        self.assertFalse(result['baseline']['repository_api_exception'])
        self.assertIsNone(result['baseline_failure_kind'])
        self.assertEqual(result['status'], 'not_demonstrated_sensitive')

    def test_import_time_exception_is_not_real_api_call(self):
        self.source.write_text('raise ValueError("import-time failure")\n'
            'def value():\n    return 2\n')
        self.commit_source()
        self.witness.write_text('from demo import value\nassert value() == 2\n')
        result = self.ledger.evaluate(self.root, self.state, self.witness)
        self.assertFalse(result['baseline']['repository_api_exception'])
        self.assertNotEqual(result['status'], 'sensitive_transition')

    def test_missing_dependency_in_api_remains_execution_fault(self):
        self.source.write_text('def value():\n    import unavailable_witness_fixture_dependency\n')
        self.commit_source()
        self.witness.write_text('from demo import value\nassert value() == 2\n')
        result = self.ledger.evaluate(self.root, self.state, self.witness)
        self.assertFalse(result['baseline']['repository_api_exception'])
        self.assertEqual(result['status'], 'check_execution_failed')


if __name__ == '__main__':
    unittest.main()
