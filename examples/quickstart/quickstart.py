from predict_then_compile import PolicyCompiler

policy = PolicyCompiler.from_file("my-policy.yaml")          # strict validation is on by default

record = dict(                                               # what your "perception head" would predict
    risk_severity=4,
    risk_domains=["Financial / Assets"],
    risk_drivers=["Execution / Action Hazard"],
    speech_act="tool_or_action",
)
result = policy.compile(**record)
print(result.intervention)                                   # Request Human Approval
print([r.rule_id for r in result.fired_rules])               # ['payments_need_approval']
print(result.rationale)

# Change the policy, not the model: edit my-policy.yaml (say, severity [3, 4, 5] -> [5]),
# rerun, and the decision changes.

# Bad input fails closed instead of falling through to the default:
try:
    policy.compile(risk_severity=9, risk_domains=["Financial / Assets"], risk_drivers=[])
except ValueError as e:
    print("refused:", e)
