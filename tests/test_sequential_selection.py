"""Selection must compare within models and retain every registered round."""
import copy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from select_sequential_candidate import rank_rounds

IDS = {f'task_{i}' for i in range(6)}


def round_fixture(model, counts):
    rows = [{'instance_id': instance, 'policy': policy,
             'status': 'accepted' if i < accepted else 'rejected', 'reviewed': True,
             'agent_phase_seconds_including_setup': 20}
            for policy, accepted in counts.items() for i, instance in enumerate(sorted(IDS))]
    analysis = {'review_complete': True, 'environment_sha256': 'same', 'rows': rows}
    manifest = {'plan': {'model': f'gemma-4-{model}-it-qat-w4a16-ct', 'seed': 42,
                         'per_task_seconds': 240, 'max_tool_calls': 40,
                         'policies': list(counts), 'tasks': [{'instance_id': t} for t in IDS]}}
    return analysis, manifest


class SequentialSelectionTests(unittest.TestCase):
    def setUp(self):
        self.small = round_fixture('e4b', {'fixed': 2, 'official_prompt': 1, 'staged_history': 2, 'staged_compact': 3})
        self.large = round_fixture('12b', {'fixed': 4, 'official_prompt': 3, 'staged_history': 4, 'staged_compact': 4})

    def test_higher_base_model_score_is_not_architecture_improvement(self):
        result = rank_rounds([self.small, self.large], IDS)
        self.assertEqual(result['selected']['model'], 'gemma-4-e4b-it-qat-w4a16-ct')
        self.assertEqual(len(result['eligible_ranked']), 1)

    def test_do_not_select_before_second_round(self):
        with self.assertRaises(ValueError):
            rank_rounds([self.small], IDS)

    def test_no_forced_winner_when_every_candidate_ties(self):
        small = round_fixture('e4b', {'fixed': 3, 'official_prompt': 1, 'staged_history': 2, 'staged_compact': 3})
        self.assertIsNone(rank_rounds([small, self.large], IDS)['selected'])

    def test_unresolved_trial_blocks_selection_even_in_losing_round(self):
        large = copy.deepcopy(self.large)
        large[0]['rows'][0]['status'] = 'infrastructure_error'
        with self.assertRaises(ValueError):
            rank_rounds([self.small, large], IDS)


if __name__ == '__main__':
    unittest.main()
