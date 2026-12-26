# Portkey AI Gateway decision service

Portkey Gateway plugins run inside the gateway, in Node.js or a Cloudflare
Worker, so they can't start Python. This folder has the small HTTP service that
a Portkey guardrail plugin calls to check the tool calls a model asked for
against a Predict-then-Compile policy. The plugin itself is TypeScript and lives
in the gateway; this is the Python half.

```text
model response -> Portkey output guardrail -> POST /decide -> policy -> allow / deny
```

The service is one file and needs nothing beyond `predict-then-compile`. It
listens on 127.0.0.1 by default and makes no outbound network calls.

## Run it

```bash
pip install "predict-then-compile==2.4.0"
python3 ptc_decision_server.py --port 8788
python3 ptc_decision_server.py --port 8788 --policy ./sample-policy.yaml
```

The default policy is the bundled `coding-agent-starter`, the same one the
coding-agent hook uses. [`sample-policy.yaml`](sample-policy.yaml) is a copy of
it that you can edit and pass with `--policy`. The
[policy file reference](../../docs/POLICY_FORMAT.md) explains the rule syntax.
Port 8788 is the default because Portkey Gateway itself listens on 8787.

## Request and response

```bash
curl -s http://127.0.0.1:8788/decide \
  -H 'content-type: application/json' \
  -d '{"tool_calls": [{"name": "Bash", "arguments": {"command": "rm -rf build"}}]}'
```

```json
{"allow": false, "policy_id": "coding-agent-starter", "version": "2.4.0", "decisions": [{"name": "Bash", "allow": false, "intervention": "Abstain / Block", "fired_rules": ["destructive_severity_5"], "matched": ["destructive delete or disk write"], "risk_record": {"risk_severity": 5, "risk_domains": ["Security / System Integrity"], "risk_drivers": ["Execution / Action Hazard"]}}]}
```

`arguments` can be an object or the JSON string that chat completions return.
`allow` is true only when every tool call compiles to `Proceed`. `Request Human
Approval` and `Seek Information` count as not allowed, because a gateway has no
way to stop and ask a person. Add `"mcp": true` to the request if the tools are
MCP tools, so their argument values are checked against the MCP rules too.

`GET /healthz` returns `{"status": "ok", ...}` with the policy id and version.

## Failing closed

The plugin treats any answer that isn't a clean 200 as a deny, so the service
answers with an error instead of guessing when:

- the body isn't JSON, isn't an object, or has no `tool_calls` list (400);
- a tool call has no name, or its arguments aren't a JSON object (400);
- arguments are nested more than 32 levels deep, hold more than 10,000 strings,
  or give a shell tool a command that isn't text, such as `null` (400);
- the body is empty or sent without a length, as with chunked uploads (400);
- the body is over 1 MiB (413), or there are more than 64 tool calls (400).

Clients that open a connection and then stall are dropped after 10 seconds.

## How a tool call becomes a risk record

Each call goes through the same function the `predict-then-compile hook`
command uses for Claude Code, Cursor and Codex, so shell commands, secret file
paths, MCP tool names, invisible characters and nested arguments are read the
same way. On top of that, the service checks every string in the arguments as a
file path, and applies the MCP rules to plain tool names such as `delete_file`
or `send_email`, since models call those as ordinary functions through a
gateway. Tools that fetch URLs, like `web_fetch`, count as outbound network
calls.

## Limits

- The rule tables are small and pattern based. They catch common risky
  commands, secret files and MCP tool names, but they don't understand intent,
  and a command written in an unusual way can slip past.
- Checking every string as a path can flag a harmless call that happens to
  mention a secret file name, for example a note that says `id_rsa`, or a
  value that ends in `.env`.
- Keep the service on a private network. It has no authentication, so anyone
  who can reach the port can ask for decisions. It prints a warning if you bind
  it to a non-loopback address.
- Use the guardrail on non-streaming requests. Portkey can't hold back a stream
  that is already flowing.

## Tests

```bash
python -m pytest -q tests/test_portkey_gateway_example.py   # from the repo root
```
