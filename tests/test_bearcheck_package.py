"""Exercise the distributable API and CLI outside the research workspace."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile

from jsonschema import Draft202012Validator

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from build_bearcheck_package import build


class BearcheckPackageTests(unittest.TestCase):
    def test_extracted_cli_and_api_preserve_diagnostics_and_schema(self):
        with tempfile.TemporaryDirectory(prefix='bearcheck_distribution_') as temporary:
            top = Path(temporary)
            archive, package, repo = top / 'resource.zip', top / 'package', top / 'repo'
            build(archive)
            with zipfile.ZipFile(archive) as source:
                source.extractall(package)
            manifest = json.loads((package / 'manifest.json').read_text())
            for name, expected in manifest['files'].items():
                raw = (package / name).read_bytes()
                self.assertEqual(hashlib.sha256(raw).hexdigest(), expected['sha256'])
            repo.mkdir()
            module = repo / 'demo.py'
            module.write_text('def value():\n    raise ValueError("starting fault")\n')
            for args in [['init', '-q'], ['add', '.'], ['-c', 'user.name=Package fixture',
                         '-c', 'user.email=fixture@localhost', 'commit', '-qm', 'starting source']]:
                subprocess.run(['git', '-C', str(repo), *args], check=True,
                               capture_output=True, text=True)
            module.write_text('def value():\n    return 2\n')
            check = top / 'check.py'
            check.write_text('from demo import value\nassert value() == 2\n')
            process = subprocess.run([sys.executable, '-m', 'bearcheck', str(check),
                '--repository', str(repo), '--state', str(top / 'state-cli')],
                cwd=package, capture_output=True, text=True, check=True)
            record = json.loads(process.stdout)
            validator = Draft202012Validator(json.loads(
                (package / 'bearcheck/schemas/record-v1.schema.json').read_text()))
            validator.validate(record)
            self.assertTrue(record['mechanical_certificate'])
            self.assertEqual(record['semantic_relevance'], 'unassessed')
            # A real call followed by an assertion of an unrelated value must
            # not receive the additional certificate, even after API recovery.
            check.write_text('from demo import value\nvalue()\nother = 2\nassert other == 2\n')
            program = ('from bearcheck import diagnose\nimport json\n'
                       'print(json.dumps(diagnose(' + repr(str(repo)) + ', '
                       + repr(str(check)) + ', ' + repr(str(top / 'state-api')) + ')))')
            process = subprocess.run([sys.executable, '-c', program], cwd=package,
                                     capture_output=True, text=True, check=True)
            unrelated = json.loads(process.stdout)
            validator.validate(unrelated)
            self.assertEqual(unrelated['legacy_status'], 'sensitive_transition')
            self.assertEqual(unrelated['status'], 'assertion_link_unproven')
            self.assertFalse(unrelated['mechanical_certificate'])
            # Current-only mode emits useful observations but no transition.
            check.write_text('from demo import value\nassert value() == 2\n')
            process = subprocess.run([sys.executable, '-m', 'bearcheck', str(check),
                '--repository', str(repo), '--state', str(top / 'state-current'),
                '--current-only'], cwd=package, capture_output=True, text=True, check=True)
            current = json.loads(process.stdout)
            validator.validate(current)
            self.assertFalse(current['mechanical_certificate'])
            self.assertEqual(current['status'], 'current_check_passed')
            # Ledger files inside the source tree would affect the fingerprint.
            process = subprocess.run([sys.executable, '-m', 'bearcheck', str(check),
                '--repository', str(repo), '--state', str(repo / 'state')],
                cwd=package, capture_output=True, text=True)
            self.assertEqual(process.returncode, 2)
            self.assertIn('outside', json.loads(process.stderr)['message'])
            self.assertFalse((repo / 'state').exists())


if __name__ == '__main__':
    unittest.main()
