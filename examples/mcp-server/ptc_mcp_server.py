"""An MCP server that exposes Predict-then-Compile as a policy decision tool.

An agent host (or another MCP-aware component) sends a typed risk record for an
action it is about to take and gets back the intervention plus the rules that
fired. The server only decides; the host enforces.

    pip install "mcp>=2" predict-then-compile==2.2.0
    python ptc_mcp_server.py                      # stdio transport
    PTC_POLICY=enterprise-strict-demo python ptc_mcp_server.py
    PTC_POLICY=/path/to/my-policy.yaml python ptc_mcp_server.py

Written for the mcp 2.x Python SDK (`MCPServer`, formerly `FastMCP`). With
mcp 1.x use `from mcp.server.fastmcp import FastMCP` instead.
"""
import os
from typing import Optional

from mcp.server.mcpserver import MCPServer
from predict_then_compile import HARM_DOMAINS, INTERVENTIONS, RISK_DRIVERS, PolicyCompiler, load_bundled_policy

mcp = MCPServer(
    "predict-then-compile",
    instructions=(
        "Call check_action with a typed risk record before running a risky tool. "
        "Treat any decision other than Proceed, and any error, as do-not-proceed."
    ),
)


def _policy() -> PolicyCompiler:
    name = os.environ.get("PTC_POLICY", "illustrative-v1")
    if name.endswith((".yaml", ".yml")):
        return PolicyCompiler.from_file(name)  # strict validation on by default
    return load_bundled_policy(name)


@mcp.tool()
def check_action(
    risk_severity: int,
    risk_domains: list[str],
    risk_drivers: list[str],
    speech_act: Optional[str] = "tool_or_action",
) -> dict:
    """Decide what to do about a proposed agent action.

    risk_severity: integer 1 (minimal) to 5 (critical).
    risk_domains / risk_drivers: labels from the taxonomy (see list_taxonomy).
    Returns the intervention, the fired rule ids and a rationale.
    An invalid record returns proceed=false with an error message.
    """
    policy = _policy()
    try:
        result = policy.compile(risk_severity, risk_domains, risk_drivers, speech_act)
    except ValueError as exc:  # invalid record: fail closed, and say why
        return {"policy_id": policy.policy_id, "intervention": None, "proceed": False, "error": str(exc)}
    return {
        "policy_id": policy.policy_id,
        "intervention": result.intervention,
        "proceed": result.intervention == "Proceed",
        "fired_rules": [{"rule_id": r.rule_id, "intervention": r.intervention} for r in result.fired_rules],
        "rationale": result.rationale,
    }


@mcp.tool()
def list_taxonomy() -> dict:
    """List the valid harm domains, risk drivers and interventions."""
    return {
        "risk_domains": list(HARM_DOMAINS),
        "risk_drivers": list(RISK_DRIVERS),
        "interventions": list(INTERVENTIONS),
    }


if __name__ == "__main__":
    mcp.run()  # stdio
