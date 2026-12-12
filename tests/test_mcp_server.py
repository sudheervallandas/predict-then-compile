"""Tests for the MCP server (skipped when the optional mcp SDK is not installed)."""
import asyncio
import json
import sys

import pytest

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


def test_invalid_record_is_refused_with_reason():
    _, out = _call("check_action", {**RECORD, "risk_severity": 9})
    assert out["proceed"] is False and out["intervention"] is None and "severity" in out["error"].lower()


def test_validate_policy_flags_typo_and_accepts_good():
    from pathlib import Path

    import predict_then_compile as p

    good = Path(p.DEFAULT_POLICY_PATH).read_text()
    _, ok = _call("validate_policy", {"policy_yaml": good})
    assert ok["valid"] is True
    _, bad = _call("validate_policy", {"policy_yaml": good.replace("priority:", "priorty:", 1)})
    assert bad["valid"] is False and len(bad["problems"]) == 1 and "priorty" in bad["problems"][0]
    _, junk = _call("validate_policy", {"policy_yaml": "- just\n- a list"})
    assert junk["valid"] is False
