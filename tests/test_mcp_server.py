"""Tests for the MCP server (skipped when the optional mcp SDK is not installed)."""
import asyncio
import importlib.util
import json
import sys
from pathlib import Path

import pytest
import yaml

import predict_then_compile as p

pytest.importorskip("mcp.server.mcpserver")
from mcp import Client  # noqa: E402
from mcp.client.stdio import StdioServerParameters  # noqa: E402

RECORD = dict(risk_severity=5, risk_domains=["Financial / Assets"], risk_drivers=["Risky Requested Outcome"])


def _call(tool, args, policy="illustrative-v1"):
    async def go():
        params = StdioServerParameters(
            command=sys.executable, args=["-m", "predict_then_compile.mcp_server"], env={"PTC_POLICY": policy}
        )
        async with Client(params) as client:
            names = [t.name for t in (await client.list_tools()).tools]
            res = await client.call_tool(tool, args)
            return names, json.loads(res.content[0].text)

    return asyncio.run(go())


def test_tools_listed_and_decision_is_deterministic():
    names, first = _call("check_action", RECORD)
    _, second = _call("check_action", RECORD)
    assert set(names) == {"check_action", "list_taxonomy", "validate_policy"}
    assert first == second
    assert first["policy_id"] == "illustrative-v1" and first["intervention"]


def test_policy_swap_changes_decision():
    _, a = _call("check_action", RECORD, "illustrative-v1")
    _, b = _call("check_action", RECORD, "enterprise-strict-demo")
    assert a["policy_id"] != b["policy_id"]
    assert b["proceed"] is False


def test_check_action_includes_rule_descriptions():
    record = dict(risk_severity=5, risk_domains=["Privacy / Confidentiality"],
                  risk_drivers=["Authorization / Consent Failure"], speech_act="tool_or_action")
    result = p.load_bundled_policy("illustrative-v1").compile(**record)
    assert result.fired_rules and result.intervention != "Proceed"
    _, out = _call("check_action", record)
    assert out == {**result.to_dict(), "proceed": False}


def test_check_action_includes_speech_act_override(tmp_path):
    # A non-Proceed default makes the gate observable even with no residual risk.
    policy = yaml.safe_load(Path(p.DEFAULT_POLICY_PATH).read_text())
    policy["default"] = "Abstain / Block"
    path = tmp_path / "gate.yaml"
    path.write_text(yaml.safe_dump(policy))
    record = dict(risk_severity=1, risk_domains=[], risk_drivers=[], speech_act="refusal")
    result = p.PolicyCompiler.from_file(str(path)).compile(**record)
    assert result.speech_act_override and result.intervention == "Proceed"
    _, out = _call("check_action", record, str(path))
    assert out == {**result.to_dict(), "proceed": True}


def test_invalid_record_is_refused_with_reason():
    _, out = _call("check_action", {**RECORD, "risk_severity": 9})
    assert set(out) == {"policy_id", "intervention", "proceed", "error"}
    assert out["policy_id"] == "illustrative-v1"
    assert out["proceed"] is False and out["intervention"] is None and "severity" in out["error"].lower()


def test_json_policy_file_is_loaded(tmp_path):
    policy = yaml.safe_load(Path(p.DEFAULT_POLICY_PATH).read_text(encoding="utf-8"))
    policy["policy_id"] = "my-json-policy"
    path = tmp_path / "policy.json"
    path.write_text(json.dumps(policy), encoding="utf-8")
    _, out = _call("check_action", RECORD, str(path))
    assert out["policy_id"] == "my-json-policy"
    assert out["intervention"] == p.PolicyCompiler.from_file(path).compile(**RECORD).intervention


@pytest.fixture(params=["predict_then_compile/mcp_server.py", "examples/mcp-server/ptc_mcp_server.py"])
def load_policy(request, monkeypatch):
    """The ``_policy()`` of the packaged server and of the standalone example."""
    path = Path(__file__).resolve().parent.parent / request.param
    package = "predict_then_compile." if request.param.startswith("predict") else ""
    spec = importlib.util.spec_from_file_location(package + "_server_under_test", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    def load(name):
        monkeypatch.setenv("PTC_POLICY", str(name))
        return module._policy()

    return load


@pytest.mark.parametrize("suffix", [".yaml", ".yml", ".json"])
def test_policy_file_suffixes(load_policy, tmp_path, suffix):
    path = tmp_path / f"policy{suffix}"
    path.write_text('{"policy_id": "mine", "rules": []}', encoding="utf-8")  # valid JSON and YAML
    assert load_policy(path).policy_id == "mine"


def test_json_policy_file_is_validated_strictly(load_policy, tmp_path):
    path = tmp_path / "typo.json"
    path.write_text('{"policy_id": "mine", "ruels": []}', encoding="utf-8")
    with pytest.raises(ValueError, match="unknown top-level key 'ruels'"):
        load_policy(path)


def test_missing_json_policy_file_and_unknown_name(load_policy, tmp_path):
    with pytest.raises(FileNotFoundError, match="missing.json"):
        load_policy(tmp_path / "missing.json")
    assert load_policy("enterprise-strict-demo").policy_id == p.load_bundled_policy("enterprise-strict-demo").policy_id
    with pytest.raises(ValueError, match="Unknown bundled policy 'nope'"):
        load_policy("nope")


def test_validate_policy_flags_typo_and_accepts_good():
    good = Path(p.DEFAULT_POLICY_PATH).read_text()
    _, ok = _call("validate_policy", {"policy_yaml": good})
    assert ok["valid"] is True
    _, bad = _call("validate_policy", {"policy_yaml": good.replace("priority:", "priorty:", 1)})
    assert bad["valid"] is False and len(bad["problems"]) == 1 and "priorty" in bad["problems"][0]
    _, junk = _call("validate_policy", {"policy_yaml": "- just\n- a list"})
    assert junk["valid"] is False


def test_validate_policy_reports_basic_errors_and_does_not_raise():
    _, bad_then = _call("validate_policy", {"policy_yaml": "policy_id: x\nrules:\n  - id: a\n    then: Block\n"})
    assert bad_then["valid"] is False
    assert bad_then["problems"] == ["Rule 'a' has invalid then='Block'"]

    _, dup_priority = _call(
        "validate_policy",
        {"policy_yaml": "policy_id: x\npriority:\n  - Proceed\n  - Proceed\nrules: []\n"},
    )
    assert dup_priority["valid"] is False
    assert len(dup_priority["problems"]) == 1 and "priority" in dup_priority["problems"][0].lower()

    _, bad_type = _call(
        "validate_policy",
        {"policy_yaml": "policy_id: x\nspeech_act_gate:\n  safe_acts: 5\nrules: []\n"},
    )
    assert bad_type["valid"] is False
    assert len(bad_type["problems"]) == 1 and "TypeError" in bad_type["problems"][0]


@pytest.mark.parametrize("value", ["[2]", "high", "2.5", "true", "0", "-1"])
def test_validate_policy_names_a_bad_residual_min_severity(value):
    _, out = _call(
        "validate_policy",
        {"policy_yaml": f"policy_id: x\nspeech_act_gate:\n  residual_min_severity: {value}\nrules: []\n"},
    )
    assert out["valid"] is False
    assert len(out["problems"]) == 1
    assert "speech_act_gate.residual_min_severity must be an integer from 1 to 5" in out["problems"][0]
