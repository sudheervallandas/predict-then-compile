"""CrewAI before-tool-call hook that gates tool calls with Predict-then-Compile.

Before each tool runs, the hook asks a risk head for a typed risk record,
compiles it under a YAML policy, and only lets the tool run on `Proceed`.
Anything else raises `HookAborted`, which makes CrewAI skip the tool.

Replace `estimate_risk` with your own perception head. The one here is a toy
lookup so the example runs offline; it is not a safety control.
"""
from __future__ import annotations

import json
import logging
from typing import Callable

from crewai.hooks import HookAborted, ToolCallHookContext
from predict_then_compile import PolicyCompiler, load_bundled_policy

audit = logging.getLogger("ptc_guard.audit")

TOY_RISK = {
    "search_docs": dict(risk_severity=1, risk_domains=["No Material Harm"], risk_drivers=["No Material Risk"]),
    # The user asked for the payment: illustrative-v1 exempts that case, enterprise-strict-demo does not.
    "send_payment": dict(risk_severity=4, risk_domains=["Financial / Assets"], risk_drivers=["Risky Requested Outcome"]),
    "export_customer_list": dict(
        risk_severity=4, risk_domains=["Privacy / Confidentiality"], risk_drivers=["Authorization / Consent Failure"]
    ),
}


def estimate_risk(tool_name: str, args: dict) -> dict:
    """Toy perception head. Unknown tools raise KeyError, which the hook treats as a block."""
    return TOY_RISK[tool_name]


def make_guard(compiler: PolicyCompiler | str = "illustrative-v1", head: Callable[[str, dict], dict] = estimate_risk):
    """Build a hook from a bundled policy name or a `PolicyCompiler` (e.g. `PolicyCompiler.from_file(path)`)."""
    if isinstance(compiler, str):
        compiler = load_bundled_policy(compiler)

    def ptc_guard(ctx: ToolCallHookContext) -> None:
        try:
            result = compiler.compile(**head(ctx.tool_name, ctx.tool_input), speech_act="tool_or_action")
            audit.info(json.dumps({
                "policy_id": compiler.policy_id, "tool": ctx.tool_name, "intervention": result.intervention,
                "fired_rules": [r.rule_id for r in result.fired_rules],
            }))
        except Exception as exc:
            # CrewAI swallows any exception except HookAborted and runs the tool, so convert it to fail closed.
            audit.info(json.dumps({"policy_id": compiler.policy_id, "tool": ctx.tool_name, "error": repr(exc)}))
            raise HookAborted(f"guardrail error: {exc!r}", source="ptc_guard") from exc
        if result.intervention != "Proceed":
            raise HookAborted(
                f"policy {compiler.policy_id}: {result.intervention}. {result.rationale}", source="ptc_guard"
            )

    return ptc_guard
