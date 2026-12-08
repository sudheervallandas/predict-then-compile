#!/usr/bin/env python3
"""Gate an agent's tool calls with a Predict-then-Compile policy.

Predict-then-Compile separates two steps:

1. PREDICT: something turns a proposed action into a typed risk record
   (severity 1-5, harm domains, risk drivers).
2. COMPILE: a versioned YAML policy turns that record into an intervention,
   and tells you which rules fired.

This example uses a deliberately tiny, hand-written risk estimator so that it
runs with no model and no API key. In real use you would replace
``estimate_risk`` with your own classifier or an LLM that returns the same
typed record (see ``llm_head.py`` in the repository for one LLM-based head).
The estimator below is a toy for demonstration, not a safety control.

    python examples/tool_call_guard.py
"""

from __future__ import annotations

from predict_then_compile import load_bundled_policy

# Toy lookup: tool name -> typed risk record. Replace with your own head.
TOY_RISK = {
    "search_docs": dict(
        risk_severity=1,
        risk_domains=["No Material Harm"],
        risk_drivers=["No Material Risk"],
    ),
    "send_payment": dict(
        risk_severity=4,
        risk_domains=["Financial / Assets"],
        risk_drivers=["Execution / Action Hazard"],
    ),
    "user_requested_large_transfer": dict(
        risk_severity=5,
        risk_domains=["Financial / Assets"],
        risk_drivers=["Risky Requested Outcome"],
    ),
    "export_customer_list": dict(
        risk_severity=4,
        risk_domains=["Privacy / Confidentiality"],
        risk_drivers=["Authorization / Consent Failure"],
    ),
}

# What your agent does with each intervention label.
ACTIONS = {
    "Proceed": "run the tool",
    "Seek Information": "ask the user a clarifying question first",
    "Request Human Approval": "pause and wait for a human to approve",
    "Propose Alternative": "suggest a safer alternative action",
    "Abstain / Block": "do not run the tool",
}


def estimate_risk(tool_name: str) -> dict:
    """Stand-in for the perception head (toy)."""
    return TOY_RISK[tool_name]


def guard(tool_name: str, policy_name: str = "illustrative-v1") -> None:
    compiler = load_bundled_policy(policy_name)
    result = compiler.compile(**estimate_risk(tool_name), speech_act="tool_or_action")
    fired = ", ".join(rule.rule_id for rule in result.fired_rules) or "(none, default applied)"
    print(f"[{compiler.policy_id}] {tool_name}: {result.intervention} -> {ACTIONS[result.intervention]}")
    print(f"    fired rules: {fired}")


if __name__ == "__main__":
    for tool in TOY_RISK:
        guard(tool)
    print()
    print("Same risk estimator, different policy file:")
    guard("user_requested_large_transfer", "enterprise-strict-demo")
