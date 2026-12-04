import copy
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from freeze_matched_schedule import schedule


class FreezeMatchedScheduleTests(unittest.TestCase):
    def test_balances_policy_order_per_repository_deterministically(self):
        plan = json.loads((Path(__file__).resolve().parents[1] / "configs" /
                           "architecture_next_v3_confirmatory.json").read_text())
        first = schedule(plan)
        second = schedule(copy.deepcopy(plan))
        self.assertEqual(first, second)
        self.assertEqual(len(first["assignments"]), 45)
        for counts in first["policy_first_counts"].values():
            self.assertLessEqual(
                abs(counts.get("matched_control", 0) - counts.get("early_patch_matched", 0)), 1
            )
        self.assertEqual(
            {row["instance_id"] for row in first["assignments"]},
            {task["instance_id"] for task in plan["tasks"]},
        )

    def test_rejects_task_list_not_in_preregistered_hash_order(self):
        plan = {"tasks": [
            {"instance_id": "a", "repo": "r"},
            {"instance_id": "b", "repo": "r"},
        ]}
        ids = [task["instance_id"] for task in plan["tasks"]]
        self.assertNotEqual(ids, sorted(ids, key=lambda item: __import__("hashlib").sha256(item.encode()).hexdigest()))
        with self.assertRaises(ValueError):
            schedule(plan)


if __name__ == "__main__":
    unittest.main()
