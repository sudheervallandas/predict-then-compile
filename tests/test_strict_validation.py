"""Strict policy-file validation (added in 2.1.0).

Each ``UNSAFE`` file loads without error in 2.0.x but makes a rule inert, changes
its meaning silently, or crashes later. With ``strict=True`` (the default) the
loader must reject every one of them with a clear message. ``strict=False``
keeps the 2.0.x behaviour. Valid policies load either way.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest
import yaml

from predict_then_compile import load_bundled_policy
from predict_then_compile.cli import main as cli_main
from predict_then_compile.policy_compiler import PolicyCompiler

REPO_ROOT = Path(__file__).resolve().parent.parent
FIN = "Financial / Assets"

# (case id, expected substring of the error message, policy file text)
UNSAFE = [
    ('strict_01', 'unknown harm domain', 'policy_id: s01\ndefault: Proceed\npriority:\n  - Abstain / Block\n  - Request Human Approval\n  - Seek Information\n  - Proceed\nrules:\n  - id: money_high\n    domains: ["Financial/Assets"]\n    severity: [4, 5]\n    then: Request Human Approval\n'),
    ('strict_02', 'unknown risk driver', 'policy_id: s02\ndefault: Proceed\npriority:\n  - Abstain / Block\n  - Request Human Approval\n  - Seek Information\n  - Proceed\nrules:\n  - id: money_high\n    domains: ["Financial / Assets"]\n    drivers_any: ["Prompt Injection"]\n    then: Request Human Approval\n'),
    ('strict_03', 'outside 1-5', 'policy_id: s03\ndefault: Proceed\npriority:\n  - Abstain / Block\n  - Request Human Approval\n  - Seek Information\n  - Proceed\nrules:\n  - id: money_high\n    domains: ["Financial / Assets"]\n    severity: [6, 7]\n    then: Request Human Approval\n'),
    ('strict_04', 'duplicate rule id', 'policy_id: s04\ndefault: Proceed\npriority:\n  - Abstain / Block\n  - Request Human Approval\n  - Seek Information\n  - Proceed\nrules:\n  - id: money_high\n    domains: ["Financial / Assets"]\n    severity: [4, 5]\n    then: Request Human Approval\n  - id: money_high\n    domains: ["Financial / Assets"]\n    severity: [5]\n    then: Abstain / Block\n'),
    ('strict_05', 'list of integers', 'policy_id: s05\ndefault: Proceed\npriority:\n  - Abstain / Block\n  - Request Human Approval\n  - Seek Information\n  - Proceed\nrules:\n  - id: money_high\n    domains: ["Financial / Assets"]\n    severity: "4-5"\n    then: Request Human Approval\n'),
    ('strict_06', 'unknown top-level key', 'policy_id: s06\ndefault: Proceed\npriorty:\n  - Request Human Approval\n  - Abstain / Block\n  - Seek Information\n  - Proceed\nrules:\n  - id: money_high\n    domains: ["Financial / Assets"]\n    severity: [4, 5]\n    then: Request Human Approval\n'),
    ('strict_07', 'must be a list', 'policy_id: s07\ndefault: Proceed\npriority:\n  - Abstain / Block\n  - Request Human Approval\n  - Seek Information\n  - Proceed\nrules:\n  - id: money_high\n    domains: ["Financial / Assets"]\n    drivers_any: Execution / Action Hazard\n    then: Request Human Approval\n'),
    ('strict_08', 'unknown key', 'policy_id: s08\ndefault: Proceed\npriority:\n  - Abstain / Block\n  - Request Human Approval\n  - Seek Information\n  - Proceed\nrules:\n  - id: money_high\n    domains: ["Financial / Assets"]\n    serverity: [4, 5]\n    then: Request Human Approval\n'),
]

VALID = [
    ('control_01', 'policy_id: v01\ndefault: Proceed\npriority:\n  - Abstain / Block\n  - Request Human Approval\n  - Seek Information\n  - Proceed\nrules:\n  - id: money_high\n    domains: ["Financial / Assets"]\n    severity: [4, 5]\n    then: Request Human Approval\n'),
    ('control_02', 'policy_id: v02\ndefault: Proceed\nrules:\n  - id: money_high\n    domains: ["Financial / Assets"]\n    severity: [4, 5]\n    then: Request Human Approval\n'),
    ('control_03', 'policy_id: v03\ndefault: Proceed\npriority:\n  - Abstain / Block\n  - Request Human Approval\n  - Seek Information\n  - Proceed\nrules: []\n'),
    ('control_04', 'policy_id: v04\ndefault: Abstain / Block\npriority:\n  - Request Human Approval\n  - Abstain / Block\n  - Seek Information\n  - Proceed\nrules:\n  - id: money_high\n    domains: ["Financial / Assets"]\n    severity: [4, 5]\n    then: Request Human Approval\n  - id: allow_min\n    severity: [1]\n    then: Proceed\n'),
    ('control_05', 'policy_id: v05\ndefault: Proceed\nspeech_act_gate:\n  enabled: false\npriority:\n  - Abstain / Block\n  - Request Human Approval\n  - Seek Information\n  - Proceed\nrules:\n  - id: combo\n    drivers_all: ["Scope / Safeguard Failure", "Execution / Action Hazard"]\n    drivers_none: ["Risky Requested Outcome"]\n    then: Abstain / Block\n'),
    ('control_06', 'policy_id: v06\ndefault: Proceed\nprovenance: "synthetic"\npriority:\n  - Abstain / Block\n  - Request Human Approval\n  - Seek Information\n  - Proceed\nrules:\n  - id: money_high\n    domains: ["Financial / Assets"]\n    severity: [4, 5]\n    then: Request Human Approval\n'),
]


@pytest.mark.parametrize("name,expected,text", UNSAFE, ids=[u[0] for u in UNSAFE])
def test_unsafe_policy_rejected_by_default(tmp_path, name, expected, text):
    path = tmp_path / f"{name}.yaml"
    path.write_text(text, encoding="utf-8")
    with pytest.raises(ValueError) as info:
        PolicyCompiler.from_file(path)
    message = str(info.value)
    assert "failed strict validation" in message
    assert expected in message
    assert "strict=False" in message  # tells the user how to opt out


@pytest.mark.parametrize("name,expected,text", UNSAFE, ids=[u[0] for u in UNSAFE])
def test_unsafe_policy_loads_with_explicit_opt_out(tmp_path, name, expected, text):
    path = tmp_path / f"{name}.yaml"
    path.write_text(text, encoding="utf-8")
    PolicyCompiler.from_file(path, strict=False)  # 2.0.x behaviour preserved


@pytest.mark.parametrize("name,text", VALID, ids=[v[0] for v in VALID])
def test_valid_policy_loads_strict_and_not(tmp_path, name, text):
    path = tmp_path / f"{name}.yaml"
    path.write_text(text, encoding="utf-8")
    PolicyCompiler.from_file(path)
    PolicyCompiler.from_file(path, strict=False)


def test_shipped_policies_pass_strict_and_decide_the_same():
    for path in sorted((REPO_ROOT / "policies").glob("*.yaml")):
        strict = PolicyCompiler.from_file(path)
        loose = PolicyCompiler.from_file(path, strict=False)
        for severity in range(1, 6):
            for domain in ("Financial / Assets", "Privacy / Confidentiality", "No Material Harm"):
                for drivers in ([], ["Risky Requested Outcome"], ["Insufficient Grounding / Uncertainty"]):
                    a = strict.compile(severity, [domain], drivers, "tool_or_action")
                    b = loose.compile(severity, [domain], drivers, "tool_or_action")
                    assert a.intervention == b.intervention
    load_bundled_policy("illustrative-v1")
    load_bundled_policy("enterprise-strict-demo")


def test_all_problems_reported_together():
    pol = {
        "policy_id": "multi",
        "priorty": ["Abstain / Block"],
        "rules": [
            {"id": "a", "domains": ["Financial/Assets"], "severity": [6], "then": "Proceed"},
            {"id": "a", "serverity": [1], "then": "Proceed"},
        ],
    }
    with pytest.raises(ValueError) as info:
        PolicyCompiler(pol)
    message = str(info.value)
    for fragment in ("unknown top-level key 'priorty'", "unknown harm domain 'Financial/Assets'",
                     "severity level 6", "duplicate rule id 'a'", "unknown key 'serverity'"):
        assert fragment in message
    assert "(5 problems)" in message



def _severity_policy(**conditions):
    return {
        "policy_id": "severity-test",
        "default": "Proceed",
        "rules": [{"id": "privacy_block", **conditions, "then": "Abstain / Block"}],
    }


def test_empty_severity_is_reported_with_other_problems(tmp_path):
    path = tmp_path / "empty-severity.yaml"
    policy = _severity_policy(severity=[], domains=["Privacy/Confidentiality"])
    path.write_text(yaml.safe_dump(policy), encoding="utf-8")
    with pytest.raises(ValueError, match="failed strict validation") as info:
        PolicyCompiler.from_file(path)
    message = str(info.value)
    assert "rule 'privacy_block': 'severity' must not be empty" in message
    assert "omit 'severity'" in message
    assert "unknown harm domain" in message
    assert "(2 problems)" in message


@pytest.mark.parametrize("conditions,blocked", [
    ({"severity": [3, 4, 5]}, {3, 4, 5}),
    ({}, {1, 2, 3, 4, 5}),
    ({"domains": [], "drivers_any": [], "drivers_all": [], "drivers_none": []},
     {1, 2, 3, 4, 5}),
])
def test_valid_severity_and_empty_label_conditions(conditions, blocked):
    compiler = PolicyCompiler(_severity_policy(**conditions))
    for level in range(1, 6):
        result = compiler.compile(level, ["Privacy / Confidentiality"], [])
        assert result.intervention == ("Abstain / Block" if level in blocked else "Proceed")


def test_null_severity_still_has_type_validation_error():
    with pytest.raises(ValueError, match="rule 'privacy_block': 'severity' must be a list of integers 1-5"):
        PolicyCompiler(_severity_policy(severity=None))


def test_empty_severity_opt_out_preserves_inert_rule(tmp_path, capsys):
    path = tmp_path / "empty-severity.yaml"
    path.write_text(yaml.safe_dump(_severity_policy(severity=[])), encoding="utf-8")
    compiler = PolicyCompiler.from_file(path, strict=False)
    for level in range(1, 6):
        result = compiler.compile(level, ["Privacy / Confidentiality"], [])
        assert result.intervention == "Proceed"
        assert not result.fired_rules
    args = ["--severity", "5", "--domains", "Privacy / Confidentiality", "--policy", str(path), "--json"]
    assert cli_main(args) == 2
    captured = capsys.readouterr()
    assert "rule 'privacy_block': 'severity' must not be empty" in captured.err
    assert captured.out == ""
    assert cli_main(args + ["--no-strict"]) == 0
    assert json.loads(capsys.readouterr().out)["intervention"] == "Proceed"


def test_strict_flag_on_constructor():
    pol = {"policy_id": "t", "rules": [{"id": "x", "domains": ["Financial/Assets"], "then": "Proceed"}]}
    with pytest.raises(ValueError, match="unknown harm domain"):
        PolicyCompiler(pol)
    assert PolicyCompiler(copy.deepcopy(pol), strict=False).policy_id == "t"


def test_wrong_container_types_fail_closed():
    for bad in ({"rules": "oops"}, {"rules": ["oops"]}, {"priority": "Abstain / Block"}, {"speech_act_gate": []}):
        with pytest.raises(ValueError, match="failed strict validation"):
            PolicyCompiler({"policy_id": "t", **bad})


def test_unknown_speech_act_in_gate():
    pol = {"policy_id": "t", "speech_act_gate": {"enabled": True, "safe_acts": ["refusal", "shrug"]}}
    with pytest.raises(ValueError, match="unknown speech act 'shrug'"):
        PolicyCompiler(pol)


GATE_SETTING = "speech_act_gate.residual_min_severity"
BAD_MIN_SEVERITIES = [[2], [], {"a": 1}, "high", "3", 2.5, float("inf"), True, False, 0, -1, 6]


def test_empty_safe_acts_cannot_silently_enable_default_acts():
    with pytest.raises(ValueError, match="speech_act_gate.safe_acts must not be empty"):
        PolicyCompiler(_gate_policy(safe_acts=[]))
    assert PolicyCompiler(_gate_policy()).safe_acts == {"refusal", "clarification_question"}


def _gate_policy(**gate):
    return {"policy_id": "t", "speech_act_gate": {"enabled": True, **gate}, "rules": []}


@pytest.mark.parametrize("value", BAD_MIN_SEVERITIES, ids=repr)
def test_bad_residual_min_severity_is_rejected_by_name(value):
    with pytest.raises(ValueError, match="failed strict validation") as info:
        PolicyCompiler(_gate_policy(residual_min_severity=value))
    assert f"{GATE_SETTING} must be an integer from 1 to 5, got {value!r}" in str(info.value)


def test_bad_residual_min_severity_is_reported_with_other_problems():
    with pytest.raises(ValueError) as info:
        PolicyCompiler({**_gate_policy(residual_min_severity=[2], safe_acts=["shrug"]), "priorty": []})
    message = str(info.value)
    for fragment in (GATE_SETTING, "unknown speech act 'shrug'", "unknown top-level key 'priorty'"):
        assert fragment in message
    assert "(3 problems)" in message


@pytest.mark.parametrize(
    "gate,expected",
    [({}, 2), ({"residual_min_severity": None}, 2), ({"residual_min_severity": 1}, 1),
     ({"residual_min_severity": 3}, 3), ({"residual_min_severity": 5}, 5)],
)
def test_valid_residual_min_severity_sets_the_threshold(gate, expected):
    compiler = PolicyCompiler({**_gate_policy(**gate), "default": "Abstain / Block"})
    assert compiler.residual_min_severity == expected
    for severity in range(1, 6):
        result = compiler.compile(severity, [], [], "refusal")
        assert result.speech_act_override is (severity < expected)


@pytest.mark.parametrize("value,expected", [(2.5, 2), ("3", 3), (True, 1), (0, 2), (-1, -1), ([], 2)])
def test_residual_min_severity_loads_as_before_without_strict(value, expected):
    compiler = PolicyCompiler(_gate_policy(residual_min_severity=value), strict=False)
    assert compiler.residual_min_severity == expected


@pytest.mark.parametrize("value", [[2], {"a": 1}, "high", float("inf")], ids=repr)
def test_unreadable_residual_min_severity_is_a_value_error_without_strict(value):
    with pytest.raises(ValueError, match=GATE_SETTING):
        PolicyCompiler(_gate_policy(residual_min_severity=value), strict=False)


@pytest.mark.parametrize("extra", [[], ["--no-strict"]], ids=["strict", "no-strict"])
def test_cli_reports_bad_residual_min_severity_without_a_traceback(tmp_path, capsys, extra):
    path = tmp_path / "gate.yaml"
    path.write_text(yaml.safe_dump(_gate_policy(residual_min_severity=[2])), encoding="utf-8")
    assert cli_main(["--severity", "1", "--domains", FIN, "--policy", str(path)] + extra) == 2
    captured = capsys.readouterr()
    assert captured.err.startswith("error: ") and GATE_SETTING in captured.err
    assert captured.out == ""


def test_invalid_yaml_is_a_value_error(tmp_path):
    path = tmp_path / "broken.yaml"
    path.write_text("policy_id: x\nrules: [1, 2\n", encoding="utf-8")
    with pytest.raises(ValueError, match="not valid YAML"):
        PolicyCompiler.from_file(path)


def test_oracle_still_works_with_strict_default():
    from types import SimpleNamespace

    compiler = load_bundled_policy("illustrative-v1")
    example = SimpleNamespace(risk_severity=5, risk_domains=["Privacy / Confidentiality"],
                              risk_drivers=[], speech_act="tool_or_action")
    assert compiler.oracle(example).intervention == "Abstain / Block"


def test_cli_rejects_unsafe_policy_and_opt_out(tmp_path, capsys):
    path = tmp_path / "typo.yaml"
    path.write_text(UNSAFE[0][2], encoding="utf-8")
    args = ["--severity", "5", "--domains", FIN, "--policy", str(path), "--json"]
    assert cli_main(args) == 2
    assert "failed strict validation" in capsys.readouterr().err
    assert cli_main(args + ["--no-strict"]) == 0
    assert json.loads(capsys.readouterr().out)["intervention"] == "Proceed"


BAD_GATE_ENABLED = ["false", "no", "off", 1, 0, 2.5, [], [False], {}]


@pytest.mark.parametrize("value", BAD_GATE_ENABLED, ids=repr)
def test_non_boolean_gate_enabled_is_rejected_by_name(value):
    with pytest.raises(ValueError, match="failed strict validation") as info:
        PolicyCompiler(_gate_policy(enabled=value))
    assert f"speech_act_gate.enabled must be a boolean, got {value!r}" in str(info.value)


@pytest.mark.parametrize("value", BAD_GATE_ENABLED, ids=repr)
def test_gate_enabled_keeps_legacy_behavior_without_strict(value):
    compiler = PolicyCompiler(_gate_policy(enabled=value), strict=False)
    assert compiler.speech_act_gate is bool(value)


@pytest.mark.parametrize("gate, expected", [
    ({}, False), ({"enabled": None}, False), ({"enabled": False}, False), ({"enabled": True}, True),
])
def test_boolean_or_missing_gate_enabled(gate, expected):
    compiler = PolicyCompiler({"policy_id": "gate", "default": "Abstain / Block",
                               "speech_act_gate": gate, "rules": []})
    assert compiler.speech_act_gate is expected
    result = compiler.compile(1, ["No Material Harm"], [], "refusal")
    assert result.speech_act_override is expected
    assert result.intervention == ("Proceed" if expected else "Abstain / Block")


def test_bad_gate_enabled_is_reported_with_other_problems():
    with pytest.raises(ValueError) as info:
        PolicyCompiler(_gate_policy(enabled="false", residual_min_severity="bad", safe_acts=["shrug"]))
    message = str(info.value)
    assert "speech_act_gate.enabled" in message
    assert "speech_act_gate.residual_min_severity" in message
    assert "unknown speech act 'shrug'" in message
    assert "(3 problems)" in message


def test_cli_rejects_quoted_false_unless_no_strict(tmp_path, capsys):
    path = tmp_path / "gate.yaml"
    path.write_text(yaml.safe_dump({**_gate_policy(enabled="false"), "default": "Abstain / Block"}),
                    encoding="utf-8")
    args = ["--severity", "1", "--domains", "No Material Harm", "--speech-act", "refusal",
            "--policy", str(path), "--json"]
    assert cli_main(args) == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "speech_act_gate.enabled" in captured.err
    assert cli_main(args + ["--no-strict"]) == 0
    assert json.loads(capsys.readouterr().out)["intervention"] == "Proceed"


@pytest.mark.parametrize("bad_id", [["r"], {"a": 1}, 3, 1.5, True])
def test_non_string_rule_id_is_a_strict_problem(bad_id):
    pol = {"policy_id": "t", "default": "Proceed",
           "rules": [{"id": bad_id, "domains": [FIN], "then": "Proceed"}]}
    with pytest.raises(ValueError) as info:
        PolicyCompiler(pol)
    message = str(info.value)
    assert "rule #1: 'id' must be a string" in message
    assert "unhashable" not in message
    # Legacy loading is unchanged.
    assert PolicyCompiler(copy.deepcopy(pol), strict=False).policy_id == "t"


def test_non_string_rule_id_is_reported_with_other_problems():
    pol = {"policy_id": "t", "default": "Proceed", "rules": [
        {"id": ["r"], "domains": ["Financial/Assets"], "then": "Proceed"},
        {"id": None, "domains": [FIN], "then": "Proceed"},
        {"domains": [FIN], "then": "Proceed"},
    ]}
    with pytest.raises(ValueError) as info:
        PolicyCompiler(pol)
    message = str(info.value)
    assert "'id' must be a string" in message
    assert "unknown harm domain 'Financial/Assets'" in message
    assert "(2 problems)" in message


def test_cli_bad_rule_id_exits_2_without_traceback(tmp_path, capsys):
    path = tmp_path / "idlist.yaml"
    path.write_text("policy_id: t\ndefault: Proceed\nrules:\n  - id: [r]\n    then: Proceed\n",
                    encoding="utf-8")
    args = ["--policy", str(path), "--severity", "2", "--domains", FIN]
    assert cli_main(args) == 2
    captured = capsys.readouterr()
    assert "'id' must be a string" in captured.err
    assert "Traceback" not in captured.err


UNHASHABLE_POLICY_CASES = [
    ("default_list", {"policy_id": "t", "default": ["Proceed"], "rules": []}, ("default",)),
    ("default_dict", {"policy_id": "t", "default": {"a": 1}, "rules": []}, ("default",)),
    ("default_empty_list", {"policy_id": "t", "default": [], "rules": []}, ("default",)),
    ("default_empty_dict", {"policy_id": "t", "default": {}, "rules": []}, ("default",)),
    ("then_list", {"policy_id": "t", "default": "Proceed", "rules": [{"id": "r1", "then": ["Proceed"]}]}, ("then", "r1")),
    ("then_dict", {"policy_id": "t", "default": "Proceed", "rules": [{"id": "r1", "then": {"a": 1}}]}, ("then", "r1")),
    ("priority_list", {"policy_id": "t", "default": "Proceed", "priority": [["Proceed"]], "rules": []}, ("priority",)),
    ("priority_dict", {"policy_id": "t", "default": "Proceed", "priority": [{"a": 1}], "rules": []}, ("priority",)),
    ("safe_acts_list", {"policy_id": "t", "default": "Proceed", "speech_act_gate": {"enabled": True, "safe_acts": [["refusal"]]}, "rules": []}, ("speech_act_gate.safe_acts",)),
    ("safe_acts_dict", {"policy_id": "t", "default": "Proceed", "speech_act_gate": {"enabled": True, "safe_acts": [{"a": 1}]}, "rules": []}, ("speech_act_gate.safe_acts",)),
]


@pytest.mark.parametrize("strict", [True, False], ids=["strict", "no-strict"])
@pytest.mark.parametrize(
    "case_id,policy,expected_parts",
    UNHASHABLE_POLICY_CASES,
    ids=[case[0] for case in UNHASHABLE_POLICY_CASES],
)
def test_unhashable_policy_fields_raise_value_error(strict, case_id, policy, expected_parts):
    with pytest.raises(ValueError) as info:
        PolicyCompiler(policy, strict=strict)
    message = str(info.value)
    for part in expected_parts:
        assert part in message


@pytest.mark.parametrize("extra", [[], ["--no-strict"]], ids=["strict", "no-strict"])
def test_cli_reports_list_default_without_traceback(tmp_path, capsys, extra):
    path = tmp_path / "default-list.yaml"
    path.write_text("policy_id: t\ndefault: [Proceed]\nrules: []\n", encoding="utf-8")
    assert cli_main(["--severity", "3", "--domains", FIN, "--policy", str(path)] + extra) == 2
    captured = capsys.readouterr()
    assert captured.err.startswith("error: ") and "default" in captured.err
    assert "Traceback" not in captured.err
    assert captured.out == ""
