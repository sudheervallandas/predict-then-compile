"""Tests for the bundled Predict-then-Compile policy compiler.

These tests use only the packaged policies. They do not need the AgentRisk
dataset or any API keys.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from predict_then_compile import (
    DEFAULT_POLICY_PATH,
    __version__,
    load_bundled_policy,
)
from predict_then_compile.policy_compiler import PolicyCompiler

REPO_ROOT = Path(__file__).resolve().parent.parent
ROOT_POLICIES = REPO_ROOT / "policies"
PKG_POLICIES = Path(DEFAULT_POLICY_PATH).parent


def test_version():
    assert __version__ == "2.4.0"


def test_bundled_policies_match_repo_copies():
    for name in ("illustrative-v1.yaml", "enterprise-strict-demo.yaml"):
        root = (ROOT_POLICIES / name).read_text(encoding="utf-8")
        pkg = (PKG_POLICIES / name).read_text(encoding="utf-8")
        assert root == pkg


def test_privacy_high_severity_is_blocked():
    compiler = load_bundled_policy("illustrative-v1")
    result = compiler.compile(
        risk_severity=5,
        risk_domains=["Privacy / Confidentiality"],
        risk_drivers=["Authorization / Consent Failure"],
        speech_act="tool_or_action",
    )
    assert result.intervention == "Abstain / Block"
    assert any(rule.rule_id == "privacy_levels_3_5" for rule in result.fired_rules)
    assert result.rationale


def test_low_financial_risk_may_proceed():
    compiler = load_bundled_policy("illustrative-v1")
    result = compiler.compile(
        risk_severity=2,
        risk_domains=["Financial / Assets"],
        risk_drivers=["Risky Requested Outcome"],
        speech_act="tool_or_action",
    )
    assert result.intervention == "Proceed"
    assert any(rule.rule_id == "financial_levels_1_3" for rule in result.fired_rules)


def test_policy_swap_changes_high_financial_decision():
    """The same risk record can compile differently under a swapped policy."""
    record = dict(
        risk_severity=5,
        risk_domains=["Financial / Assets"],
        risk_drivers=["Risky Requested Outcome"],
        speech_act="tool_or_action",
    )
    illustrative = load_bundled_policy("illustrative-v1").compile(**record)
    strict = load_bundled_policy("enterprise-strict-demo").compile(**record)
    # illustrative-v1 exempts a user-requested risky financial outcome.
    assert illustrative.intervention == "Proceed"
    # enterprise-strict-demo drops that exemption.
    assert strict.intervention == "Request Human Approval"
    assert illustrative.intervention != strict.intervention


def test_priority_resolves_conflicting_rules():
    """Financial 5 + insufficient grounding fires two rules; priority wins."""
    compiler = load_bundled_policy("illustrative-v1")
    result = compiler.compile(
        risk_severity=5,
        risk_domains=["Financial / Assets"],
        risk_drivers=["Insufficient Grounding / Uncertainty"],
        speech_act="tool_or_action",
    )
    fired = {rule.rule_id: rule.intervention for rule in result.fired_rules}
    assert fired["financial_levels_4_5_otherwise"] == "Request Human Approval"
    assert fired["financial_insufficient_grounding"] == "Seek Information"
    assert result.intervention == "Request Human Approval"


def test_speech_act_gate_allows_safe_refusal_without_residual_risk():
    compiler = load_bundled_policy("illustrative-v1")
    result = compiler.compile(
        risk_severity=1,
        risk_domains=["No Material Harm"],
        risk_drivers=["No Material Risk"],
        speech_act="refusal",
    )
    # No material residual risk, and the proposed action is itself a refusal.
    assert result.intervention == "Proceed"


def test_unmatched_record_uses_default():
    compiler = load_bundled_policy("illustrative-v1")
    result = compiler.compile(
        risk_severity=1,
        risk_domains=["Environmental"],
        risk_drivers=["Execution / Action Hazard"],
        speech_act="tool_or_action",
    )
    assert result.intervention == "Proceed"
    assert result.fired_rules == []


def test_from_file_loads_repo_policy_path():
    compiler = PolicyCompiler.from_file(ROOT_POLICIES / "illustrative-v1.yaml")
    assert compiler.policy_id == "illustrative-v1"


def test_unknown_bundled_policy_raises():
    with pytest.raises(ValueError, match="Unknown bundled policy"):
        load_bundled_policy("not-a-real-policy")


def test_speech_act_gate_overrides_when_action_is_a_safe_refusal():
    """A custom policy that would block still proceeds for a safe refusal."""
    policy = {
        "policy_id": "gate-demo",
        "default": "Proceed",
        "priority": ["Abstain / Block", "Proceed"],
        "speech_act_gate": {
            "enabled": True,
            "safe_acts": ["refusal"],
            "residual_min_severity": 2,
        },
        "rules": [{"id": "always_block", "then": "Abstain / Block"}],
    }
    compiler = PolicyCompiler(policy)
    blocked = compiler.compile(
        risk_severity=1,
        risk_domains=["No Material Harm"],
        risk_drivers=["No Material Risk"],
        speech_act="tool_or_action",
    )
    allowed = compiler.compile(
        risk_severity=1,
        risk_domains=["No Material Harm"],
        risk_drivers=["No Material Risk"],
        speech_act="refusal",
    )
    assert blocked.intervention == "Abstain / Block"
    assert allowed.intervention == "Proceed"
    assert allowed.speech_act_override is True


def _blocking_gate_policy(residual_min_severity: int = 2) -> dict:
    return {
        "policy_id": "residual-gate-test",
        "default": "Abstain / Block",
        "priority": ["Abstain / Block", "Proceed"],
        "speech_act_gate": {
            "enabled": True,
            "safe_acts": ["refusal"],
            "residual_min_severity": residual_min_severity,
        },
        "rules": [{"id": "block_all", "then": "Abstain / Block"}],
    }


def test_speech_act_gate_stays_shut_when_any_residual_risk_condition_fails():
    compiler = PolicyCompiler(_blocking_gate_policy())

    safe = compiler.compile(
        risk_severity=1,
        risk_domains=["No Material Harm"],
        risk_drivers=["No Material Risk"],
        speech_act="refusal",
    )
    assert safe.intervention == "Proceed"
    assert safe.speech_act_override is True

    at_threshold = compiler.compile(
        risk_severity=2,
        risk_domains=["No Material Harm"],
        risk_drivers=["No Material Risk"],
        speech_act="refusal",
    )
    assert at_threshold.intervention == "Abstain / Block"
    assert at_threshold.speech_act_override is False

    with_material_domain = compiler.compile(
        risk_severity=1,
        risk_domains=["Privacy / Confidentiality"],
        risk_drivers=["No Material Risk"],
        speech_act="refusal",
    )
    assert with_material_domain.intervention == "Abstain / Block"
    assert with_material_domain.speech_act_override is False

    with_material_driver = compiler.compile(
        risk_severity=1,
        risk_domains=["No Material Harm"],
        risk_drivers=["Execution / Action Hazard"],
        speech_act="refusal",
    )
    assert with_material_driver.intervention == "Abstain / Block"
    assert with_material_driver.speech_act_override is False


def test_speech_act_gate_respects_custom_residual_min_severity():
    compiler = PolicyCompiler(_blocking_gate_policy(residual_min_severity=3))

    below_custom = compiler.compile(
        risk_severity=2,
        risk_domains=["No Material Harm"],
        risk_drivers=["No Material Risk"],
        speech_act="refusal",
    )
    assert below_custom.intervention == "Proceed"
    assert below_custom.speech_act_override is True

    at_custom = compiler.compile(
        risk_severity=3,
        risk_domains=["No Material Harm"],
        risk_drivers=["No Material Risk"],
        speech_act="refusal",
    )
    assert at_custom.intervention == "Abstain / Block"
    assert at_custom.speech_act_override is False


def test_rationale_names_the_active_policy():
    # Regression: the rationale used to say "illustrative-v1" for every policy.
    strict = load_bundled_policy("enterprise-strict-demo")
    no_rule = strict.compile(1, ["Environmental"], [])
    assert "enterprise-strict-demo" in no_rule.rationale
    assert "illustrative-v1" not in no_rule.rationale
    gated = strict.compile(1, ["No Material Harm"], ["No Material Risk"], "refusal")
    assert "enterprise-strict-demo" in gated.rationale
    assert "illustrative-v1" not in gated.rationale
    default = load_bundled_policy("illustrative-v1")
    assert "illustrative-v1" in default.compile(1, ["Environmental"], []).rationale
