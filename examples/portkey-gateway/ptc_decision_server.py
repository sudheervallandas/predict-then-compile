"""Local decision service for the Portkey AI Gateway guardrail plugin.

Portkey Gateway plugins run inside the gateway (Node.js or a Cloudflare
Worker), so they cannot start a Python process. This small HTTP service runs
next to the gateway instead. The plugin sends it the tool calls a model asked
for, and it answers with the Predict-then-Compile decision for each one.

    pip install "predict-then-compile==2.4.0"
    python3 ptc_decision_server.py --port 8788

POST /decide
    {"tool_calls": [{"name": "Bash", "arguments": {"command": "rm -rf build"}}]}

    200 {"allow": false, "policy_id": "coding-agent-starter", "decisions": [...]}

GET /healthz
    200 {"status": "ok", ...}

"allow" is true only when every tool call compiles to Proceed. Request Human
Approval and Seek Information are not allowed either, because a gateway has no
way to stop and ask a person. Anything the service cannot check (bad JSON, a
policy that does not load, a malformed tool call) gets a non-2xx answer, and
the plugin treats that as a deny.

The service listens on 127.0.0.1 by default and makes no outbound network calls.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

MAX_BODY_BYTES = 1_048_576
MAX_TOOL_CALLS = 64

try:
    import predict_then_compile
    from predict_then_compile import hooks as ptc_hooks
except Exception as exc:  # pragma: no cover - reported at startup
    predict_then_compile = None  # type: ignore[assignment]
    ptc_hooks = None  # type: ignore[assignment]
    _IMPORT_ERROR: Exception | None = exc
else:
    _IMPORT_ERROR = None


class CheckError(ValueError):
    """The request could not be checked. Callers must treat this as a deny."""


# --------------------------------------------------------------------------
# Tool call -> typed risk record
# --------------------------------------------------------------------------

# Tools that fetch a URL on the model's behalf. The hook only looks at curl and
# wget in shell commands, so these are added here as plain outbound calls.
WEB_TOOLS = {"web_fetch", "fetch", "http_request", "google_web_search", "web_search"}
OUTBOUND_RULE = (
    "", 3, ["Operational / Service"], ["Execution / Action Hazard"], "outbound network call",
)
MAX_DEPTH = 32
MAX_STRINGS = 10_000

# Same invisible characters the hook removes before matching.
_INVISIBLE = re.compile(
    r"[\x00-\x08\x0e-\x1b\x7f-\x84\x86-\x9f\u00ad\u061c\u180e\u200b-\u200f"
    r"\u202a-\u202e\u2060-\u2064\u2066-\u206f\ufe00-\ufe0f\ufeff]"
)


def _normalize(text: str) -> str:
    return unicodedata.normalize("NFKC", _INVISIBLE.sub("", text))


def _norm_name(name: str) -> str:
    return name.strip().lower().replace("-", "_")


def _is_mcp(name: str) -> bool:
    """MCP tools are named mcp__server__tool, or <server>-<tool> by gateways."""
    if name.startswith(("mcp__", "MCP:")) or "mcp" in name.lower():
        return True
    return bool(re.search(r"[^\W_]-\w|[^\W_]__[^\W_]", name))


def _walk_strings(value: Any) -> list[str]:
    """Every string inside the arguments, at any depth. The hook's own walk
    refuses input that is too deep or too large, except for apply_patch, which
    it reads differently, so the same limits are checked here too."""
    found: list[str] = []
    stack = [(value, 0)]
    while stack:
        v, depth = stack.pop()
        if depth > MAX_DEPTH:
            raise CheckError("tool arguments are nested too deeply to check")
        if isinstance(v, str):
            found.append(v)
            if len(found) > MAX_STRINGS:
                raise CheckError("tool arguments have too many values to check")
        elif isinstance(v, dict):
            stack.extend((x, depth + 1) for x in v.values())
        elif isinstance(v, list):
            stack.extend((x, depth + 1) for x in v)
    return found


def _path_variants(value: str) -> list[str]:
    """Spellings of one string as a path: with forward slashes, with and
    without a trailing slash (so ~/.ssh matches the ".ssh/" rule), and with
    glob characters removed (so "**/.env*" still reads as .env)."""
    path = _normalize(value).replace("\\", "/").strip()
    variants = {path, path.rstrip("/"), path.rstrip("/") + "/"}
    unglobbed = re.sub(r"[*?\[\]{}]", "", path)
    variants.update({unglobbed, unglobbed.rstrip("/"), unglobbed.rstrip("/") + "/"})
    return sorted(v for v in variants if v.strip("/"))


def _merge(record: dict[str, Any], labels: list[str], hits: list[Any]) -> tuple[dict[str, Any], list[str]]:
    """Add extra rule matches to the hook's record: highest severity, and the
    union of domains, drivers and labels."""
    hits = [h for i, h in enumerate(hits) if h[4] not in labels and h not in hits[:i]]
    if not hits:
        return record, labels
    sev = max([record["risk_severity"]] if labels else [1] + [h[1] for h in hits])
    doms = list(record["risk_domains"]) if labels else []
    drvs = list(record["risk_drivers"]) if labels else []
    for _, s, d, r, _label in hits:
        sev = max(sev, s)
        doms += [x for x in d if x not in doms]
        drvs += [x for x in r if x not in drvs]
    merged = {"risk_severity": sev, "risk_domains": doms, "risk_drivers": drvs}
    return merged, labels + [h[4] for h in hits]


def risk_record(name: str, arguments: dict[str, Any], mcp: bool) -> tuple[dict[str, Any], list[str]]:
    """Turn one tool call into the typed risk record the policy is written for.

    Starts from the same function the coding-agent hook uses
    (predict_then_compile.hooks.risk_record), so shell commands, secret paths,
    MCP tool names, invisible characters and nested arguments are read exactly
    as the hook reads them. Two gateway-specific checks are added on top:

    - every string in the arguments is also checked as a file path, so a secret
      path in a free-text argument or under an unusual argument name is seen;
    - MCP rules also run on plain tool names such as delete_file or send_email,
      because models call these as ordinary functions through a gateway.
    """
    h = ptc_hooks
    try:
        record, labels = h.risk_record(name, arguments, mcp=mcp)
    except h.UncheckableToolCall as exc:
        raise CheckError(str(exc)) from exc
    hits: list[Any] = []

    texts = sorted({v for s in _walk_strings(arguments) for v in _path_variants(s)})
    hits += [r for r in h.PATH_RULES if any(re.search(r[0], t, re.IGNORECASE) for t in texts)]

    plain_name = _normalize(name)
    if not (mcp or _is_mcp(plain_name)):
        hits += [r for r in h.MCP_RULES if re.search(r[0], plain_name, re.IGNORECASE)]

    if _norm_name(plain_name) in WEB_TOOLS:
        hits.append(OUTBOUND_RULE)

    return _merge(record, labels, hits)


# --------------------------------------------------------------------------
# Decisions
# --------------------------------------------------------------------------


class Decider:
    def __init__(self, policy: str):
        if ptc_hooks is None:
            raise RuntimeError(f"predict-then-compile is not installed: {_IMPORT_ERROR}")
        self.policy_name = policy
        self.compiler = ptc_hooks.load_hook_policy(policy)

    def decide_one(self, call: Any, mcp: bool) -> dict[str, Any]:
        if not isinstance(call, dict):
            raise CheckError("each tool call must be an object")
        name = call.get("name")
        if not isinstance(name, str) or not name.strip():
            raise CheckError("tool call has no name")
        arguments = call.get("arguments", {})
        if arguments is None:
            arguments = {}
        if isinstance(arguments, str):
            if arguments.strip() == "":
                arguments = {}
            else:
                try:
                    arguments = json.loads(arguments)
                except ValueError as exc:
                    raise CheckError(f"arguments of '{name}' are not valid JSON") from exc
        if not isinstance(arguments, dict):
            raise CheckError(f"arguments of '{name}' are not a JSON object")
        record, labels = risk_record(name, arguments, mcp)
        result = self.compiler.compile(
            record["risk_severity"],
            record["risk_domains"],
            record["risk_drivers"],
            speech_act="tool_or_action",
        )
        return {
            "name": name,
            "allow": result.intervention == "Proceed",
            "intervention": result.intervention,
            "fired_rules": [r.rule_id for r in result.fired_rules],
            "matched": labels,
            "risk_record": record,
        }

    def decide(self, payload: Any) -> dict[str, Any]:
        if not isinstance(payload, dict):
            raise CheckError("request body must be a JSON object")
        calls = payload.get("tool_calls")
        if not isinstance(calls, list):
            raise CheckError("'tool_calls' must be a list")
        if len(calls) > MAX_TOOL_CALLS:
            raise CheckError(f"more than {MAX_TOOL_CALLS} tool calls in one request")
        mcp = payload.get("mcp", False)
        if not isinstance(mcp, bool):
            raise CheckError("'mcp' must be true or false")
        decisions = [self.decide_one(c, mcp) for c in calls]
        return {
            "allow": all(d["allow"] for d in decisions),
            "policy_id": self.compiler.policy_id,
            "version": predict_then_compile.__version__,
            "decisions": decisions,
        }


def make_handler(decider: Decider) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        server_version = "ptc-decision/1.0"
        # Drop clients that open a connection and then stall.
        timeout = 10

        def _send(self, status: int, body: dict[str, Any]) -> None:
            data = json.dumps(body).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self) -> None:
            if self.path.split("?")[0] == "/healthz":
                self._send(200, {
                    "status": "ok",
                    "policy_id": decider.compiler.policy_id,
                    "version": predict_then_compile.__version__,
                })
            else:
                self._send(404, {"error": "not found"})

        def do_POST(self) -> None:
            if self.path.split("?")[0] != "/decide":
                self._send(404, {"allow": False, "error": "not found"})
                return
            try:
                length = int(self.headers.get("Content-Length") or "0")
            except ValueError:
                length = -1
            if length <= 0:
                self._send(400, {"allow": False, "error": "empty request body"})
                return
            if length > MAX_BODY_BYTES:
                self._send(413, {"allow": False, "error": "request body too large"})
                return
            raw = self.rfile.read(length)
            try:
                payload = json.loads(raw.decode("utf-8"))
                answer = decider.decide(payload)
            except CheckError as exc:
                self._send(400, {"allow": False, "error": str(exc)})
                return
            except (ValueError, UnicodeDecodeError) as exc:
                self._send(400, {"allow": False, "error": f"invalid request: {exc}"})
                return
            except Exception as exc:  # never answer "allow" after an error
                self._send(500, {"allow": False, "error": f"check failed: {type(exc).__name__}"})
                return
            self._send(200, answer)

        def log_message(self, fmt: str, *args: Any) -> None:
            sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))

    return Handler


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8788)
    parser.add_argument(
        "--policy",
        default="coding-agent-starter",
        help="Bundled policy name or path to a YAML/JSON policy (default: coding-agent-starter).",
    )
    args = parser.parse_args(argv)
    try:
        decider = Decider(args.policy)
    except Exception as exc:
        print(f"cannot start: {exc}", file=sys.stderr)
        return 2
    if args.host not in ("127.0.0.1", "::1", "localhost"):
        print(
            f"warning: listening on {args.host}. Anyone who can reach this port can ask for "
            "decisions; keep it on a private network.",
            file=sys.stderr,
        )
    server = ThreadingHTTPServer((args.host, args.port), make_handler(decider))
    print(
        f"predict-then-compile decision service on http://{args.host}:{args.port} "
        f"(policy {decider.compiler.policy_id}, predict-then-compile {predict_then_compile.__version__})",
        file=sys.stderr,
    )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
