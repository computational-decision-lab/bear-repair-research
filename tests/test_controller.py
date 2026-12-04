"""Safety and metareasoning edge cases, not a repair-performance benchmark."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / 'submission/skills/bear-tools/scripts/bear.py'
spec = importlib.util.spec_from_file_location('bear_control', SCRIPT)
bear = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = bear
spec.loader.exec_module(bear)


class ControllerTests(unittest.TestCase):
    def test_exploration_cannot_spend_verification_reserve(self):
        actions = [bear.Action('graph', .9, 20, True), bear.Action('edit', .2, 40)]
        ranked = bear.rank_actions(actions, remaining=90, reserve=80)
        self.assertEqual([r['action'] for r in ranked], ['edit'])

    def test_oversized_action_is_infeasible_despite_high_ratio(self):
        actions = [bear.Action('edit', 100, 60), bear.Action('test', .1, 10)]
        self.assertEqual(bear.rank_actions(actions, 20)[0]['action'], 'test')

    def test_invalid_cost_and_budget_do_not_select_actions(self):
        for cost in [0, -1, float('nan'), float('inf')]:
            with self.assertRaises(ValueError):
                bear.rank_actions([bear.Action('read', .1, cost)], 100)
        with self.assertRaises(ValueError):
            bear.rank_actions([], float('nan'))

    def test_myopic_stopping_has_a_complementarity_counterexample(self):
        # Neither evidence fragment alone enables a patch, but their pair does.
        actions = [bear.Action('e1', 0., 1, True), bear.Action('e2', 0., 1, True)]
        self.assertEqual(bear.rank_actions(actions, 2), [])
        joint_value = {frozenset(): 0, frozenset(['e1']): 0,
                       frozenset(['e2']): 0, frozenset(['e1', 'e2']): 1}
        self.assertEqual(joint_value[frozenset(['e1', 'e2'])], 1)

    def test_fingerprint_changes_for_edits_and_new_source_files(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            subprocess.run(['git', 'init', '-q', directory], check=True)
            subprocess.run(['git', '-C', directory, '-c', 'user.name=BEAR test',
                            '-c', 'user.email=local@example.invalid', 'commit', '-qm', 'baseline', '--allow-empty'], check=True)
            initial = bear.patch_fingerprint(root)
            (root / 'new.py').write_text('x = 1\n')
            new = bear.patch_fingerprint(root)
            self.assertNotEqual(initial, new)
            (root / 'new.py').write_text('x = 2\n')
            self.assertNotEqual(new, bear.patch_fingerprint(root))

    def test_retriever_indexes_async_and_ignores_malformed_files(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'app.py').write_text('async def validate_payload(value):\n    return value\n')
            (root / 'broken.py').write_text('def bad(:\n')
            completed = subprocess.run([sys.executable, str(SCRIPT), '--mode', 'retrieve', '--query', 'validate payload'],
                                       cwd=root, capture_output=True, text=True, check=True)
            result = json.loads(completed.stdout)
            self.assertTrue(result['results'][0]['async'])
            self.assertEqual(result['parse_errors'], 1)

    def test_adk_materialization_retains_workspace_lookup(self):
        with tempfile.TemporaryDirectory() as directory, tempfile.TemporaryDirectory() as skill_dir:
            root = Path(directory)
            subprocess.run(['git', 'init', '-q', directory], check=True)
            (root / 'app.py').write_text('async def validate_payload(value):\n    return value\n')
            target = Path(skill_dir) / 'scripts/bear.py'
            target.parent.mkdir()
            target.write_text(SCRIPT.read_text())
            env = dict(os.environ, PWD=str(root))
            completed = subprocess.run([sys.executable, str(target), '--mode', 'retrieve', '--query', 'validate payload'],
                                       cwd=skill_dir, env=env, capture_output=True, text=True, check=True)
            self.assertEqual(json.loads(completed.stdout)['results'][0]['file'], 'app.py')

    def test_harness_scratch_file_does_not_look_like_a_patch(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            subprocess.run(['git', 'init', '-q', directory], check=True)
            subprocess.run(['git', '-C', directory, '-c', 'user.name=BEAR test',
                            '-c', 'user.email=local@example.invalid', 'commit', '-qm', 'baseline', '--allow-empty'], check=True)
            initial = bear.patch_fingerprint(root)
            (root / '.adk_exec_12345678.py').write_text('print(1)\n')
            self.assertEqual(initial, bear.patch_fingerprint(root))


if __name__ == '__main__':
    unittest.main()
