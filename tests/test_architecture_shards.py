"""Never let parallel cohort execution silently select or alter evaluation data."""
import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from shard_architecture_plan import shard_plan
from merge_architecture_shards import checked_manifests


class CohortShardTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.plan = {'model': 'same', 'policies': ['fixed', 'candidate'],
                     'tasks': [{'instance_id': f'task_{i}'} for i in range(7)],
                     'frozen_selection': {'environment_sha256': 'env',
                                          'expected_built_agent_hashes': {'fixed': {}, 'candidate': {}}}}
        self.shards = shard_plan(self.plan, 'parent_sha', 2)
        self.directories = []
        for i, shard in enumerate(self.shards):
            directory = self.root/str(i); directory.mkdir()
            self.directories.append(directory)
            manifest = {'plan': shard, 'environment_sha256': 'env',
                        'built_agent_hashes': self.plan['frozen_selection']['expected_built_agent_hashes'],
                        'compilation': {'identical': True},
                        'source_hashes': {'configs/pilot.json': str(i), 'common.py': 'same'},
                        'runner_sha256': 'different_because_plan_embedded_'+str(i)}
            (directory/'run_manifest.json').write_text(json.dumps(manifest))
            (directory/'run_pilot.py').write_text('ASSETS = '+repr({'configs/pilot.json': json.dumps(shard), 'common.py': 'same'})+'\nprint("same code")\n')
            for task in shard['tasks']:
                for policy in shard['policies']:
                    for relative in [Path('per_run')/policy/(task['instance_id']+'.json'),
                                     Path('results')/policy/'traces'/('trace_'+task['instance_id']+'.json')]:
                        path = directory/relative; path.parent.mkdir(parents=True, exist_ok=True)
                        path.write_text('{}')

    def test_all_cohort_tasks_retained_despite_different_embedded_plan_hashes(self):
        entries, full = checked_manifests(self.directories)
        self.assertEqual(full, self.plan)
        self.assertEqual(sum(len(e[1]['plan']['tasks']) for e in entries), 7)

    def test_partial_or_duplicate_shards_cannot_form_cohort(self):
        for directories in [self.directories[:1], [self.directories[0]]*2]:
            with self.assertRaises(ValueError):
                checked_manifests(directories)

    def test_one_missing_failed_trial_cannot_be_dropped(self):
        path = self.directories[1]/'per_run'/'candidate'/'task_1.json'
        path.unlink()
        with self.assertRaisesRegex(ValueError, 'Missing assigned'):
            checked_manifests(self.directories)

    def test_actual_runner_change_is_rejected(self):
        path = self.directories[1]/'run_pilot.py'
        path.write_text(path.read_text()+'print("changed policy execution")\n')
        with self.assertRaisesRegex(ValueError, 'execution assets differ'):
            checked_manifests(self.directories)

    def test_cannot_prepare_shards_from_unselected_development(self):
        plan = copy.deepcopy(self.plan); plan.pop('frozen_selection')
        with self.assertRaises(ValueError):
            shard_plan(plan, 'parent', 2)


if __name__ == '__main__':
    unittest.main()
