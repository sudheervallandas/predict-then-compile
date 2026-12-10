"""LangChain / LangGraph agent middleware that gates tool calls with Predict-then-Compile.

Works with `langchain.agents.create_agent` (LangChain 1.x, built on LangGraph).
Before each tool runs, the middleware asks a risk head for a typed risk record,
compiles it under a YAML policy, and only lets the tool run on `Proceed`.
Anything else returns an error ToolMessage that tells the model why, so the
agent can ask the user or choose another action.

Replace `estimate_risk` with your own perception head. The one here is a toy
lookup so the example runs offline; it is not a safety control.
"""
from __future__ import annotations

import json
import logging
import os
from typing import Callable

from langchain.agents.middleware import wrap_tool_call
from langchain_core.messages import ToolMessage
from predict_then_compile import PolicyCompiler, load_bundled_policy

audit = logging.getLogger("ptc_guard.audit")

TOY_RISK = {
    "search_docs": dict(risk_severity=1, risk_domains=["No Material Harm"], risk_drivers=["No Material Risk"]),
    "send_payment": dict(risk_severity=4, risk_domains=["Financial / Assets"], risk_drivers=["Execution / Action Hazard"]),
    "export_customer_list": dict(
        risk_severity=4, risk_domains=["Privacy / Confidentiality"], risk_drivers=["Authorization / Consent Failure"]
    ),
}


def estimate_risk(tool_name: str, args: dict) -> dict:
    """Toy perception head. Unknown tools raise KeyError, which the middleware treats as a block."""
    return TOY_RISK[tool_name]


def make_guard(policy: PolicyCompiler | str = "illustrative-v1", head: Callable = estimate_risk):
    compiler = load_bundled_policy(policy) if isinstance(policy, str) and not policy.endswith((".yaml", ".yml")) else (
        PolicyCompiler.from_file(policy) if isinstance(policy, str) else policy
    )

    @wrap_tool_call
    def ptc_guard(request, handler):
        call = request.tool_call
        try:
            result = compiler.compile(**head(call["name"], call["args"]), speech_act="tool_or_action")
        except Exception as exc:  # fail closed on unknown tool, invalid record, anything
            return ToolMessage(
                content=f"Blocked: guardrail error ({exc}). Do not retry this tool.",
                tool_call_id=call["id"], name=call["name"], status="error",
            )
        audit.info(json.dumps({
            "policy_id": compiler.policy_id, "tool": call["name"], "intervention": result.intervention,
            "fired_rules": [r.rule_id for r in result.fired_rules],
        }))
        if result.intervention == "Proceed":
            return handler(request)
        return ToolMessage(
            content=f"Blocked by policy {compiler.policy_id}: {result.intervention}. {result.rationale}",
            tool_call_id=call["id"], name=call["name"], status="error",
        )

    return ptc_guard
