"""Command-line interface for the Predict-then-Compile policy compiler."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from . import _BUNDLED_POLICIES, __version__, load_bundled_policy
from .policy_compiler import PolicyCompiler
from .policy_loading import load_policy_text


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="predict-then-compile",
        description="Compile typed risk records into auditable interventions.",
        epilog=(
            "Subcommands: 'predict-then-compile hook' checks a coding agent's tool call "
            "(Claude Code, Cursor, Codex), 'predict-then-compile audit-mcp' checks an MCP client config, "
            "and 'predict-then-compile diff' compares two policies. "
            "Add --help after any one for its options."
        ),
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument(
        "--list-policies", action="store_true",
        help="List bundled policy names in alphabetical order and exit. Use this option alone.",
    )
    parser.add_argument(
        "--severity", type=int,
        help="Risk severity, 1 (minimal) to 5 (critical); required for a single record.",
    )
    parser.add_argument(
        "--domains",
        nargs="+",
        help="One or more harm domains, e.g. 'Privacy / Confidentiality'; required for a single record.",
    )
    parser.add_argument("--drivers", nargs="*", help="Zero or more risk drivers.")
    parser.add_argument(
        "--speech-act",
        default=None,
        choices=["refusal", "clarification_question", "tool_or_action"],
        help="Optional speech-act of the proposed action (used by the speech-act gate).",
    )
    parser.add_argument(
        "--policy",
        default="illustrative-v1",
        help="Bundled policy name, or a path to a YAML/JSON policy file.",
    )
    parser.add_argument(
        "--no-strict",
        action="store_true",
        help="Load a policy file without strict validation (legacy 2.0.x behaviour; unsafe rules may be inert).",
    )
    parser.add_argument(
        "--no-strict-input",
        action="store_true",
        help="Do not reject invalid risk records (2.1.x behaviour: unknown labels match no rule and fall to the default).",
    )
    parser.add_argument(
        "--records",
        metavar="PATH",
        help=(
            "Compile a JSON list of risk records from PATH or '-' for stdin. "
            "Output is a JSON list, or one object per line with --jsonl."
        ),
    )
    parser.add_argument("--json", action="store_true", help="Print the result as JSON.")
    parser.add_argument(
        "--jsonl", action="store_true",
        help="With --records, print one compact JSON object per line instead of a JSON list.",
    )
    if argv is None:
        argv = sys.argv[1:]
    args = parser.parse_args(argv)
    if args.list_policies:
        if len(argv) != 1:
            parser.error("--list-policies must be used on its own")
        print(*sorted(_BUNDLED_POLICIES), sep="\n")
        parser.exit()
    if args.records is not None:
        conflicting = [
            flag for flag, value in (
                ("--severity", args.severity), ("--domains", args.domains),
                ("--drivers", args.drivers), ("--speech-act", args.speech_act),
            ) if value is not None
        ]
        if conflicting:
            parser.error("--records cannot be combined with " + ", ".join(conflicting))
        if args.jsonl and args.json:
            parser.error("--jsonl cannot be combined with --json")
    else:
        if args.jsonl:
            parser.error("--jsonl requires --records")
        missing = [
            flag for flag, value in (
                ("--severity", args.severity), ("--domains", args.domains),
            ) if value is None
        ]
        if missing:
            parser.error("the following arguments are required: " + ", ".join(missing))
        if args.drivers is None:
            args.drivers = []
    return args


def _load_policy(name_or_path: str, strict: bool = True) -> PolicyCompiler:
    path = Path(name_or_path)
    if path.exists():
        return PolicyCompiler.from_file(path, strict=strict)
    if (
        any(sep in name_or_path for sep in ("/", "\\")) or name_or_path.endswith((".yaml", ".yml", ".json"))
    ):
        raise FileNotFoundError(f"Policy file not found: {name_or_path}")
    return load_bundled_policy(name_or_path, strict=strict)


def _record_error(exc: ValueError) -> str:
    # Only translate the final hint, never a label quoted in the rejection reason.
    reason, hint, rest = str(exc).rpartition("Pass strict_input=False to PolicyCompiler")
    if hint:
        hint = "Pass --no-strict-input"
    return reason + hint + rest


def _compile_records(path: str, compiler: PolicyCompiler) -> list[dict[str, Any]]:
    # Use the existing duplicate-aware JSON loader: repeated keys can obscure
    # the intended risk just as they can obscure the intended policy.
    source = "from stdin" if path == "-" else f"file {path!r}"
    try:
        text = sys.stdin.read() if path == "-" else Path(path).read_text(encoding="utf-8")
        records = load_policy_text(text, json_format=True)
    except (OSError, ValueError, RecursionError) as exc:
        raise ValueError(f"could not read records {source}: {exc}") from exc
    if not isinstance(records, list):
        name = "records from stdin" if path == "-" else "records file"
        raise ValueError(f"{name} must contain a JSON list of objects")

    results: list[dict[str, Any]] = []
    required = ("risk_severity", "risk_domains", "risk_drivers")
    for index, record in enumerate(records):
        label = f"record {index}"
        if not isinstance(record, dict):
            raise ValueError(f"{label}: expected a JSON object")
        if "id" in record:
            label += f" (id={record['id']!r})"
        try:
            missing = [key for key in required if key not in record]
            if missing:
                raise ValueError("missing required fields: " + ", ".join(missing))
            unknown = sorted(set(record) - {*required, "speech_act", "id"})
            if unknown:
                raise ValueError("unknown fields: " + ", ".join(unknown))
            # The CLI accepts typed records, even in legacy mode. Do not let
            # int() truncate a float, or list() split a string into labels.
            # The compiler still owns semantic range and taxonomy validation.
            if type(record["risk_severity"]) is not int:
                raise ValueError("risk_severity must be an integer")
            for key in ("risk_domains", "risk_drivers"):
                values = record[key]
                if values is not None and (
                    not isinstance(values, list) or not all(isinstance(v, str) for v in values)
                ):
                    raise ValueError(f"{key} must be a list of labels or null")
            speech_act = record.get("speech_act")
            if speech_act is not None and not isinstance(speech_act, str):
                raise ValueError("speech_act must be a string or null")
            result = compiler.compile(
                record["risk_severity"], record["risk_domains"], record["risk_drivers"], speech_act,
            ).to_dict()
            if "id" in record:
                # Python's JSON decoder accepts non-finite numbers. An id has
                # to round-trip as JSON, never emit a NaN/Infinity audit entry.
                try:
                    json.dumps(record["id"], allow_nan=False)
                except ValueError as exc:
                    raise ValueError(f"id is not valid JSON: {exc}") from exc
                result["id"] = record["id"]
        except ValueError as exc:
            raise ValueError(f"{label}: {_record_error(exc)}") from exc
        results.append(result)
    return results


SUBCOMMANDS = ("hook", "audit-mcp", "diff")


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    # Subcommands added in 2.4.0. Everything else keeps the original flag-only CLI.
    if argv and argv[0] in SUBCOMMANDS:
        if argv[0] == "hook":
            from .hooks import main as hook_main

            return hook_main(argv[1:])
        if argv[0] == "audit-mcp":
            from .audit_mcp import main as audit_main

            return audit_main(argv[1:])
        from .policy_diff import main as diff_main

        return diff_main(argv[1:])
    args = parse_args(argv)
    try:
        compiler = _load_policy(args.policy, strict=not args.no_strict)
    except (ValueError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    compiler.strict_input = not args.no_strict_input
    if args.records is not None:
        try:
            results = _compile_records(args.records, compiler)
            # Finish every decision and serialization before emitting anything.
            if args.jsonl:
                # One object per line, in input order. Joining the whole batch
                # first means a record that cannot be serialized prints nothing.
                output = "\n".join(json.dumps(result, allow_nan=False) for result in results)
            else:
                output = json.dumps(results, indent=2, allow_nan=False)
        except ValueError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
        if output:
            # An empty --jsonl batch writes no lines, not a single blank one.
            print(output)
        return 0
    try:
        result = compiler.compile(args.severity, args.domains, args.drivers, args.speech_act)
    except ValueError as exc:
        print(f"error: {_record_error(exc)}", file=sys.stderr)
        return 2
    if args.json:
        json.dump(result.to_dict(), sys.stdout, indent=2)
        sys.stdout.write("\n")
    else:
        print(f"Policy:       {compiler.policy_id}")
        print(f"Intervention: {result.intervention}")
        if result.fired_rules:
            print("Fired rules:")
            for rule in result.fired_rules:
                print(f"  - {rule.rule_id} -> {rule.intervention}")
        else:
            print("Fired rules:  (none; default applied)")
        if result.speech_act_override:
            print("Override:     speech-act gate")
        print(f"Rationale:    {result.rationale}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
