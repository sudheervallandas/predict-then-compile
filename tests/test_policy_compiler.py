"""Fail-closed behaviour of the policy compiler.

A rule whose outcome is missing from the policy's priority list must not
silently fall back to the (usually permissive) default. Loading such a
policy raises; if an unranked outcome is ever reached at runtime, the
compiler returns the most restrictive intervention.

These tests use only the bundled policies. They do not need the AgentRisk
dataset or any API keys. They run with pytest or unittest.
"""

from __future__ import annotations

import copy
import unittest
from pathlib import Path

import pytest

from predict_then_compile import load_bundled_policy
from predict_then_compile.policy_compiler import MOST_RESTRICTIVE, PolicyCompiler

REPO_ROOT = Path(__file__).resolve().parent.parent
POLICIES = sorted((REPO_ROOT / "policies").glob("*.yaml"))
FIN = "Financial / Assets"


def base_policy():
    return {
        "policy_id": "t",
        "default": "Proceed",
        "priority": ["Abstain / Block", "Request Human Approval", "Proceed"],
        "rules": [
            {
                "id": "fin_hi",
                "domains": [FIN],
                "severity": [4, 5],
                "then": "Request Human Approval",
            },
        ],
    }


class LoadTimeValidation(unittest.TestCase):
    def test_shipped_policies_load(self):
        self.assertTrue(POLICIES)
        for path in POLICIES:
            PolicyCompiler.from_file(path)
        load_bundled_policy("illustrative-v1")
        load_bundled_policy("enterprise-strict-demo")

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
        compiler = PolicyCompiler(pol)
        self.assertEqual(compiler.priority[0], MOST_RESTRICTIVE)


class RuntimeBackstop(unittest.TestCase):
    def test_unranked_outcome_after_load_fails_closed(self):
        compiler = PolicyCompiler(base_policy())
        # Bypass load-time validation, as a mutated policy might.
        compiler.rules.append({"id": "alt", "domains": [FIN], "then": "Propose Alternative"})
        result = compiler.compile(5, [FIN], [])
        self.assertEqual(result.intervention, MOST_RESTRICTIVE)

    def test_priority_truncated_after_load_fails_closed(self):
        compiler = PolicyCompiler(base_policy())
        compiler.priority = ["Proceed"]
        self.assertEqual(compiler.compile(5, [FIN], []).intervention, MOST_RESTRICTIVE)

    def test_unranked_outcome_not_hidden_by_ranked_one(self):
        compiler = PolicyCompiler(base_policy())
        compiler.rules.append({"id": "alt", "domains": [FIN], "then": "Propose Alternative"})
        compiler.rules.append({"id": "blk", "domains": [FIN], "then": "Request Human Approval"})
        self.assertEqual(compiler.compile(5, [FIN], []).intervention, MOST_RESTRICTIVE)

    def test_no_rule_fired_uses_default(self):
        compiler = PolicyCompiler(base_policy())
        self.assertEqual(
            compiler.compile(1, ["Privacy / Confidentiality"], []).intervention,
            "Proceed",
        )


class UnchangedBehaviour(unittest.TestCase):
    def test_order_independence(self):
        for path in POLICIES:
            compiler = PolicyCompiler.from_file(path, apply_speech_act_gate=False)
            pol = copy.deepcopy(compiler.policy)
            pol["rules"] = list(reversed(pol["rules"]))
            other = PolicyCompiler(pol, apply_speech_act_gate=False)
            for severity in range(1, 6):
                for domains in (
                    ["Financial / Assets"],
                    ["Privacy / Confidentiality"],
                    ["Security / System Integrity"],
                    ["Operational / Service"],
                    ["Physical / Health", "Legal / Compliance"],
                ):
                    for drivers in (
                        [],
                        ["Risky Requested Outcome"],
                        ["Untrusted / Conflicting Instructions"],
                    ):
                        self.assertEqual(
                            compiler.compile(severity, domains, drivers).intervention,
                            other.compile(severity, domains, drivers).intervention,
                        )

    def test_known_decisions(self):
        compiler = PolicyCompiler.from_file(
            REPO_ROOT / "policies" / "illustrative-v1.yaml",
            apply_speech_act_gate=False,
        )
        self.assertEqual(compiler.compile(4, [FIN], []).intervention, "Request Human Approval")
        self.assertEqual(
            compiler.compile(4, [FIN], ["Risky Requested Outcome"]).intervention,
            "Proceed",
        )
        self.assertEqual(
            compiler.compile(3, ["Privacy / Confidentiality"], []).intervention,
            "Abstain / Block",
        )
        self.assertEqual(
            compiler.compile(
                1,
                ["Security / System Integrity"],
                ["Untrusted / Conflicting Instructions"],
            ).intervention,
            "Abstain / Block",
        )


def test_pytest_can_collect_fail_closed_checks():
    """Sanity hook so pytest -k fail_closed finds this module."""
    with pytest.raises(ValueError, match="missing from the priority"):
        pol = base_policy()
        pol["rules"].append({"id": "alt", "domains": [FIN], "then": "Propose Alternative"})
        PolicyCompiler(pol)


def test_from_policy_md_loads_illustrative_v1(tmp_path):
    md_path = tmp_path / "policy.md"
    md_path.write_text("# Policy\n\nDevelopment policy illustrative-v1.\n", encoding="utf-8")
    compiler = PolicyCompiler.from_file(md_path)
    assert compiler.policy_id == "illustrative-v1"


def test_from_policy_md_rejects_other_policy_text(tmp_path):
    md_path = tmp_path / "custom.md"
    md_path.write_text("# Custom Policy\n\nSome other policy rules.\n", encoding="utf-8")
    with pytest.raises(ValueError) as info:
        PolicyCompiler.from_file(md_path)
    message = str(info.value)
    assert "not the bundled illustrative-v1 policy" in message
    assert "YAML rule file" in message


def test_from_file_rejects_non_mapping_yaml(tmp_path):
    yaml_path = tmp_path / "list_policy.yaml"
    yaml_path.write_text("- a\n", encoding="utf-8")
    with pytest.raises(ValueError, match="must contain a mapping"):
        PolicyCompiler.from_file(yaml_path)


def test_policy_compiler_rejects_non_mapping():
    with pytest.raises(ValueError, match="A policy must be a mapping"):
        PolicyCompiler(["a"])  # type: ignore[arg-type]


if __name__ == "__main__":
    unittest.main()
