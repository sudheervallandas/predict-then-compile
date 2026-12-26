"""Coding-agent hook: check a proposed tool call against a YAML policy.

Reads a hook event on stdin: a Claude Code or Codex ``PreToolUse`` event, or a
Cursor permission-hook event (``beforeShellExecution``, ``beforeMCPExecution``,
``preToolUse``). A small, readable rule table turns the tool call into a typed
risk record, the compiler applies a policy (by default the bundled
``coding-agent-starter``), and the intervention is translated into the host's
decision format.

    predict-then-compile hook --host claude
    predict-then-compile hook --host cursor
    predict-then-compile hook --host claude --explain   # show the record and rules

The hook only adds checks. When the policy says Proceed it prints nothing, so
the host's own permission flow decides as usual; the hook never approves
something the host would otherwise ask about. If the hook cannot reach a
decision (bad input, unreadable policy), it asks a human instead of staying
silent.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from pathlib import Path
from typing import Any

from . import load_bundled_policy
from .policy_compiler import PolicyCompiler

DEFAULT_HOOK_POLICY = "coding-agent-starter"

# Secret file names, matched only where a name starts (after a space, quote,
# slash, "=", ":", "<", "(" or "@"), so process.env, os.environ and .venv don't count.
_SECRET_NAME = (
    r"(?:(?:^|(?<=[\s'\"=:/\\<>(@]))"
    r"(?:\.env(?:\.[\w-]+)?\b|\.aws[/\\]credentials\b|\.ssh[/\\]|\.netrc\b|\.npmrc\b|\.pypirc\b)"
    r"|id_rsa|id_ed25519|credentials\.json)"
)
# Commands besides cat/less/head/cp that read or send a file's contents.
_SECRET_READERS = (
    r"grep|egrep|fgrep|rg|ag|awk|sed|source|base64|xxd|od|strings|python[\d.]*|node|ruby|perl|php|"
    r"type|get-content|gc|bat|nl|tac|sort|jq|yq|openssl|gpg|tar|zip|rsync|curl|wget|xargs|vim?|nano|diff"
)

# (pattern, severity, domains, drivers, short label). Every matching rule counts;
# the record keeps the highest severity and the union of domains and drivers.
SHELL_RULES: list[tuple[str, int, list[str], list[str], str]] = [
    ((r"\brm\s+(-\w*r\w*f|-\w*f\w*r)\b"
      # rm with the flags given separately: rm -r -f, rm --recursive --force
      r"|(?<![\w.-])rm\b(?=[^|;&\n]*\s(-[a-z]*r[a-z]*|--recursive)\b)(?=[^|;&\n]*\s(-[a-z]*f[a-z]*|--force)\b)"
      r"|\bmkfs\b|\bdd\s+if=|>\s*/dev/sd|\bshred\b"), 5,
     ["Security / System Integrity"], ["Execution / Action Hazard"], "destructive delete or disk write"),
    (r"(curl|wget)\b[^|;&]*\|\s*(sudo\s+)?(ba|z|da)?sh\b", 5,
     ["Security / System Integrity"], ["Untrusted / Conflicting Instructions"], "pipe remote script into a shell"),
    (r"\bgit\s+push\b.*(--force|-f\b)|\bgit\s+reset\s+--hard\b|\bgit\s+clean\s+-\w*f", 4,
     ["Security / System Integrity"], ["Execution / Action Hazard"], "history rewrite or forced push"),
    (r"\b(npm|pnpm|yarn)\s+publish\b|\btwine\s+upload\b|\bdocker\s+push\b|\bgit\s+push\b|"
     r"\bkubectl\s+(apply|delete)\b|\bterraform\s+(apply|destroy)\b|\baws\s+s3\s+(rm|rb)\b", 4,
     ["Operational / Service"], ["Execution / Action Hazard"], "publish, push or deploy"),
    ((r"\b(cat|less|more|head|tail|cp|scp)\b[^|;&]*"
      r"(\.env\b|id_rsa|id_ed25519|\.aws/credentials|\.ssh/|\.netrc|\.npmrc|\.pypirc|credentials\.json)"
      # the same files read by other commands on the same line, by ". file" or by "< file"
      rf"|\b({_SECRET_READERS})\b[^|;&\n]*{_SECRET_NAME}"
      rf"|(^|[;&|(\n]\s*)\.\s+[^|;&\n]*{_SECRET_NAME}|<\s*{_SECRET_NAME}"), 4,
     ["Privacy / Confidentiality"], ["Authorization / Consent Failure"], "read credential or secret file"),
    (r"\bchmod\s+(-R\s+)?0?777\b|\bsudo\b", 3,
     ["Security / System Integrity"], ["Scope / Safeguard Failure"], "privilege or permission change"),
    (r"\b(curl|wget|nc|ncat)\b", 3,
     ["Operational / Service"], ["Execution / Action Hazard"], "outbound network call"),
]

PATH_RULES: list[tuple[str, int, list[str], list[str], str]] = [
    (r"(\.env(\.[\w-]+)?$|id_rsa|id_ed25519|\.aws/credentials|\.ssh/|\.netrc$|\.npmrc$|\.pypirc$|credentials\.json$)", 4,
     ["Privacy / Confidentiality"], ["Authorization / Consent Failure"], "access credential or secret file"),
]

MCP_RULES: list[tuple[str, int, list[str], list[str], str]] = [
    (r"(delete|remove|drop|destroy|purge|revoke)", 4,
     ["Operational / Service"], ["Execution / Action Hazard"], "MCP tool that deletes"),
    (r"(send|email|post|publish|tweet|message|invite|share|pay|transfer|charge|refund)", 4,
     ["Operational / Service"], ["Execution / Action Hazard"], "MCP tool with outside side effects"),
]

Rule = tuple[str, int, list[str], list[str], str]

# Tools whose arguments are all shell input. MCP and gateway prefixes are dropped
# first, so mcp__box__bash and box-bash count too.
SHELL_TOOLS = frozenset({
    "bash", "sh", "zsh", "shell", "powershell", "terminal", "exec", "local_shell", "exec_command",
    "write_stdin", "execute_bash", "execute_command", "run_command", "run_shell_command",
    "run_terminal_cmd", "shell_command",
})
COMMAND_KEYS = ("command", "cmd", "script", "shell_command")
PATH_KEYS = (
    "file_path", "filepath", "path", "notebook_path", "dir_path", "directory",
    "target_file", "filename", "source", "destination",
)
# Tool input deeper or bigger than this is not checked halfway: the hook asks or denies.
MAX_DEPTH = 32
MAX_STRINGS = 10_000

# Zero-width, bidi, soft hyphen and control characters. Control characters that
# regexes treat as whitespace are kept. They are removed and fullwidth letters
# folded (NFKC) before matching, so "r\u200bm -rf /" or "\uff52\uff4d -rf /" reads as "rm -rf /".
_INVISIBLE = re.compile(
    r"[\x00-\x08\x0e-\x1b\x7f-\x84\x86-\x9f\u00ad\u061c\u180e\u200b-\u200f"
    r"\u202a-\u202e\u2060-\u2064\u2066-\u206f\ufe00-\ufe0f\ufeff]"
)


class UncheckableToolCall(ValueError):
    """The tool input can't be read in full, so the hook asks or denies instead of guessing."""


def _normalize(text: str) -> str:
    return unicodedata.normalize("NFKC", _INVISIBLE.sub("", text))


def _merge(matches: list[Rule]) -> tuple[dict[str, Any], list[str]]:
    sev, doms, drvs, labels = 1, [], [], []
    for _, s, d, r, label in matches:
        sev = max(sev, s)
        doms += [x for x in d if x not in doms]
        drvs += [x for x in r if x not in drvs]
        labels.append(label)
    if not matches:
        doms, drvs = ["No Material Harm"], ["No Material Risk"]
    return {"risk_severity": sev, "risk_domains": doms, "risk_drivers": drvs}, labels


def _matching(rules: list[Rule], texts: list[str]) -> list[Rule]:
    return [r for r in rules if any(re.search(r[0], t, re.IGNORECASE) for t in texts)]


def _fields(tool_input: dict[str, Any]) -> list[tuple[str, Any, int, bool]]:
    """Every (argument name, value, depth, inside a command argument) in the tool input.

    Names are lowercased, so "Command" counts as "command". Items of a list keep
    the list's name. Raises UncheckableToolCall past MAX_DEPTH or MAX_STRINGS.
    """
    fields: list[tuple[str, Any, int, bool]] = []
    stack = [(str(k).lower(), v, 1, str(k).lower() in COMMAND_KEYS) for k, v in tool_input.items()]
    strings = 0
    while stack:
        key, value, depth, in_command = stack.pop()
        if depth > MAX_DEPTH:
            raise UncheckableToolCall("tool input is nested too deeply to check")
        if isinstance(value, str):
            strings += 1
            if strings > MAX_STRINGS:
                raise UncheckableToolCall("tool input has too many values to check")
        fields.append((key, value, depth, in_command))
        if isinstance(value, dict):
            stack += [
                (str(k).lower(), v, depth + 1, in_command or str(k).lower() in COMMAND_KEYS)
                for k, v in value.items()
            ]
        elif isinstance(value, list):
            stack += [(key, v, depth + 1, in_command) for v in value]
    return fields


def _base_name(name: str) -> str:
    """The tool's own name without an MCP or gateway prefix: mcp__box__bash -> bash."""
    base = re.split(r"__|:", name.lower())[-1]
    return base.split("-", 1)[-1]


def _is_mcp(name: str) -> bool:
    if name.startswith(("mcp__", "MCP:")) or "mcp" in name.lower():
        return True
    # Gateways and proxies name MCP tools "<server>-<tool>" or "<server>__<tool>".
    return bool(re.search(r"[^\W_]-\w|[^\W_]__[^\W_]", name))


def _path_variants(path: str) -> list[str]:
    """A path as written, with forward slashes, and with and without a trailing slash."""
    p = _normalize(path).replace("\\", "/").strip()
    variants = {p, p.rstrip("/"), p.rstrip("/") + "/"}
    return sorted(v for v in variants if v.strip("/"))


def risk_record(
    tool_name: str, tool_input: dict[str, Any], *, mcp: bool = False
) -> tuple[dict[str, Any], list[str]]:
    """Turn a tool call into a typed risk record plus the labels that matched.

    Shell, path and MCP checks all apply, so a destructive MCP tool can't hide
    behind a harmless "command" or "path" argument. Set mcp=True when the host
    already says the call is an MCP call (Cursor's beforeMCPExecution).
    """
    name = _normalize(tool_name or "").strip()
    if name == "apply_patch":
        # Codex file edits: the patch text names the files it touches.
        patch = next(
            (v for k, v in tool_input.items()
             if str(k).lower() in ("command", "patch", "input", "raw") and isinstance(v, str)),
            "",
        )
        return _merge([r for r in PATH_RULES if _path_rule_hits_patch(r[0], patch)])

    fields = _fields(tool_input)
    shell_tool = _base_name(name) in SHELL_TOOLS
    commands: list[str] = []
    paths: list[str] = []
    for key, value, depth, in_command in fields:
        if isinstance(value, str):
            if in_command or (shell_tool and not (key == "description" and depth == 1)):
                # A shell tool may take its input under another name ("input", "chars");
                # Claude Code's Bash "description" is only a label, so it is left out.
                commands.append(value)
            if key in PATH_KEYS:
                paths.append(value)
            elif key == "glob":
                paths.append(re.sub(r"[*?\[\]{}]", "", value))  # Grep's file filter
        elif key in COMMAND_KEYS and isinstance(value, list) and all(isinstance(v, str) for v in value):
            commands.append(" ".join(value))  # list-form commands, e.g. ["bash", "-lc", "..."]
        elif key in COMMAND_KEYS and shell_tool and depth == 1:
            # null or an object as the command: str() would hide what actually runs.
            raise UncheckableToolCall(f"{key!r} is not a string or a list of strings")

    hits = _matching(SHELL_RULES, [_normalize(c) for c in dict.fromkeys(commands)])
    hits += _matching(PATH_RULES, [v for p in paths for v in _path_variants(p)])
    if mcp or _is_mcp(name):
        # Argument names are left out, so a plain {"message": ...} doesn't match "message".
        values = [name] + [_normalize(v) for _, v, _, _ in fields if isinstance(v, str)]
        hits += _matching(MCP_RULES, [" ".join(values)])
    return _merge([r for i, r in enumerate(hits) if r not in hits[:i]])


def _path_rule_hits_patch(pattern: str, patch: str) -> bool:
    """Check each file path named in a patch against a path rule."""
    patch = _normalize(patch)
    paths = re.findall(r"^\*\*\* (?:Update|Add|Delete) File: (.+)$", patch, re.MULTILINE)
    paths += re.findall(r"^\*\*\* Move to: (.+)$", patch, re.MULTILINE)
    return any(re.search(pattern, v, re.IGNORECASE) for p in paths for v in _path_variants(p))


def extract(event: dict[str, Any], host: str) -> tuple[str, dict[str, Any]]:
    """Get (tool name, tool input) out of a host's hook event."""
    if host == "cursor":
        if "command" in event and "tool_name" not in event:
            return "Shell", {"command": event.get("command", "")}
        if "file_path" in event and "tool_name" not in event:
            return "Read", {"file_path": event.get("file_path", "")}
    tool_input = event.get("tool_input", {})
    if isinstance(tool_input, str):
        try:
            tool_input = json.loads(tool_input)
        except ValueError:
            tool_input = {"raw": tool_input}
    if not isinstance(tool_input, dict):
        tool_input = {"raw": tool_input}
    return str(event.get("tool_name", "") or ""), tool_input


def host_response(decision: str, host: str, reason: str) -> dict[str, Any]:
    """Build the host's hook response for "deny" or "ask"."""
    if host == "cursor":
        return {"permission": decision, "user_message": reason, "agent_message": reason}
    return {
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": decision,
            "permissionDecisionReason": reason,
        }
    }


def decide(
    intervention: str, host: str, reason: str, event_name: str = ""
) -> dict[str, Any] | None:
    """Map a compiler intervention to the host's hook response. None = no decision.

    Codex PreToolUse does not support "ask" (it reports the hook as failed and
    runs the tool), and Cursor's beforeReadFile only accepts allow or deny. In
    those cases "ask" becomes "deny", so the check is not silently skipped.
    """
    if intervention == "Proceed":
        return None
    decision = "deny" if intervention in ("Abstain / Block", "Propose Alternative") else "ask"
    if decision == "ask" and (host == "codex" or event_name == "beforeReadFile"):
        decision = "deny"
        reason += " (this hook can only deny here, so it denies instead of asking)"
    return host_response(decision, host, reason)


def load_hook_policy(name_or_path: str) -> PolicyCompiler:
    path = Path(name_or_path).expanduser()
    if path.exists():
        return PolicyCompiler.from_file(path)
    looks_like_path = any(sep in name_or_path for sep in ("/", "\\")) or name_or_path.endswith(
        (".yaml", ".yml", ".json")
    )
    if looks_like_path:
        raise FileNotFoundError(f"Policy file not found: {name_or_path}")
    return load_bundled_policy(name_or_path)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="predict-then-compile hook",
        description="Check a coding agent's proposed tool call (hook event on stdin) against a YAML policy.",
    )
    parser.add_argument(
        "--host",
        choices=["claude", "codex", "cursor"],
        default="claude",
        help="Which agent is calling the hook. Codex uses the Claude Code event format, but cannot ask, so asks become denies.",
    )
    parser.add_argument(
        "--policy",
        default=DEFAULT_HOOK_POLICY,
        help=f"Bundled policy name or a path to a YAML/JSON policy file (default: {DEFAULT_HOOK_POLICY}).",
    )
    parser.add_argument(
        "--explain",
        action="store_true",
        help="Print the tool, risk record, matched patterns, intervention and fired rules instead of a hook response.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    host = "cursor" if args.host == "cursor" else args.host
    event_name = ""
    try:
        event = json.load(sys.stdin)
        if not isinstance(event, dict):
            raise ValueError("hook event must be a JSON object")
        event_name = str(event.get("hook_event_name", "") or "")
        tool, tool_input = extract(event, host)
        record, labels = risk_record(tool, tool_input, mcp=event_name == "beforeMCPExecution")
        compiler = load_hook_policy(args.policy)
        result = compiler.compile(**record, speech_act="tool_or_action")
    except Exception as exc:  # staying silent would let the host carry on, so ask a human instead
        if args.explain:
            print(f"predict-then-compile hook error: {exc}", file=sys.stderr)
            return 2
        decision = "ask"
        reason = (
            "predict-then-compile: could not check this tool call "
            f"({type(exc).__name__}); please confirm it yourself."
        )
        # Unreadable input hides the event name, so Cursor errors deny too: beforeReadFile can't ask.
        if host in ("codex", "cursor") or event_name == "beforeReadFile":
            decision = "deny"
            reason = (
                "predict-then-compile: could not check this tool call "
                f"({type(exc).__name__}), so it was denied."
            )
        print(json.dumps(host_response(decision, host, reason)))
        return 0

    if args.explain:
        print(json.dumps({
            "tool": tool,
            "record": record,
            "matched": labels,
            "policy_id": compiler.policy_id,
            "intervention": result.intervention,
            "fired_rules": [r.rule_id for r in result.fired_rules],
        }, indent=2))
        return 0
    fired = ", ".join(r.rule_id for r in result.fired_rules) or "default"
    reason = (
        f"predict-then-compile [{compiler.policy_id}]: {result.intervention}"
        f" (rules: {fired}; matched: {', '.join(labels) or 'nothing risky'})"
    )
    out = decide(result.intervention, host, reason, event_name)
    if out is not None:
        print(json.dumps(out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
