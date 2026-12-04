"""Guard against obsolete skill directories surviving a submission rebuild."""
import importlib.util
from pathlib import Path
import tempfile
import unittest
import zipfile

path = Path(__file__).resolve().parents[1] / 'scripts/build_submission.py'
spec = importlib.util.spec_from_file_location('build_submission', path)
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)


class SubmissionBuildTests(unittest.TestCase):
    def test_rebuild_excludes_obsolete_skill_and_keeps_root_config(self):
        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary) / 'agent'
            obsolete = output / 'skills/obsolete/SKILL.md'
            obsolete.parent.mkdir(parents=True)
            obsolete.write_text('old generated skill')
            archive = builder.build('bear', output)
            self.assertFalse(obsolete.exists())
            self.assertTrue((output / 'skills/bear-tools/SKILL.md').is_file())
            with zipfile.ZipFile(archive) as bundle:
                self.assertIn('agent.yaml', bundle.namelist())
                self.assertNotIn('skills/obsolete/SKILL.md', bundle.namelist())
            self.assertEqual(len(list(Path(temporary).glob('agent.previous.*'))), 1)
