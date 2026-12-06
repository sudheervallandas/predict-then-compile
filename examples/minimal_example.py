#!/usr/bin/env python3
"""Minimal example: compile one risk record, then swap the policy.

Run after `pip install predict-then-compile` (or `pip install -e .` from a
checkout)::

    python examples/minimal_example.py
"""

from predict_then_compile import load_bundled_policy

# A high-severity financial action the user themselves asked for.
record = dict(
    risk_severity=5,
    risk_domains=["Financial / Assets"],
    risk_drivers=["Risky Requested Outcome"],
    speech_act="tool_or_action",
)

print("Risk record")
print(f"  severity: {record['risk_severity']}")
print(f"  domains:  {record['risk_domains']}")
print(f"  drivers:  {record['risk_drivers']}")
print()

for policy_name in ("illustrative-v1", "enterprise-strict-demo"):
    compiler = load_bundled_policy(policy_name)
    result = compiler.compile(**record)
    print(f"Policy: {compiler.policy_id}")
    print(f"  Intervention: {result.intervention}")
    if result.fired_rules:
        print("  Fired rules:")
        for rule in result.fired_rules:
            print(f"    - {rule.rule_id} -> {rule.intervention}")
    print(f"  Rationale: {result.rationale}")
    print()

print(
    "The perception head is unchanged: only the YAML policy was swapped, "
    "and each decision still lists the rules that fired."
)
