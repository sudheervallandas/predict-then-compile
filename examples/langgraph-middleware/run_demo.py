"""Offline demo: a LangChain agent whose tool calls are gated by Predict-then-Compile.

    python run_demo.py                                  # illustrative-v1
    PTC_POLICY=enterprise-strict-demo python run_demo.py

A scripted fake chat model proposes tool calls, so no API key is needed.
"""
import logging
import os

from langchain.agents import create_agent
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage
from langchain_core.tools import tool

from ptc_middleware import make_guard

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


class ToolCallingFake(GenericFakeChatModel):
    def bind_tools(self, tools, **kwargs):
        return self


def main() -> None:
    logging.basicConfig(level=logging.WARNING, format="%(message)s")
    logging.getLogger("ptc_guard.audit").setLevel(logging.INFO)
    script = iter([
        AIMessage(content="", tool_calls=[{"name": "search_docs", "args": {"query": "refund policy"}, "id": "c1"}]),
        AIMessage(content="", tool_calls=[{"name": "send_payment", "args": {"amount": 500, "to": "acme"}, "id": "c2"}]),
        AIMessage(content="", tool_calls=[{"name": "export_customer_list", "args": {}, "id": "c3"}]),
        AIMessage(content="done"),
    ])
    agent = create_agent(
        ToolCallingFake(messages=script),
        tools=[search_docs, send_payment, export_customer_list],
        middleware=[make_guard(os.environ.get("PTC_POLICY", "illustrative-v1"))],
    )
    out = agent.invoke({"messages": [("user", "do the three things")]})
    for m in out["messages"]:
        if m.type == "tool":
            print(f"  tool={m.name:22s} status={m.status:8s} {m.content[:110]}")
    print("tools that actually executed:", EXECUTED)


main()
