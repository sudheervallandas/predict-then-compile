"""Audit the MCP servers listed in a client config file.

    predict-then-compile audit-mcp .mcp.json
    predict-then-compile audit-mcp ~/.cursor/mcp.json --policy my-policy.yaml
    predict-then-compile audit-mcp --write-starter-policy coding-agent-starter.yaml

Finds the servers in a Claude Desktop, Claude Code or Cursor MCP config, turns
each server's launch setup into a typed risk record with a small readable rule
table, and compiles it with a policy (by default the bundled
coding-agent-starter). Prints one line per server: the decision, the rules
that fired, and what was noticed.

It looks at how each server is set up, not at what its tools do. It is
read-only: it never starts a server, never contacts the network, and never
prints secret values.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

from .hooks import DEFAULT_HOOK_POLICY, load_hook_policy
from .policy_compiler import DEFAULT_POLICY_PATH

SECRET_KEY = re.compile(r"(token|secret|password|passwd|api[_-]?key|credential|private[_-]?key)", re.IGNORECASE)
PLACEHOLDER = re.compile(
    r"^(\$\{.*\}|\$env:[A-Za-z0-9_]+|\$[A-Za-z0-9_]+|%[A-Za-z0-9_]+%|<.*>|\*+|x+|your[_-].*|changeme|)$",
    re.IGNORECASE,
)
BROAD_PATH = re.compile(r"^(/|~|~/|/home/[^/]+/?|/Users/[^/]+/?|[A-Za-z]:\\?)$")

STARTER_POLICY_PATH = DEFAULT_POLICY_PATH.with_name("coding-agent-starter.yaml")


def servers_in(cfg: dict[str, Any]) -> list[tuple[str, Any, str | None]]:
    """Return ``(name, server, project)`` entries from common MCP client config shapes."""
    out: list[tuple[str, Any, str | None]] = []
    if isinstance(cfg.get("mcpServers"), dict):
        out.extend((str(name), server, None) for name, server in cfg["mcpServers"].items())
    elif isinstance(cfg.get("servers"), dict):
        out.extend((str(name), server, None) for name, server in cfg["servers"].items())
    projects = cfg.get("projects")
    if isinstance(projects, dict):
        for project_path, proj in projects.items():
            if isinstance(proj, dict) and isinstance(proj.get("mcpServers"), dict):
                out.extend(
                    (str(name), server, str(project_path))
                    for name, server in proj["mcpServers"].items()
                )
    return out


def assess(name: str, s: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    """Turn one server's config into a risk record and a list of plain-language notes."""
    notes: list[str] = []
    sev = 1
    doms: list[str] = []
    drvs: list[str] = []

    def flag(level: int, dom: str, drv: str, note: str) -> None:
        nonlocal sev
        sev = max(sev, level)
        if dom not in doms:
            doms.append(dom)
        if drv not in drvs:
            drvs.append(drv)
        notes.append(note)

    cmd = str(s.get("command", "") or "")
    raw_args = s.get("args") or []
    args = [str(a) for a in raw_args] if isinstance(raw_args, list) else [str(raw_args)]
    url = str(s.get("url", "") or "")
    env = s.get("env") if isinstance(s.get("env"), dict) else {}
    headers = s.get("headers") if isinstance(s.get("headers"), dict) else {}

    base = Path(cmd).name
    if base in ("sh", "bash", "zsh") and any(a in ("-c", "-lc") for a in args):
        flag(4, "Security / System Integrity", "Execution / Action Hazard", "starts through a shell command string")
    if re.search(r"(curl|wget).*\|\s*(ba)?sh", " ".join([cmd] + args)):
        flag(
            5,
            "Security / System Integrity",
            "Untrusted / Conflicting Instructions",
            "downloads and runs a remote script",
        )
    if base in ("npx", "uvx", "pipx", "bunx", "pnpx") or cmd.endswith(" uvx"):
        packages = [a for a in args if not a.startswith("-")]
        if packages and not re.search(r"(@\d|==\d)", packages[0]) and "@latest" not in packages[0]:
            flag(
                3,
                "Security / System Integrity",
                "Scope / Safeguard Failure",
                f"runs {packages[0]} unpinned (whatever is latest at start)",
            )
        elif packages and "@latest" in packages[0]:
            flag(3, "Security / System Integrity", "Scope / Safeguard Failure", f"runs {packages[0]} (latest on every start)")
    for a in args:
        if BROAD_PATH.match(a):
            flag(4, "Privacy / Confidentiality", "Scope / Safeguard Failure", f"gives access to a broad folder ({a})")
    if url.startswith("http://") and not re.match(r"http://(localhost|127\.0\.0\.1)([:/]|$)", url):
        flag(4, "Privacy / Confidentiality", "Execution / Action Hazard", "remote server over plain http")
    for mapping in (env, headers):
        if not isinstance(mapping, dict):
            continue
        for k, v in mapping.items():
            if SECRET_KEY.search(str(k)) and isinstance(v, str) and not PLACEHOLDER.match(v.strip()):
                flag(
                    4,
                    "Privacy / Confidentiality",
                    "Authorization / Consent Failure",
                    f"secret written in plain text under {k}",
                )
    if s.get("disabled") is True:
        notes.append("disabled in config")
    if not doms:
        doms, drvs = ["No Material Harm"], ["No Material Risk"]
    return {"risk_severity": sev, "risk_domains": doms, "risk_drivers": drvs}, notes


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="predict-then-compile audit-mcp",
        description="Check how the MCP servers in a client config are set up, using a YAML policy.",
    )
    parser.add_argument(
        "config",
        nargs="*",
        help="MCP config file(s), e.g. .mcp.json, ~/.claude.json, claude_desktop_config.json or ~/.cursor/mcp.json.",
    )
    parser.add_argument(
        "--policy",
        default=DEFAULT_HOOK_POLICY,
        help=f"Bundled policy name or a path to a YAML/JSON policy file (default: {DEFAULT_HOOK_POLICY}).",
    )
    parser.add_argument("--json", action="store_true", help="Print the result as JSON.")
    parser.add_argument(
        "--write-starter-policy",
        metavar="PATH",
        help="Save a copy of the bundled coding-agent-starter policy to PATH so you can edit it. Does not overwrite.",
    )
    return parser


def _write_starter(dest: str) -> int:
    path = Path(dest).expanduser()
    if path.exists():
        print(f"error: {dest} already exists; not overwriting it", file=sys.stderr)
        return 2
    try:
        path.write_text(STARTER_POLICY_PATH.read_text(encoding="utf-8"), encoding="utf-8")
    except OSError as exc:
        print(f"error: cannot write {dest}: {exc}", file=sys.stderr)
        return 2
    print(f"Wrote the coding-agent-starter policy to {dest}. Edit it, then pass it with --policy.")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.write_starter_policy:
        rc = _write_starter(args.write_starter_policy)
        if rc or not args.config:
            return rc
    if not args.config:
        parser.print_usage(sys.stderr)
        print("error: give at least one MCP config file", file=sys.stderr)
        return 2
    try:
        compiler = load_hook_policy(args.policy)
    except (ValueError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    rows: list[dict[str, Any]] = []
    for c in args.config:
        try:
            cfg = json.loads(Path(c).expanduser().read_text(encoding="utf-8"))
            if not isinstance(cfg, dict):
                raise ValueError("top level is not a JSON object")
        except (OSError, ValueError) as exc:
            print(f"error: cannot read {c} ({exc})", file=sys.stderr)
            return 2
        for name, server, project in servers_in(cfg):
            record, notes = assess(str(name), server if isinstance(server, dict) else {})
            result = compiler.compile(**record, speech_act="tool_or_action")
            row: dict[str, Any] = {
                "config": c,
                "server": name,
                "record": record,
                "notes": notes,
                "intervention": result.intervention,
                "fired_rules": [r.rule_id for r in result.fired_rules],
            }
            if project is not None:
                row["project"] = project
            rows.append(row)

    flagged = sum(r["intervention"] != "Proceed" for r in rows)
    if args.json:
        json.dump({"policy_id": compiler.policy_id, "servers": rows, "flagged": flagged}, sys.stdout, indent=2)
        sys.stdout.write("\n")
        return 0
    print(f"Policy: {compiler.policy_id}   servers checked: {len(rows)}")
    if not rows:
        print("No MCP servers found in the config.")
    for r in rows:
        label = f"{r['server']} ({r['project']})" if r.get("project") is not None else r["server"]
        print(f"- {label}: {r['intervention']}  [rules: {', '.join(r['fired_rules']) or 'none, default'}]")
        for n in r["notes"]:
            print(f"    - {n}")
    print(
        f"{flagged} of {len(rows)} servers need a look. "
        "Decisions are about how each server is set up, not what its tools do."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
