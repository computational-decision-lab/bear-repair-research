"""Check that an improvement confined to one repository stays visible as such."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from analyze_architecture import repository_sensitivity


class RepositorySensitivityTests(unittest.TestCase):
    def test_single_repository_gain_disappears_when_that_repository_is_left_out(self):
        pairs=[{'instance_id':'a','fixed':False,'bear':True},
               {'instance_id':'b','fixed':True,'bear':True},
               {'instance_id':'c','fixed':False,'bear':False}]
        result=repository_sensitivity(pairs,{'a':'repoA','b':'repoB','c':'repoC'})
        self.assertEqual(result['by_repository']['repoA']['difference_candidate_minus_control'],1)
        self.assertEqual(result['leave_one_repository_out']['repoA']['difference_candidate_minus_control'],0)
        self.assertEqual(result['leave_one_repository_out']['repoB']['difference_candidate_minus_control'],.5)


if __name__=='__main__':
    unittest.main()
