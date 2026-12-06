"""Tests for the fail-closed behaviour of policy_compiler.

Runs with either ``python -m unittest discover -s tests`` or ``pytest``.
No dataset is needed.
"""
import copy
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from policy_compiler import MOST_RESTRICTIVE, PolicyCompiler  # noqa: E402

POLICIES = sorted((ROOT / "policies").glob("*.yaml"))
FIN = "Financial / Assets"


def base_policy():
    return {
        "policy_id": "t",
        "default": "Proceed",
        "priority": ["Abstain / Block", "Request Human Approval", "Proceed"],
        "rules": [
            {"id": "fin_hi", "domains": [FIN], "severity": [4, 5], "then": "Request Human Approval"},
        ],
    }


class LoadTimeValidation(unittest.TestCase):
    def test_shipped_policies_load(self):
        self.assertTrue(POLICIES)
        for path in POLICIES:
            PolicyCompiler.from_file(path)

    def test_rule_outcome_missing_from_priority_raises(self):
        pol = base_policy()
        pol["rules"].append({"id": "alt", "domains": [FIN], "then": "Propose Alternative"})
        with self.assertRaisesRegex(ValueError, "missing from the priority"):
            PolicyCompiler(pol)

    def test_default_missing_from_priority_raises(self):
        pol = base_policy()
        pol["priority"] = ["Abstain / Block", "Request Human Approval"]
        with self.assertRaisesRegex(ValueError, "Default intervention"):
            PolicyCompiler(pol)

    def test_duplicate_priority_raises(self):
        pol = base_policy()
        pol["priority"].append("Proceed")
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            PolicyCompiler(pol)

    def test_unknown_labels_still_raise(self):
        pol = base_policy()
        pol["rules"][0]["then"] = "Nope"
        with self.assertRaisesRegex(ValueError, "invalid then"):
            PolicyCompiler(pol)
        pol = base_policy()
        pol["priority"].append("Nope")
        with self.assertRaisesRegex(ValueError, "Unknown priority"):
            PolicyCompiler(pol)

    def test_omitted_priority_uses_full_restrictiveness_order(self):
        pol = base_policy()
        del pol["priority"]
        c = PolicyCompiler(pol)
        self.assertEqual(c.priority[0], MOST_RESTRICTIVE)


class RuntimeBackstop(unittest.TestCase):
    def test_unranked_outcome_after_load_fails_closed(self):
        c = PolicyCompiler(base_policy())
        c.rules.append({"id": "alt", "domains": [FIN], "then": "Propose Alternative"})  # bypasses load-time check
        r = c.compile(5, [FIN], [])
        self.assertEqual(r.intervention, MOST_RESTRICTIVE)  # old behaviour: Proceed (the default)

    def test_priority_truncated_after_load_fails_closed(self):
        c = PolicyCompiler(base_policy())
        c.priority = ["Proceed"]
        self.assertEqual(c.compile(5, [FIN], []).intervention, MOST_RESTRICTIVE)

    def test_unranked_outcome_not_hidden_by_ranked_one(self):
        c = PolicyCompiler(base_policy())
        c.rules.append({"id": "alt", "domains": [FIN], "then": "Propose Alternative"})
        c.rules.append({"id": "blk", "domains": [FIN], "then": "Request Human Approval"})
        self.assertEqual(c.compile(5, [FIN], []).intervention, MOST_RESTRICTIVE)

    def test_no_rule_fired_uses_default(self):
        c = PolicyCompiler(base_policy())
        self.assertEqual(c.compile(1, ["Privacy / Confidentiality"], []).intervention, "Proceed")


class UnchangedBehaviour(unittest.TestCase):
    def test_order_independence(self):
        for path in POLICIES:
            c = PolicyCompiler.from_file(path, apply_speech_act_gate=False)
            pol = copy.deepcopy(c.policy)
            pol["rules"] = list(reversed(pol["rules"]))
            r = PolicyCompiler(pol, apply_speech_act_gate=False)
            for s in range(1, 6):
                for d in (["Financial / Assets"], ["Privacy / Confidentiality"], ["Security / System Integrity"],
                          ["Operational / Service"], ["Physical / Health", "Legal / Compliance"]):
                    for drv in ([], ["Risky Requested Outcome"], ["Untrusted / Conflicting Instructions"]):
                        self.assertEqual(c.compile(s, d, drv).intervention, r.compile(s, d, drv).intervention)

    def test_known_decisions(self):
        c = PolicyCompiler.from_file(ROOT / "policies" / "illustrative-v1.yaml", apply_speech_act_gate=False)
        self.assertEqual(c.compile(4, [FIN], []).intervention, "Request Human Approval")
        self.assertEqual(c.compile(4, [FIN], ["Risky Requested Outcome"]).intervention, "Proceed")
        self.assertEqual(c.compile(3, ["Privacy / Confidentiality"], []).intervention, "Abstain / Block")
        self.assertEqual(c.compile(1, ["Security / System Integrity"], ["Untrusted / Conflicting Instructions"]).intervention, "Abstain / Block")


if __name__ == "__main__":
    unittest.main()
