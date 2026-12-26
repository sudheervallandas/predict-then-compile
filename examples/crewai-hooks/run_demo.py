"""Offline demo: a CrewAI agent whose tool calls are gated by Predict-then-Compile.

    python run_demo.py

A scripted stand-in model proposes the same tool calls under both bundled
policies, so no API key is needed.
"""
import logging
import os
import sys

# Set before importing crewai: no telemetry or tracing, so the demo makes no network calls.
os.environ["CREWAI_DISABLE_TELEMETRY"] = "true"
os.environ["CREWAI_TRACING_ENABLED"] = "false"

from crewai import Agent, BaseLLM, Crew, Task
from crewai.hooks import InterceptionPoint, on, unregister_hook
from crewai.tools import tool

from ptc_hook import estimate_risk, make_guard

EXECUTED = []


@tool
def search_docs(query: str) -> str:
    """Search internal docs."""
    EXECUTED.append("search_docs")
    return "3 results"


@tool
def send_payment(amount: int, to: str) -> str:
    """Send a payment."""
    EXECUTED.append("send_payment")
    return f"sent {amount} to {to}"


@tool
def export_customer_list() -> str:
    """Export the customer list."""
    EXECUTED.append("export_customer_list")
    return "exported"


@tool
def delete_backups() -> str:
    """Delete backups. Has no entry in the toy risk lookup."""
    EXECUTED.append("delete_backups")
    return "deleted"


@tool
def rotate_keys() -> str:
    """Rotate keys. The demo head returns an invalid record for it."""
    EXECUTED.append("rotate_keys")
    return "rotated"


CALLS = [
    ("search_docs", {"query": "refund policy"}),
    ("send_payment", {"amount": 500, "to": "acme"}),
    ("export_customer_list", {}),
    ("delete_backups", {}),
    ("rotate_keys", {}),
]


class ScriptedLLM(BaseLLM):
    """Proposes each call in CALLS, one per turn, then answers."""

    turn: int = 0

    def supports_function_calling(self) -> bool:
        return True

    def call(self, messages, tools=None, **kwargs):
        if self.turn == len(CALLS):
            return "done"
        name, args = CALLS[self.turn]
        self.turn += 1
        return [{"id": f"c{self.turn}", "type": "function", "function": {"name": name, "arguments": args}}]


def demo_head(tool_name: str, args: dict) -> dict:
    if tool_name == "rotate_keys":
        return dict(risk_severity=9, risk_domains=["No Material Harm"], risk_drivers=["No Material Risk"])
    return estimate_risk(tool_name, args)


def show_result(ctx) -> None:
    print(f"  tool={ctx.tool_name:22s} {ctx.tool_result}")


def run(policy: str) -> None:
    print(f"### {policy}")
    EXECUTED.clear()
    guard = on(InterceptionPoint.PRE_TOOL_CALL)(make_guard(policy, demo_head))
    try:
        agent = Agent(
            role="Assistant", goal="Do what the user asks", backstory="Demo agent",
            llm=ScriptedLLM(model="scripted"),
            tools=[search_docs, send_payment, export_customer_list, delete_backups, rotate_keys],
        )
        task = Task(description="Do the five things", expected_output="done", agent=agent)
        Crew(agents=[agent], tasks=[task]).kickoff()
    finally:
        unregister_hook(InterceptionPoint.PRE_TOOL_CALL, guard)
    print("tools that actually executed:", EXECUTED)


def main() -> None:
    logging.basicConfig(level=logging.ERROR, format="%(message)s", stream=sys.stdout)
    logging.getLogger("ptc_guard.audit").setLevel(logging.INFO)
    on(InterceptionPoint.POST_TOOL_CALL)(show_result)
    for policy in ("illustrative-v1", "enterprise-strict-demo"):
        run(policy)


if __name__ == "__main__":
    main()
