"""Isolate compute interventions and verify real ADK generation transport."""
import copy
import hashlib
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
import zipfile

import yaml
from adk_submission import validate_directory
from adk_submission.resolvers.generation import apply_thinking_config_to_model

from scripts.build_architecture import build


MODEL = 'gemma-4-12b-it-qat-w4a16-ct'
ROOT = Path(__file__).resolve().parents[1]


class ComputeMatchedTests(unittest.TestCase):
    def test_each_candidate_changes_one_setting_and_preserves_frozen_control(self):
        with tempfile.TemporaryDirectory() as temporary:
            top = Path(temporary)
            control = top / 'control'
            build('matched_control', control, model=MODEL)
            baseline = yaml.safe_load((control / 'configs/sampling.yaml').read_text())
            frozen = json.loads((ROOT / 'results/architecture_next_v2_remote/run_manifest.json').read_text())
            hashes = {str(p.relative_to(control)): hashlib.sha256(p.read_bytes()).hexdigest()
                      for p in control.rglob('*') if p.is_file()}
            self.assertEqual(hashes, frozen['built_agent_hashes']['matched_control'])
            for policy, key, expected in [
                ('thinking_256_matched', 'thinking_budget', 256),
                ('thought_history_off_matched', 'include_thoughts', False),
            ]:
                with self.subTest(policy=policy):
                    directory = top / policy
                    archive = build(policy, directory, model=MODEL)
                    validate_directory(directory)
                    wanted = copy.deepcopy(baseline)
                    wanted['thinking_config'][key] = expected
                    actual = yaml.safe_load((directory / 'configs/sampling.yaml').read_text())
                    self.assertEqual(actual, wanted)
                    files = {str(p.relative_to(directory)) for p in directory.rglob('*') if p.is_file()}
                    self.assertEqual(files, set(hashes))
                    for name in files - {'configs/sampling.yaml'}:
                        self.assertEqual((directory / name).read_bytes(), (control / name).read_bytes(), name)
                    with zipfile.ZipFile(archive) as zipped:
                        self.assertIsNone(zipped.testzip())
                        for name in files:
                            self.assertEqual(zipped.read(name), (directory / name).read_bytes())

    def test_history_removal_keeps_current_reasoning_enabled_and_seed(self):
        # The installed ADK resolver is real; this stand-in deliberately makes
        # no provider/network call. Kaggle preflight checks the full LiteLlm.
        model = SimpleNamespace(_additional_args={'api_base': 'http://127.0.0.1:1/v1'})
        baseline = copy.deepcopy(model._additional_args)
        for budget, include in [(2048, True), (256, True), (2048, False)]:
            with self.subTest(budget=budget, include=include):
                result = apply_thinking_config_to_model(model, {
                    'seed': 42, 'thinking_config': {'thinking_budget': budget, 'include_thoughts': include}})
                extra = result._additional_args['extra_body']
                self.assertTrue(extra['chat_template_kwargs']['enable_thinking'])
                self.assertEqual(extra['thinking_token_budget'], budget)
                self.assertEqual(result.__dict__['_adk_include_thoughts'], include)
                self.assertEqual(result._additional_args['seed'], 42)
                self.assertEqual(model._additional_args, baseline)


if __name__ == '__main__':
    unittest.main()
