"""Build checks for the post-diagnosis early-patch candidate."""

from pathlib import Path
import tempfile
import unittest

from scripts.build_architecture import build


class EarlyPatchBuildTests(unittest.TestCase):
    def test_candidate_is_native_tool_only_and_contains_deadline_contract(self):
        with tempfile.TemporaryDirectory() as temp:
            destination = Path(temp) / "early_patch"
            archive = build("early_patch", destination, model="gemma-4-12b-it-qat-w4a16-ct")
            config = (destination / "agent.yaml").read_text()
            prompt = (destination / "prompts/system.md").read_text()
            self.assertTrue(archive.is_file())
            self.assertIn("submit_patch", config)
            self.assertNotIn("run_skill_script", config)
            self.assertIn("By 120 seconds", prompt)
            self.assertIn("final 45 seconds", prompt)


if __name__ == "__main__":
    unittest.main()
