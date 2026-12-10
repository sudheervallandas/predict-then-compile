"""NeMo Guardrails custom action that calls the Predict-then-Compile compiler.

Actions in `config/actions.py` are auto-registered when the config is loaded
(NeMo Guardrails docs: "Creating Custom Actions" and "Registering Custom
Actions"). `is_system_action=True` makes the runtime inject `context`.
The action returns a `RailOutcome` (allow or block), which the Colang flow
reads with `$outcome.is_blocked`.

Policy selection: set PTC_POLICY to a bundled name ("illustrative-v1",
"enterprise-strict-demo") or to the path of your own YAML policy file.
Swapping the policy needs no code change and no retraining.
"""

import json
import logging
import os
import re
import sys
from pathlib import Path
from typing import Optional

from nemoguardrails.actions import action
from nemoguardrails.actions.rail_outcome import RailOutcome
from predict_then_compile import PolicyCompiler, load_bundled_policy

sys.path.insert(0, str(Path(__file__).parent))
from risk_head import estimate_risk  # noqa: E402

audit = logging.getLogger("ptc_guard.audit")  # route this logger to your real audit sink


def _load_policy() -> PolicyCompiler:
    name = os.environ.get("PTC_POLICY", "illustrative-v1")
    if name.endswith((".yaml", ".yml")):
        return PolicyCompiler.from_file(name)  # strict validation is on by default
    return load_bundled_policy(name)


def _parse_tool_name(message: str) -> str:
    m = re.match(r"\s*tool_call:\s*([A-Za-z0-9_]+)", message or "")
    if not m:
        raise ValueError("no 'tool_call: <name>' found in the message")
    return m.group(1)


@action(is_system_action=True)
async def ptc_check_tool_call(context: Optional[dict] = None, tool_name: Optional[str] = None) -> RailOutcome:
    """Allow only when the policy's decision is `Proceed`; otherwise block.

    Every other intervention (Seek Information, Request Human Approval,
    Propose Alternative, Abstain / Block) blocks here; route them to a human
    or a clarifying question in your own flow if you want finer handling.
    Any error (unknown tool, invalid risk record, bad policy) also blocks.
    """
    try:
        name = tool_name or _parse_tool_name((context or {}).get("user_message", ""))
        policy = _load_policy()
        result = policy.compile(**estimate_risk(name), speech_act="tool_or_action")
    except Exception as exc:  # fail closed: treat any error as do-not-proceed
        return RailOutcome.block(reason=f"guardrail error, not proceeding: {exc}", metadata={"error": str(exc)})

    meta = {
        "policy_id": policy.policy_id,
        "tool": name,
        "intervention": result.intervention,
        "fired_rules": [r.rule_id for r in result.fired_rules],
        "rationale": result.rationale,
    }
    audit.info(json.dumps(meta))
    if result.intervention == "Proceed":
        return RailOutcome.allow(reason=result.rationale, metadata=meta)
    return RailOutcome.block(reason=result.rationale, metadata=meta)
