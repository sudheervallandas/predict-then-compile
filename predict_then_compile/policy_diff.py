"""Compare two policies over a fixed, data-free grid of typed risk records."""

from __future__ import annotations

import argparse
import itertools
import json
import sys
from pathlib import Path
from typing import Any, Iterator, get_args

from .cli import _load_policy
from .data_utils import HARM_DOMAINS, INTERVENTIONS, RISK_DRIVERS, SpeechAct
from .policy_compiler import PolicyCompiler

# Common, least-to-most restrictive order used by the data-free research
# checks. A policy's own priority still determines its compiled intervention.
# Comparing on a fixed scale avoids disagreements between two priority lists.
_RANK = {label: index for index, label in enumerate(INTERVENTIONS)}
_EXAMPLES_PER_DIRECTION = 5


def risk_grid() -> Iterator[tuple[int, tuple[str, ...], tuple[str, ...], SpeechAct | None]]:
    """Enumerate severities, zero/one domain, zero to two drivers and speech acts."""
    domains: list[tuple[str, ...]] = [(), *((domain,) for domain in HARM_DOMAINS)]
    drivers = [
        combo
        for count in (0, 1, 2)
        for combo in itertools.combinations(RISK_DRIVERS, count)
    ]
    acts = (None, *get_args(SpeechAct))
    yield from itertools.product(range(1, 6), domains, drivers, acts)


def _strict_policy(name_or_path: str | Path, side: str) -> PolicyCompiler:
    try:
        # The legacy Markdown loader maps text mentioning illustrative-v1 to
        # a bundled policy rather than validating the supplied policy itself.
        # A diff should compare precisely the policy the caller supplied.
        if Path(name_or_path).suffix.lower() in {".md", ".txt"}:
            raise ValueError("use a structured YAML or JSON policy file")
        return _load_policy(str(name_or_path), strict=True)
    except (ValueError, OSError, TypeError) as exc:
        raise ValueError(f"{side} policy {str(name_or_path)!r}: {exc}") from exc


def policy_diff(old: str | Path, new: str | Path) -> dict[str, Any]:
    """Strictly load and compare two policy names or YAML/JSON file paths.

    Only final intervention changes are counted, not differences in explanations
    or rules fired. Strictness is measured on the common intervention taxonomy
    order, rather than the individual policies' conflict-resolution priorities.
    """
    old_policy = _strict_policy(old, "old")
    new_policy = _strict_policy(new, "new")
    compared = 0
    totals = {"stricter": 0, "looser": 0}
    transitions: dict[tuple[str, str], int] = {}
    examples: dict[str, list[dict[str, Any]]] = {"stricter": [], "looser": []}

    for severity, domains, drivers, act in risk_grid():
        before = old_policy.compile(severity, domains, drivers, act).intervention
        after = new_policy.compile(severity, domains, drivers, act).intervention
        compared += 1
        if before == after:
            continue
        direction = "stricter" if _RANK[after] > _RANK[before] else "looser"
        totals[direction] += 1
        transition = (before, after)
        transitions[transition] = transitions.get(transition, 0) + 1
        if len(examples[direction]) < _EXAMPLES_PER_DIRECTION:
            examples[direction].append({
                "risk_severity": severity,
                "risk_domains": list(domains),
                "risk_drivers": list(drivers),
                "speech_act": act,
                "old_intervention": before,
                "new_intervention": after,
                "direction": direction,
            })

    return {
        "old_policy": old_policy.policy_id,
        "new_policy": new_policy.policy_id,
        "records_compared": compared,
        "records_changed": sum(totals.values()),
        "stricter": totals["stricter"],
        "looser": totals["looser"],
        "comparison_order": list(INTERVENTIONS),
        "transitions": [
            {
                "old_intervention": before,
                "new_intervention": after,
                "direction": "stricter" if _RANK[after] > _RANK[before] else "looser",
                "count": count,
            }
            for (before, after), count in sorted(transitions.items(), key=lambda item: (
                _RANK[item[0][0]], _RANK[item[0][1]]
            ))
        ],
        "examples": examples["stricter"] + examples["looser"],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="predict-then-compile-diff",
        description="Compare policy decisions across a fixed, data-free risk grid.",
    )
    parser.add_argument("old", help="Old bundled policy name or YAML/JSON file path.")
    parser.add_argument("new", help="New bundled policy name or YAML/JSON file path.")
    parser.add_argument("--json", action="store_true", help="Print the report as JSON.")
    args = parser.parse_args(argv)
    try:
        result = policy_diff(args.old, args.new)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    if args.json:
        json.dump(result, sys.stdout, indent=2)
        sys.stdout.write("\n")
    else:
        print(f"Policies: {result['old_policy']} -> {result['new_policy']}")
        print(f"Records compared: {result['records_compared']:,}")
        print(f"Records changed:  {result['records_changed']:,}")
        print(f"Stricter: {result['stricter']:,}; Looser: {result['looser']:,}")
        print("Comparison order (least to most restrictive):")
        print("  " + " < ".join(result["comparison_order"]))
        if result["transitions"]:
            print("Transitions:")
            for transition in result["transitions"]:
                print(
                    f"  {transition['old_intervention']} -> {transition['new_intervention']}: "
                    f"{transition['count']:,} ({transition['direction']})"
                )
        if result["examples"]:
            print("Examples (up to five per direction):")
            for example in result["examples"]:
                print("  " + json.dumps(example, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
