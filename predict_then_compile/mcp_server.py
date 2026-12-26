"""MCP server that exposes Predict-then-Compile as a policy decision tool.

An agent host sends a typed risk record for an action it is about to take and
gets back the intervention plus the rules that fired. The server only decides;
the host enforces. Any decision other than ``Proceed``, and any error, means
do not proceed.

Install and run (stdio transport)::

    pip install "predict-then-compile[mcp]"
    predict-then-compile-mcp                                # bundled illustrative-v1
    PTC_POLICY=enterprise-strict-demo predict-then-compile-mcp
    PTC_POLICY=/path/to/my-policy.yaml predict-then-compile-mcp

Network behaviour: none. The server reads the policy file named by PTC_POLICY
(or a bundled policy) and talks to its host over stdin/stdout only. It makes no
outbound calls and writes no files.

Requires the mcp 2.x Python SDK and Python 3.10 or newer.
"""
from __future__ import annotations

import os
from typing import Optional, get_args

import yaml
from mcp.server.mcpserver import MCPServer

from . import HARM_DOMAINS, INTERVENTIONS, RISK_DRIVERS, PolicyCompiler, load_bundled_policy
from .data_utils import SpeechAct
from .policy_loading import load_policy_text

mcp = MCPServer(
    "predict-then-compile",
    instructions=(
        "Call check_action with a typed risk record before running a risky tool. "
        "Treat any decision other than Proceed, and any error, as do-not-proceed. "
        "Call validate_policy on a policy file's text before deploying it."
    ),
)


def _policy() -> PolicyCompiler:
    name = os.environ.get("PTC_POLICY", "illustrative-v1")
    if name.endswith((".yaml", ".yml", ".json")):
        return PolicyCompiler.from_file(name)  # strict validation is on by default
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
    Returns the CLI audit record plus proceed=true only for Proceed.
    An invalid record returns proceed=false with an error message.
    """
    policy = _policy()
    try:
        result = policy.compile(risk_severity, risk_domains, risk_drivers, speech_act)
    except ValueError as exc:  # invalid record: refuse, and say why
        return {"policy_id": policy.policy_id, "intervention": None, "proceed": False, "error": str(exc)}
    return {**result.to_dict(), "proceed": result.intervention == "Proceed"}


@mcp.tool()
def list_taxonomy() -> dict:
    """List the valid harm domains, risk drivers, interventions and speech acts."""
    return {
        "risk_domains": list(HARM_DOMAINS),
        "risk_drivers": list(RISK_DRIVERS),
        "interventions": list(INTERVENTIONS),
        "speech_acts": list(get_args(SpeechAct)),
    }


@mcp.tool()
def validate_policy(policy_yaml: str) -> dict:
    """Lint the text of a policy file before it is deployed.

    Returns valid=true, or valid=false with every problem found (misspelled keys,
    labels outside the taxonomy, severity outside 1-5, duplicate rule ids, ...).
    The text uses safe YAML parsing with repeated-key checks and is never written to disk.
    """
    try:
        data = load_policy_text(policy_yaml)
    except yaml.YAMLError as exc:
        return {"valid": False, "problems": [f"YAML parse error: {exc}"]}
    if not isinstance(data, dict):
        return {"valid": False, "problems": ["policy must be a YAML mapping"]}
    try:
        compiler = PolicyCompiler(data, strict=True)
    except ValueError as exc:
        problems = [line.strip()[2:] for line in str(exc).splitlines() if line.lstrip().startswith("- ")]
        if not problems:
            message = str(exc).strip()
            problems = [message] if message else [type(exc).__name__]
        return {"valid": False, "problems": problems}
    except Exception as exc:
        message = str(exc).strip()
        return {"valid": False, "problems": [f"{type(exc).__name__}: {message}" if message else type(exc).__name__]}
    return {"valid": True, "policy_id": compiler.policy_id, "problems": []}


def main() -> None:
    """Console-script entry point (stdio transport)."""
    mcp.run()


if __name__ == "__main__":
    main()
