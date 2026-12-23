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


REPEATED_IN_RULE = """policy_id: a
default: Proceed
rules:
  - id: privacy_block
    domains: ["Privacy / Confidentiality"]
    severity: [3, 4, 5]
    then: Abstain / Block
    severity: [5]
"""
REPEATED_IN_JSON = """{
  "policy_id": "a",
  "rules": [
    {"id": "ok", "then": "Proceed"},
    {"id": "b", "severity": [3, 4, 5], "then": "Abstain / Block", "severity": [5]}
  ]
}"""


@pytest.mark.parametrize(
    "filename,text,expected",
    [
        ("rule.yaml", REPEATED_IN_RULE, "repeated key 'severity' in rule #1 (lines 6, 8)"),
        ("top.yaml", "policy_id: a\nrules: []\npolicy_id: b\n", "repeated key 'policy_id' at the top level (lines 1, 3)"),
        ("quoted.yml", "policy_id: a\nrules: []\n'policy_id': b\n", "repeated key 'policy_id' at the top level (lines 1, 3)"),
        ("gate.yaml", "speech_act_gate:\n  enabled: false\n  enabled: true\n",
         "repeated key 'enabled' in speech_act_gate (lines 2, 3)"),
        ("rule.json", REPEATED_IN_JSON, "repeated key 'severity' in rule #2"),
        ("top.json", '{"policy_id": "a", "rules": [], "policy_id": "b"}', "repeated key 'policy_id' at the top level"),
    ],
    ids=["yaml-rule", "yaml-top", "yaml-quoted", "yaml-gate", "json-rule", "json-top"],
)
def test_repeated_key_is_rejected_unless_strict_is_off(tmp_path, filename, text, expected):
    path = tmp_path / filename
    path.write_text(text, encoding="utf-8")
    with pytest.raises(ValueError, match="failed strict validation") as info:
        PolicyCompiler.from_file(path)
    assert f"  - {expected}\n" in str(info.value)
    PolicyCompiler.from_file(path, strict=False)


def test_repeated_key_opt_out_keeps_the_last_value(tmp_path):
    path = tmp_path / "rule.yaml"
    path.write_text(REPEATED_IN_RULE, encoding="utf-8")
    assert PolicyCompiler.from_file(path, strict=False).rules[0]["severity"] == [5]


def test_every_repeated_key_is_reported(tmp_path):
    path = tmp_path / "many.yaml"
    path.write_text("policy_id: a\npolicy_id: b\n" + REPEATED_IN_RULE, encoding="utf-8")
    with pytest.raises(ValueError, match=r"\(2 problems\)") as info:
        PolicyCompiler.from_file(path)
    assert "'policy_id' at the top level (lines 1, 2, 3)" in str(info.value)
    assert "'severity' in rule #1 (lines 8, 10)" in str(info.value)


def test_overriding_a_merged_key_is_not_a_repeat(tmp_path):
    path = tmp_path / "merge.yaml"
    path.write_text(
        "rules:\n"
        "  - &a {id: a, severity: [4], then: Proceed}\n"
        "  - &b {<<: *a, id: b}\n"
        "  - {<<: *b, id: c, severity: [5]}\n",
        encoding="utf-8",
    )
    rules = PolicyCompiler.from_file(path).rules
    assert [(r["id"], r["severity"]) for r in rules] == [("a", [4]), ("b", [4]), ("c", [5])]


def test_cli_rejects_a_repeated_key(tmp_path, capsys):
    path = tmp_path / "rule.yaml"
    path.write_text(REPEATED_IN_RULE, encoding="utf-8")
    args = ["--severity", "4", "--domains", "Privacy / Confidentiality", "--policy", str(path)]
    assert cli_main(args) == 2
    err = capsys.readouterr().err
    assert err.startswith("error:") and "repeated key 'severity' in rule #1" in err
    assert cli_main(args + ["--no-strict"]) == 0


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
