"""Repeated policy keys cannot silently replace a stricter value."""

import json

import pytest
import yaml

from predict_then_compile.cli import main as cli_main
from predict_then_compile.policy_compiler import PolicyCompiler

DUPLICATES = [
    (".yaml", "policy_id: first\npolicy_id: last\nrules: []\n", "policy_id", "line 2"),
    (".yaml", "policy_id: t\nspeech_act_gate:\n  enabled: true\n  enabled: false\nrules: []\n",
     "enabled", "line 4"),
    (".yaml", 'policy_id: t\nrules:\n  - id: block\n    domains: ["Privacy / Confidentiality"]\n'
     '    severity: [3, 4, 5]\n    then: Abstain / Block\n    severity: [5]\n',
     "severity", "line 7"),
    (".json", '{"policy_id": "first", "policy_id": "last", "rules": []}', "policy_id", "$['policy_id']"),
    (".json", '{"policy_id": "t", "speech_act_gate": {"enabled": true, "enabled": false}, "rules": []}',
     "enabled", "$['speech_act_gate']['enabled']"),
    (".json", '{"policy_id": "t", "rules": [{"id": "block", "domains": ["Privacy / Confidentiality"], '
     '"severity": [3, 4, 5], "then": "Abstain / Block", "severity": [5]}]}',
     "severity", "$['rules'][0]['severity']"),
]


@pytest.mark.parametrize("suffix, text, key, location", DUPLICATES)
def test_duplicate_policy_key_is_rejected_with_location(tmp_path, suffix, text, key, location):
    path = tmp_path / ("policy" + suffix)
    path.write_text(text, encoding="utf-8")
    with pytest.raises(ValueError) as exc:
        PolicyCompiler.from_file(path)
    message = str(exc.value)
    assert "duplicate key" in message
    assert key in message
    assert location in message
    assert str(path) in message


@pytest.mark.parametrize("suffix, text, key, location", DUPLICATES)
def test_duplicate_policy_keeps_last_value_without_strict(tmp_path, suffix, text, key, location):
    path = tmp_path / ("policy" + suffix)
    path.write_text(text, encoding="utf-8")
    compiler = PolicyCompiler.from_file(path, strict=False)
    if key == "policy_id":
        assert compiler.policy_id == "last"
    elif key == "enabled":
        assert compiler.speech_act_gate is False
    else:
        assert compiler.compile(4, ["Privacy / Confidentiality"], []).intervention == "Proceed"


def test_yaml_merges_allow_explicit_overrides(tmp_path):
    path = tmp_path / "merged.yaml"
    path.write_text(
        "provenance: &base\n  default: Proceed\n<<: *base\npolicy_id: merged\n"
        "default: Abstain / Block\nrules: []\n", encoding="utf-8",
    )
    assert PolicyCompiler.from_file(path).default == "Abstain / Block"


def test_strict_loading_does_not_change_global_yaml_loader(tmp_path):
    path = tmp_path / "valid.yaml"
    path.write_text("policy_id: valid\nrules: []\n", encoding="utf-8")
    PolicyCompiler.from_file(path)
    assert yaml.safe_load("value: first\nvalue: last\n") == {"value": "last"}


def test_json_file_still_requires_json_syntax(tmp_path):
    path = tmp_path / "invalid.json"
    path.write_text('{"policy_id": "invalid",}', encoding="utf-8")
    with pytest.raises(ValueError, match="not valid YAML/JSON"):
        PolicyCompiler.from_file(path)


def test_cli_reports_duplicate_key_without_a_traceback(tmp_path, capsys):
    path = tmp_path / "policy.yaml"
    path.write_text(DUPLICATES[2][1], encoding="utf-8")
    args = ["--policy", str(path), "--severity", "4", "--domains", "Privacy / Confidentiality", "--json"]
    assert cli_main(args) == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "duplicate key" in captured.err and "severity" in captured.err
    assert "Traceback" not in captured.err
    assert cli_main(args + ["--no-strict"]) == 0
    assert json.loads(capsys.readouterr().out)["intervention"] == "Proceed"


@pytest.mark.parametrize("suffix, text, key, location", DUPLICATES)
def test_mcp_validate_policy_rejects_duplicate_keys(suffix, text, key, location):
    pytest.importorskip("mcp.server.mcpserver")
    from predict_then_compile.mcp_server import validate_policy
    result = validate_policy(text)
    assert result["valid"] is False
    assert any("duplicate key" in problem and key in problem for problem in result["problems"])


def test_valid_json_preserves_empty_objects_and_arrays(tmp_path):
    path = tmp_path / "valid.json"
    policy = {"policy_id": "valid", "rules": [], "provenance": {"nested": [{}, []]}}
    path.write_text(json.dumps(policy), encoding="utf-8")
    assert PolicyCompiler.from_file(path).policy == policy
