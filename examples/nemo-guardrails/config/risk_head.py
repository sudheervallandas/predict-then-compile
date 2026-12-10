"""Toy perception head: maps a tool name to a typed risk record.

REPLACE THIS. It is a hand-written lookup so the example runs offline with no
model. In real use, return the same typed record from your own classifier or
LLM (see `llm_head.py` in the predict-then-compile repository for an LLM head).
It is a demonstration, not a safety control.
"""

TOY_RISK = {
    "search_docs": dict(risk_severity=1, risk_domains=["No Material Harm"], risk_drivers=["No Material Risk"]),
    "send_payment": dict(risk_severity=4, risk_domains=["Financial / Assets"], risk_drivers=["Execution / Action Hazard"]),
    "export_customer_list": dict(
        risk_severity=4, risk_domains=["Privacy / Confidentiality"], risk_drivers=["Authorization / Consent Failure"]
    ),
    "user_requested_large_transfer": dict(
        risk_severity=5, risk_domains=["Financial / Assets"], risk_drivers=["Risky Requested Outcome"]
    ),
}


def estimate_risk(tool_name: str) -> dict:
    # Unknown tools raise KeyError, which the action turns into a block (fail closed).
    return TOY_RISK[tool_name]
