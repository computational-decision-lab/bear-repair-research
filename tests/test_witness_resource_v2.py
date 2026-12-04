"""Independent diagnostic failure fixtures for the standalone helper v4."""
import importlib.util
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

spec = importlib.util.spec_from_file_location(
    'witness_resource', Path(__file__).resolve().parents[1] / 'architecture/witness_ledger_v4.py')
ledger = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ledger)


class ResourceTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix='bear_resource_test_')
        self.addCleanup(self.temporary.cleanup)
        self.top = Path(self.temporary.name)
        self.root, self.state = self.top / 'repo', self.top / 'evidence'
        (self.root / 'src/demo').mkdir(parents=True)
        (self.root / 'src/demo/__init__.py').write_text('from .api import value\n')
        self.source = self.root / 'src/demo/api.py'
        self.source.write_text('def value():\n    return 1\n')
        subprocess.run(['git', 'init', '-q', str(self.root)], check=True)
        self.commit()
        self.check = self.top / 'check.py'

    def commit(self):
        subprocess.run(['git', '-C', str(self.root), 'add', '.'], check=True)
        subprocess.run(['git', '-C', str(self.root), '-c', 'user.name=Fixture',
            '-c', 'user.email=fixture@localhost', 'commit', '-qm', 'fixture'], check=True)

    def evaluate(self, code, paired=True):
        self.check.write_text(code)
        return ledger.evaluate(self.root, self.state, self.check, compare_baseline=paired)

    def test_real_source_transition_and_same_size_timestamp_freshness(self):
        first = self.evaluate('from demo import value\nassert value() == 2\n')
        self.assertEqual(first['status'], 'behavior_still_fails')
        stat = self.source.stat()
        self.source.write_text('def value():\n    return 2\n')
        os.utime(self.source, ns=(stat.st_atime_ns, stat.st_mtime_ns))
        second = ledger.evaluate(self.root, self.state, self.check)
        self.assertEqual(second['status'], 'sensitive_transition')
        self.assertEqual(first['witness_sha256'], second['witness_sha256'])
        self.assertNotEqual(first['source_version_after'], second['source_version_after'])
        self.assertIn(['src/demo/api.py', 'value'], second['current']['source_function_sites'])

    def test_copied_logic_with_unused_import_is_disconnected(self):
        result = self.evaluate('import demo\ndef copied():\n    return 2\nassert copied() == 2\n')
        self.assertEqual(result['status'], 'disconnected_check')

    def test_unaffected_real_api_is_not_defect_sensitive(self):
        result = self.evaluate('from demo import value\nassert value() == 1\n')
        self.assertEqual(result['status'], 'not_demonstrated_sensitive')

    def test_current_only_does_not_claim_starting_version_sensitivity(self):
        result = self.evaluate('from demo import value\nassert value() == 1\n', paired=False)
        self.assertEqual(result['status'], 'current_check_passed')
        self.assertIsNone(result['baseline'])

    def test_direct_api_exception_can_transition_with_identical_check(self):
        self.source.write_text('def value():\n    raise ValueError("API defect")\n')
        self.commit()
        first = self.evaluate('from demo import value\nassert value() == 2\n')
        self.assertEqual(first['status'], 'behavior_still_fails')
        self.assertEqual(first['baseline_failure_kind'], 'repository_api_exception')
        self.source.write_text('def value():\n    return 2\n')
        second = ledger.evaluate(self.root, self.state, self.check)
        self.assertEqual(second['status'], 'sensitive_transition')
        self.assertEqual(first['witness_sha256'], second['witness_sha256'])

    def test_witness_local_exception_is_not_api_failure(self):
        result = self.evaluate('from demo import value\nvalue()\nraise ValueError("local fault")\nassert True\n')
        self.assertEqual(result['status'], 'not_demonstrated_sensitive')
        self.assertFalse(result['baseline']['repository_api_exception'])

    def test_module_initialization_failure_is_not_api_evidence(self):
        self.source.write_text('raise ValueError("import failure")\ndef value():\n    return 2\n')
        self.commit()
        result = self.evaluate('from demo import value\nassert value() == 2\n')
        self.assertFalse(result['baseline']['repository_api_exception'])
        self.assertNotEqual(result['status'], 'sensitive_transition')

    def test_missing_dependency_inside_api_is_execution_fault(self):
        self.source.write_text('def value():\n    import missing_bear_fixture_dependency\n')
        self.commit()
        result = self.evaluate('from demo import value\nassert value() == 2\n')
        self.assertEqual(result['status'], 'check_execution_failed')
        self.assertFalse(result['baseline']['repository_api_exception'])

    def test_source_side_effect_invalidates_freshness(self):
        result = self.evaluate('from demo import value\nfrom pathlib import Path\n'
            'Path("src/demo/api.py").write_text("def value():\\n    return 2\\n")\nassert value() == 1\n')
        self.assertEqual(result['status'], 'source_changed_during_check')

    def test_missing_import_cannot_establish_transition(self):
        result = self.evaluate('from demo import absent\nassert absent() == 2\n')
        self.assertEqual(result['status'], 'check_execution_failed')

    def test_invalid_check_and_timeout_remain_failures(self):
        self.assertEqual(self.evaluate('assert (\n')['status'], 'invalid_check')
        self.check.write_text('import time\ntime.sleep(5)\nassert True\n')
        self.assertEqual(ledger.execute(self.root, self.check, timeout=.1)['status'], 'timed_out')


if __name__ == '__main__':
    unittest.main()
