"""Exercise real source transitions and false verification evidence."""
import importlib.util
import os
from pathlib import Path
import subprocess
import tempfile
import unittest


SPEC = importlib.util.spec_from_file_location('witness_ledger',
    Path(__file__).resolve().parents[1] / 'architecture/witness_ledger_v3.py')
ledger = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(ledger)


class WitnessTests(unittest.TestCase):
    ledger = ledger
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        top = Path(self.temporary.name)
        self.root, self.state = top/'repo', top/'state'
        (self.root/'src/demo').mkdir(parents=True)
        (self.root/'src/demo/__init__.py').write_text('from .impl import value\n')
        self.source = self.root/'src/demo/impl.py'
        self.source.write_text('def value():\n    return 1\n')
        subprocess.run(['git', 'init', '-q', str(self.root)], check=True)
        subprocess.run(['git', '-C', str(self.root), 'add', '.'], check=True)
        subprocess.run(['git', '-C', str(self.root), '-c', 'user.name=Fixture',
            '-c', 'user.email=fixture@localhost', 'commit', '-qm', 'fixture'], check=True)
        self.witness = top/'check.py'

    def test_same_frozen_assertion_fails_head_and_passes_real_src_patch(self):
        self.witness.write_text('from demo import value\nassert value() == 2\n')
        failed = self.ledger.evaluate(self.root, self.state, self.witness)
        self.assertEqual(failed['status'], 'behavior_still_fails')
        self.assertTrue(failed['baseline']['witness_assertion_failed'])
        stat = self.source.stat()
        self.source.write_text('def value():\n    return 2\n')
        os.utime(self.source, ns=(stat.st_atime_ns,stat.st_mtime_ns))
        passed = self.ledger.evaluate(self.root, self.state, self.witness)
        self.assertEqual(passed['status'], 'sensitive_transition')
        self.assertEqual(failed['witness_sha256'], passed['witness_sha256'])
        self.assertNotEqual(failed['source_version_after'], passed['source_version_after'])
        self.assertIn(['src/demo/impl.py', 'value'], passed['current']['source_function_sites'])

    def test_passing_original_behavior_is_not_a_sensitive_check(self):
        self.witness.write_text('from demo import value\nassert value() == 1\n')
        result = self.ledger.evaluate(self.root, self.state, self.witness)
        self.assertEqual(result['status'], 'not_demonstrated_sensitive')
        self.assertEqual(result['current']['status'], 'passed')
        self.assertEqual(result['baseline']['status'], 'passed')

    def test_copied_logic_and_unused_import_do_not_establish_source_execution(self):
        # Import calls the repository during module initialization. That alone
        # must not ground a check that only exercises a copied local function.
        self.source.write_text('def value():\n    return 2\ninitialized = value()\n')
        self.witness.write_text('import demo\ndef copied():\n    return 2\nassert copied() == 2\n')
        result = self.ledger.evaluate(self.root, self.state, self.witness)
        self.assertEqual(result['status'], 'disconnected_check')
        self.assertEqual(result['current']['source_function_site_count'], 0)

    def test_import_failure_does_not_qualify_as_baseline_behavior_failure(self):
        self.witness.write_text('from demo import absent\nassert absent() == 2\n')
        result = self.ledger.evaluate(self.root, self.state, self.witness)
        self.assertNotEqual(result['status'], 'sensitive_transition')
        self.assertEqual(result['baseline']['exception'], 'ImportError')
        self.assertFalse(result['baseline']['witness_assertion_failed'])

    def test_check_side_effect_marks_source_evidence_unstable(self):
        self.witness.write_text('from demo import value\nfrom pathlib import Path\n'
            'Path("src/demo/impl.py").write_text("def value():\\n    return 2\\n")\n'
            'assert value() == 1\n')
        result = self.ledger.evaluate(self.root, self.state, self.witness)
        self.assertEqual(result['status'], 'source_changed_during_check')
        self.assertFalse(result['source_stable_during_check'])

    def test_current_only_control_does_not_claim_sensitive_transition(self):
        self.witness.write_text('from demo import value\nassert value() == 1\n')
        result = self.ledger.evaluate(self.root, self.state, self.witness, compare_baseline=False)
        self.assertEqual(result['status'], 'current_check_passed')
        self.assertIsNone(result['baseline'])

    def test_syntax_error_and_timeout_are_not_behavior_success(self):
        self.witness.write_text('assert (\n')
        self.assertEqual(self.ledger.evaluate(self.root, self.state, self.witness)['status'], 'invalid_check')
        self.witness.write_text('from demo import value\nimport time\ntime.sleep(5)\nassert value() == 2\n')
        result = self.ledger.execute(self.root, self.witness, timeout=0.1)
        self.assertEqual(result['status'], 'timed_out')


if __name__ == '__main__':
    unittest.main()
