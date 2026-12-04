from pathlib import Path
import tempfile
import unittest
import hashlib

from scripts.build_architecture import build


class MatchedArchitectureTests(unittest.TestCase):
    def test_matched_policies_differ_only_in_the_deadline_instruction(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            control = root / 'control'
            candidate = root / 'candidate'
            build('matched_control', control, model='gemma-4-12b-it-qat-w4a16-ct')
            build('early_patch_matched', candidate, model='gemma-4-12b-it-qat-w4a16-ct')

            control_prompt = (control / 'prompts/system.md').read_text()
            candidate_prompt = (candidate / 'prompts/system.md').read_text()
            self.assertIn('by 120 seconds', candidate_prompt)
            self.assertNotIn('by 120 seconds', control_prompt)
            self.assertEqual(control_prompt.rsplit('\n\n', 1)[0], candidate_prompt.rsplit('\n\n', 1)[0])
            self.assertEqual((control / 'agent.yaml').read_bytes(), (candidate / 'agent.yaml').read_bytes())

            def hashes(directory):
                return {
                    str(path.relative_to(directory)): hashlib.sha256(path.read_bytes()).hexdigest()
                    for path in directory.rglob('*')
                    if path.is_file() and path.name != 'system.md'
                }

            self.assertEqual(hashes(control), hashes(candidate))


if __name__ == '__main__':
    unittest.main()
