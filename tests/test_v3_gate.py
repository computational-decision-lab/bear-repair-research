import unittest

from scripts.check_v3_gate import check


class V3GateTests(unittest.TestCase):
    def test_gate_requires_review_identity_and_both_pilot_criteria(self):
        identity = {
            "kernel_terminal_status": "COMPLETE",
            "all_frozen_assets_match": True,
            "all_assigned_raw_and_trace_files_present": True,
            "environment_matches_qualification": True,
            "outcome_review_complete": False,
        }
        review = {"records": [
            {"instance_id": f"issue_{i}", "policy": policy,
             "reviewed": True, "review_complete": True, "infrastructure_failure": False}
            for i in range(12) for policy in ("matched_control", "early_patch_matched")
        ]}
        analysis = {"repair_comparison": {
            "candidate_accepted": 3, "control_accepted": 2,
            "candidate_no_patch": 4, "control_no_patch": 6,
        }}

        self.assertTrue(check(identity, review, analysis)["eligible"])
        analysis["repair_comparison"]["candidate_accepted"] = 1
        self.assertFalse(check(identity, review, analysis)["eligible"])


if __name__ == "__main__":
    unittest.main()
