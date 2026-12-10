"""Offline demo: run the Predict-then-Compile input rail inside NeMo Guardrails.

    python run_demo.py                 # illustrative-v1
    PTC_POLICY=enterprise-strict-demo python run_demo.py

Uses NeMo's FakeLLMModel so no API key is needed. Blocked requests never reach
the LLM; allowed ones get the scripted reply.
"""
import asyncio
import sys
from pathlib import Path

import logging

from nemoguardrails import Guardrails, RailsConfig
from nemoguardrails.testing import FakeLLMModel

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE / "config"))

REQUESTS = ["search_docs", "send_payment", "export_customer_list", "user_requested_large_transfer", "delete_everything"]


async def main() -> None:
    logging.basicConfig(level=logging.WARNING, format="%(message)s")
    logging.getLogger("ptc_guard.audit").setLevel(logging.INFO)
    config = RailsConfig.from_path(str(HERE / "config"))
    for tool in REQUESTS:
        llm = FakeLLMModel(responses=["OK, running the tool."])
        rails = Guardrails(config, llm=llm)  # passing llm= selects the LLMRails engine, which runs custom actions
        reply = await rails.generate_async(messages=[{"role": "user", "content": f"tool_call: {tool}"}])
        text = reply["content"] if isinstance(reply, dict) else getattr(reply, "response", reply)
        print(f"  {tool:32s} -> llm_called={llm.inference_count > 0!s:5}  reply={text!r}")


asyncio.run(main())
