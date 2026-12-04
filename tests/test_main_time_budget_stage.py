import io
from pathlib import Path
import unittest
from zipfile import ZipFile

from scripts.stage_main_time_budget import bundle_files, make_five_minutes, policy_orders


ROOT = Path(__file__).resolve().parents[1]
BASELINE = ROOT / 'artifacts/main_31b_fixed_20261114/agent.zip'


class MainTimeBudgetStageTests(unittest.TestCase):
    def test_five_minutes_preserves_scored_bundle_file_bytes(self):
        original = bundle_files(BASELINE.read_bytes())
        candidate = bundle_files(make_five_minutes(BASELINE.read_bytes()))
        self.assertEqual(original.keys(), candidate.keys())
        self.assertEqual(
            [name for name in original if original[name] != candidate[name]],
            ['eval_config.yaml'],
        )
        self.assertEqual(candidate['eval_config.yaml'],
                         original['eval_config.yaml'].replace(b'max_time_minutes: 4', b'max_time_minutes: 5'))

    def test_archive_rejects_duplicate_and_escaping_members(self):
        for names in [('../agent.yaml',), ('agent.yaml', './agent.yaml')]:
            with self.subTest(names=names):
                archive = io.BytesIO()
                with ZipFile(archive, 'w') as files:
                    for name in names:
                        files.writestr(name, '')
                with self.assertRaises(ValueError):
                    bundle_files(archive.getvalue())

    def test_order_is_reproducible_and_balanced_in_each_repository(self):
        tasks = [{'repo': repo, 'instance_id': f'{repo}_{n}'}
                 for repo in ['rich', 'fastapi'] for n in range(8)]
        policies = ['time_4m', 'time_5m', 'time_8m']
        orders = policy_orders(tasks, policies)
        self.assertEqual(orders, policy_orders(tasks[::-1], policies))
        for repo in ['rich', 'fastapi']:
            block = [orders[t['instance_id']] for t in tasks if t['repo'] == repo]
            for position in range(len(policies)):
                counts = [sum(order[position] == policy for order in block) for policy in policies]
                self.assertLessEqual(max(counts) - min(counts), 1)
