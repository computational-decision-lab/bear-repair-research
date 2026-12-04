"""Prevent premature selection and inflated claims after the scheduling change."""
import copy
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from select_architecture_pool import rank_pool
from test_sequential_selection import IDS, round_fixture


class PoolTests(unittest.TestCase):
    def setUp(self):
        self.sequential = [round_fixture(model,{'fixed':2,'official_prompt':2,
            'staged_history':2,'staged_compact':2}) for model in ['e4b','12b']]
        self.witness = round_fixture('12b',{'fixed':2,'official_prompt':2,
            'witness_current':2,'witness_paired':3})
        self.primed = round_fixture('e4b',{'fixed':1,'official_prompt':1,
            'guarded':0,'primed_guarded':1})

    def test_missing_witness_or_required_fallback_prevents_selection(self):
        for witness, primed in [(None,self.primed),(self.witness,None)]:
            with self.assertRaises(ValueError):
                rank_pool(self.sequential,witness,primed,IDS)

    def test_paired_must_exceed_the_matched_current_only_control(self):
        witness = round_fixture('12b',{'fixed':2,'official_prompt':2,
            'witness_current':3,'witness_paired':3})
        result = rank_pool(self.sequential,witness,self.primed,IDS)
        self.assertEqual(result['selected']['candidate'],'witness_current')
        self.assertIn('no counterfactual',result['selected']['claim_scope'])

    def test_all_ties_do_not_force_a_winner(self):
        witness = round_fixture('12b',{'fixed':2,'official_prompt':2,
            'witness_current':2,'witness_paired':2})
        self.assertIsNone(rank_pool(self.sequential,witness,self.primed,IDS)['selected'])

    def test_unresolved_losing_trial_still_blocks_selection(self):
        primed = copy.deepcopy(self.primed)
        primed[0]['rows'][0]['status']='infrastructure_error'
        with self.assertRaises(ValueError):
            rank_pool(self.sequential,self.witness,primed,IDS)

    def test_registered_cross_model_ranking_preserves_within_model_eligibility(self):
        primed = round_fixture('e4b',{'fixed':1,'official_prompt':1,
            'guarded':0,'primed_guarded':4})
        result = rank_pool(self.sequential,self.witness,primed,IDS)
        self.assertEqual(result['selected']['candidate'],'primed_guarded')
        self.assertEqual(result['selected']['margin_over_strongest_control'],3)
        self.assertEqual(len(result['eligible_ranked']),2)


if __name__=='__main__':
    unittest.main()
