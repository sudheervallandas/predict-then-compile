"""Tests for the MCP server (skipped when the optional mcp SDK is not installed)."""
import asyncio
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


def test_validate_policy_flags_typo_and_accepts_good():
    good = Path(p.DEFAULT_POLICY_PATH).read_text()
    _, ok = _call("validate_policy", {"policy_yaml": good})
    assert ok["valid"] is True
    _, bad = _call("validate_policy", {"policy_yaml": good.replace("priority:", "priorty:", 1)})
    assert bad["valid"] is False and len(bad["problems"]) == 1 and "priorty" in bad["problems"][0]
    _, junk = _call("validate_policy", {"policy_yaml": "- just\n- a list"})
    assert junk["valid"] is False
