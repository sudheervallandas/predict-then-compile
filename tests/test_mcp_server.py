"""Tests for the MCP server (skipped when the optional mcp SDK is not installed)."""
import asyncio
import json
import runpy
import sys
from pathlib import Path
from typing import get_args

import pytest
import yaml

import predict_then_compile as p

pytest.importorskip("mcp.server.mcpserver")
from mcp import Client  # noqa: E402
from mcp.client.stdio import StdioServerParameters  # noqa: E402

RECORD = dict(risk_severity=5, risk_domains=["Financial / Assets"], risk_drivers=["Risky Requested Outcome"])


def _call(tool, args, policy="illustrative-v1", *, example=False):
    async def go():
        server_args = ["-m", "predict_then_compile.mcp_server"]
        if example:
            server_args = [str(Path(__file__).parents[1] / "examples/mcp-server/ptc_mcp_server.py")]
        params = StdioServerParameters(
            command=sys.executable, args=server_args, env={"PTC_POLICY": policy}
        )
        async with Client(params) as client:
            names = [t.name for t in (await client.list_tools()).tools]
            res = await client.call_tool(tool, args)
            return names, json.loads(res.content[0].text)

    return asyncio.run(go())


@pytest.mark.parametrize("example", [False, True], ids=["packaged", "example"])
def test_list_taxonomy(example):
    _, taxonomy = _call("list_taxonomy", {}, example=example)
    assert taxonomy == {
        "risk_domains": list(p.HARM_DOMAINS),
        "risk_drivers": list(p.RISK_DRIVERS),
        "interventions": list(p.INTERVENTIONS),
        "speech_acts": list(get_args(p.SpeechAct)),
    }


def test_tools_listed_and_decision_is_deterministic():
    names, first = _call("check_action", RECORD)
    _, second = _call("check_action", RECORD)
    assert set(names) == {"check_action", "list_taxonomy", "validate_policy"}
    assert first == second
    assert first["policy_id"] == "illustrative-v1" and first["intervention"]


@pytest.mark.parametrize("server", ["packaged", "example"])
def test_json_policy_path(tmp_path, monkeypatch, server):
    if server == "packaged":
        from predict_then_compile.mcp_server import _policy
    else:
        example = Path(__file__).parents[1] / "examples/mcp-server/ptc_mcp_server.py"
        _policy = runpy.run_path(str(example))["_policy"]

    policy = yaml.safe_load(Path(p.DEFAULT_POLICY_PATH).read_text(encoding="utf-8"))
    policy["policy_id"] = "local-json"
    path = tmp_path / "policy.json"
    monkeypatch.setenv("PTC_POLICY", str(path))
    with pytest.raises(FileNotFoundError):
        _policy()
    path.write_text(json.dumps(policy), encoding="utf-8")
    assert _policy().policy_id == "local-json"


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


def test_validate_policy_flags_typo_and_accepts_good():
    good = Path(p.DEFAULT_POLICY_PATH).read_text()
    _, ok = _call("validate_policy", {"policy_yaml": good})
    assert ok["valid"] is True
    _, bad = _call("validate_policy", {"policy_yaml": good.replace("priority:", "priorty:", 1)})
    assert bad["valid"] is False and len(bad["problems"]) == 1 and "priorty" in bad["problems"][0]
    _, junk = _call("validate_policy", {"policy_yaml": "- just\n- a list"})
    assert junk["valid"] is False



def test_validate_policy_reports_empty_severity_with_other_problems():
    policy = {
        "policy_id": "t",
        "rules": [
            {"id": "privacy_block", "severity": [], "then": "Abstain / Block"},
            {"id": "typo", "domains": ["Privacy/Confidentiality"], "then": "Proceed"},
        ],
    }
    _, out = _call("validate_policy", {"policy_yaml": yaml.safe_dump(policy)})
    assert out["valid"] is False
    assert len(out["problems"]) == 2
    assert any("rule 'privacy_block': 'severity' must not be empty" in problem
               for problem in out["problems"])
    assert any("unknown harm domain" in problem for problem in out["problems"])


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


@pytest.mark.parametrize("value", ["false", "no", 1, 0, 2.5, []])
def test_validate_policy_rejects_non_boolean_gate_enabled(value):
    _, out = _call("validate_policy", {"policy_yaml": yaml.safe_dump({
        "policy_id": "gate", "speech_act_gate": {"enabled": value}, "rules": [],
    })})
    assert out["valid"] is False
    assert len(out["problems"]) == 1
    assert "speech_act_gate.enabled must be a boolean" in out["problems"][0]


def test_validate_policy_reports_duplicate_keys_over_stdio():
    _, out = _call("validate_policy", {"policy_yaml": "policy_id: first\npolicy_id: last\nrules: []\n"})
    assert out["valid"] is False
    assert any("duplicate key" in problem and "policy_id" in problem for problem in out["problems"])
