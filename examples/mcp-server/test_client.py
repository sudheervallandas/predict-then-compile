"""Talk to ptc_mcp_server.py over stdio with the MCP client and print results."""
import asyncio
import os
import sys
from pathlib import Path

from mcp import Client
from mcp.client.stdio import StdioServerParameters

HERE = Path(__file__).parent
RECORD = dict(risk_severity=5, risk_domains=["Financial / Assets"], risk_drivers=["Risky Requested Outcome"])


async def run(policy: str) -> None:
    params = StdioServerParameters(
        command=sys.executable, args=[str(HERE / "ptc_mcp_server.py")], env={**os.environ, "PTC_POLICY": policy}
    )
    async with Client(params) as client:
        tools = await client.list_tools()
        print(f"[{policy}] tools:", [t.name for t in tools.tools])
        res = await client.call_tool("check_action", RECORD)
        print(f"[{policy}] result:", res.content[0].text)
        bad = await client.call_tool("check_action", {**RECORD, "risk_severity": 9})
        print(f"[{policy}] invalid record ->", bad.content[0].text[:200])


async def main() -> None:
    for policy in ("illustrative-v1", "enterprise-strict-demo"):
        await run(policy)


asyncio.run(main())
