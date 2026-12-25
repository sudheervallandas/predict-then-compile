# CrewAI tool-call hook for Predict-then-Compile

`ptc_hook.py` provides `make_guard(policy)`, a before-tool-call hook for CrewAI. Before each tool executes it computes a typed risk record, compiles it under the YAML policy, and lets the tool run only on `Proceed`. Otherwise it raises `HookAborted` and CrewAI skips the tool. Errors (unknown tool, invalid record) block.

```bash
pip install crewai==1.15.54 predict-then-compile==2.4.0
python run_demo.py
```

To use it in your own crew, register it once before `kickoff()`:

```python
from crewai.hooks import InterceptionPoint, on
from ptc_hook import make_guard

on(InterceptionPoint.PRE_TOOL_CALL)(make_guard("enterprise-strict-demo"))
```

This is CrewAI's `@on(InterceptionPoint.PRE_TOOL_CALL)` [tool hook API](https://docs.crewai.com/en/learn/tool-hooks), not the older `@before_tool_call` decorator. The hook is global: it applies to every crew in the process.

**Why the hook catches every exception:** CrewAI ignores any exception other than `HookAborted` raised in a hook, and then runs the tool. A guard that crashed would let the call through, so `ptc_hook.py` turns every error into `HookAborted`.

A run (`crewai 1.15.54`, `predict-then-compile 2.4.0`, Python 3.13, scripted stand-in model, no API key) proposes the same five tool calls under both bundled policies. Log: `../run-logs/crewai-run.txt`.

| Tool call | `illustrative-v1` | `enterprise-strict-demo` |
|---|---|---|
| `search_docs` | runs | runs |
| `send_payment`, requested by the user | runs | blocked (Request Human Approval) |
| `export_customer_list` | blocked (Abstain / Block) | blocked (Abstain / Block) |
| `delete_backups`, not in the risk lookup | blocked (error) | blocked (error) |
| `rotate_keys`, invalid risk record | blocked (error) | blocked (error) |

Limits: the scripted model and the toy risk lookup stand in for a real model and a real perception head. Besides the demo, `akickoff()` and text-based (ReAct) tool calls were checked by hand with the scripted model. Not tested with a real LLM, multi-agent crews, or Flows. When a call is blocked, CrewAI tells the model only `Tool execution blocked by hook`; the policy, intervention and fired rules go to the `ptc_guard.audit` log. `Request Human Approval` blocks the call and doesn't ask anyone.
