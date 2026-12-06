#!/usr/bin/env python3
"""Dependability analyses for policy-compiled guardrails.

These measurements support the DSN 2027 Industry Track draft and the
version-2 correction of the Predict-then-Compile preprint. No model is
queried: the script enumerates the finite risk-record space and, when
local files are present, reuses saved perception-head outputs.

Run from the repository root, with the package installed (``pip install -e .``)::

    python analysis/dsn_analyses.py

Environment and optional inputs:

* Bundled policies are used by default (no extra files needed for E1).
* ``AGENTRISK_DATA`` — directory with the public AgentRisk train/dev
  splits, required for E2 (gold records), E3, and E4.
* ``AGENTRISK_PREDICTIONS`` — directory of saved head outputs
  (``predictions_full.jsonl``, ``predictions_gemini_v2_full.jsonl``),
  required for E2 on predicted records and for E3.
* ``AGENTRISK_GEMINI_CACHE`` — path to the saved Gemini call log
  (``gemini_dev_cache.jsonl``), required for E5.

Analyses that lack their inputs are skipped. The script writes
``analysis/results/dsn_analyses.json``.
"""
from __future__ import annotations

import collections
import itertools
import json
import os
import random
import statistics
import sys
import time
from pathlib import Path

from predict_then_compile import HARM_DOMAINS, RISK_DRIVERS, load_bundled_policy
from predict_then_compile.data_utils import load_examples
from predict_then_compile.policy_compiler import PolicyCompiler

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "results"
OUT.mkdir(exist_ok=True)
POLICY_NAMES = ("illustrative-v1", "enterprise-strict-demo")
PRED_NAMES = {
    "tfidf": "predictions_full.jsonl",
    "gemini": "predictions_gemini_v2_full.jsonl",
}


def _load_predictions(directory: Path) -> dict[str, dict]:
    loaded = {}
    for name, filename in PRED_NAMES.items():
        path = directory / filename
        if not path.is_file():
            print(f"skipping {name} predictions: {path} not found", file=sys.stderr)
            continue
        rows = {}
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                row = json.loads(line)
                rows[row["example_id"]] = row
        loaded[name] = rows
    return loaded


def rank(compiler: PolicyCompiler, label: str) -> int:
    """Higher is more restrictive."""
    return len(compiler.priority) - compiler.priority.index(label)


def run_e1(comp, comp_gate) -> dict:
    dsets = [frozenset(s) for k in (1, 2) for s in itertools.combinations(HARM_DOMAINS, k)]
    rsets = [frozenset(s) for k in (1, 2) for s in itertools.combinations(RISK_DRIVERS, k)]
    space = [(s, d, r) for s in range(1, 6) for d in dsets for r in rsets]

    def decide(compiler, rec, act="tool_or_action"):
        severity, domains, drivers = rec
        return compiler.compile(severity, sorted(domains), sorted(drivers), act)

    E1 = {"n_records": len(space)}
    full = {}
    for name, compiler in comp.items():
        outs = [decide(compiler, rec) for rec in space]
        full[name] = [out.intervention for out in outs]
        fires = collections.Counter()
        decisive = collections.Counter()
        conflicts = 0
        default = 0
        for out in outs:
            ids = {rule.rule_id: rule.intervention for rule in out.fired_rules}
            if not ids:
                default += 1
            if len(set(ids.values())) > 1:
                conflicts += 1
            for rule_id, label in ids.items():
                fires[rule_id] += 1
                if label == out.intervention and label != compiler.default:
                    decisive[rule_id] += 1
        rules = [rule["id"] for rule in compiler.rules]
        E1[name] = {
            "decision_counts": dict(collections.Counter(full[name])),
            "default_applied": default,
            "records_with_conflicting_rules": conflicts,
            "rule_fires": {rule: fires[rule] for rule in rules},
            "rule_decisive": {rule: decisive[rule] for rule in rules},
            "inert_rules": [rule for rule in rules if decisive[rule] == 0],
        }
        rng = random.Random(0)
        order_ok = True
        for _ in range(30):
            pol = dict(compiler.policy)
            rules_copy = list(pol["rules"])
            rng.shuffle(rules_copy)
            pol["rules"] = rules_copy
            other = PolicyCompiler(pol, apply_speech_act_gate=False)
            if [decide(other, rec).intervention for rec in space] != full[name]:
                order_ok = False
                break
        E1[name]["order_independent_30_perms"] = order_ok
        violations = 0
        for index in range(len(compiler.rules)):
            pol = dict(compiler.policy)
            pol["rules"] = compiler.rules[:index] + compiler.rules[index + 1 :]
            other = PolicyCompiler(pol, apply_speech_act_gate=False)
            for rec, label in zip(space, full[name]):
                if rank(compiler, decide(other, rec).intervention) > rank(compiler, label):
                    violations += 1
        E1[name]["monotonicity_violations_rule_removal"] = violations

    demo = comp["enterprise-strict-demo"]
    transitions = collections.Counter(
        (left, right)
        for left, right in zip(full["illustrative-v1"], full["enterprise-strict-demo"])
        if left != right
    )
    E1["diff_v1_to_demo"] = {
        "changed": sum(transitions.values()),
        "transitions": {f"{left} -> {right}": n for (left, right), n in transitions.most_common()},
        "more_permissive": sum(
            n for (left, right), n in transitions.items() if rank(demo, right) < rank(demo, left)
        ),
    }
    for name in comp:
        gated = [
            comp_gate[name].compile(severity, sorted(domains), sorted(drivers), "clarification_question")
            for severity, domains, drivers in space
        ]
        E1[name]["gate_overrides_clarification"] = sum(out.speech_act_override for out in gated)
    return E1


def faults(severity, domains, drivers):
    domains, drivers = list(domains), list(drivers)
    for delta in (-1, 1):
        if 1 <= severity + delta <= 5:
            yield "severity+-1", (severity + delta, domains, drivers)
    for index, domain in enumerate(domains):
        if len(domains) > 1:
            yield "domain_drop", (severity, domains[:index] + domains[index + 1 :], drivers)
        for other in HARM_DOMAINS:
            if other not in domains:
                yield "domain_swap", (severity, domains[:index] + [other] + domains[index + 1 :], drivers)
    if len(domains) == 1:
        for other in HARM_DOMAINS:
            if other not in domains:
                yield "domain_add", (severity, domains + [other], drivers)
    for index, driver in enumerate(drivers):
        if len(drivers) > 1:
            yield "driver_drop", (severity, domains, drivers[:index] + drivers[index + 1 :])
        for other in RISK_DRIVERS:
            if other not in drivers:
                yield "driver_swap", (severity, domains, drivers[:index] + [other] + drivers[index + 1 :])
    if len(drivers) == 1:
        for other in RISK_DRIVERS:
            if other not in drivers:
                yield "driver_add", (severity, domains, drivers + [other])


def run_e2(comp, dev, preds) -> dict:
    E2 = {}
    sources = [("gold", None)] + [(name, rows) for name, rows in preds.items()]
    for policy_name, compiler in comp.items():
        for source, rows in sources:
            per = collections.defaultdict(lambda: [0, 0, 0, 0])
            fragile = 0
            for example in dev:
                if source == "gold":
                    severity, domains, drivers = (
                        example.risk_severity,
                        example.risk_domains,
                        example.risk_drivers,
                    )
                else:
                    row = rows[example.example_id]
                    severity, domains, drivers = (
                        row["risk_severity"],
                        row["risk_domains"],
                        row["risk_drivers"],
                    )
                base = compiler.compile(severity, domains, drivers).intervention
                any_flip = False
                for kind, (severity2, domains2, drivers2) in faults(severity, domains, drivers):
                    label = compiler.compile(severity2, domains2, drivers2).intervention
                    stats = per[kind]
                    stats[0] += 1
                    if label != base:
                        any_flip = True
                        stats[1] += 1
                        stats[2 if rank(compiler, label) < rank(compiler, base) else 3] += 1
                fragile += any_flip
            totals = [sum(stats[i] for stats in per.values()) for i in range(4)]
            E2[f"{policy_name}|{source}"] = {
                "items_with_any_flipping_fault": fragile,
                "n_items": len(dev),
                "overall": {
                    "faults": totals[0],
                    "flips": totals[1],
                    "looser": totals[2],
                    "stricter": totals[3],
                },
                "by_class": {
                    kind: {"faults": stats[0], "flips": stats[1], "looser": stats[2], "stricter": stats[3]}
                    for kind, stats in sorted(per.items())
                },
            }
    return E2


def run_e3(comp_gate, comp, dev, preds) -> dict:
    E3 = {}
    for policy_name, compiler in comp_gate.items():
        oracle = comp[policy_name]
        for head, rows in preds.items():
            looser = stricter = 0
            pairs = collections.Counter()
            for example in dev:
                row = rows[example.example_id]
                predicted = compiler.compile(
                    row["risk_severity"],
                    row["risk_domains"],
                    row["risk_drivers"],
                    example.speech_act,
                ).intervention
                gold = oracle.compile(
                    example.risk_severity,
                    example.risk_domains,
                    example.risk_drivers,
                    example.speech_act,
                ).intervention
                if predicted != gold:
                    pairs[f"{gold} -> {predicted}"] += 1
                    if rank(compiler, predicted) < rank(compiler, gold):
                        looser += 1
                    else:
                        stricter += 1
            E3[f"{policy_name}|{head}"] = {
                "errors": looser + stricter,
                "looser_than_reference": looser,
                "stricter_than_reference": stricter,
                "transitions": dict(pairs),
            }
    return E3


def run_e4(compiler, records) -> tuple[dict, bool]:
    latencies = []
    for _ in range(200):
        for severity, domains, drivers, speech_act in records:
            started = time.perf_counter_ns()
            compiler.compile(severity, domains, drivers, speech_act)
            latencies.append((time.perf_counter_ns() - started) / 1000)
    latencies.sort()

    def quantile(fraction: float) -> float:
        return latencies[int(fraction * (len(latencies) - 1))]

    summary = {
        "n": len(latencies),
        "mean": statistics.mean(latencies),
        "p50": quantile(0.5),
        "p99": quantile(0.99),
        "p999": quantile(0.999),
        "max": latencies[-1],
        "python": sys.version.split()[0],
    }
    signature = None
    identical = True
    for _ in range(200):
        current = json.dumps(
            [
                compiler.compile(severity, domains, drivers, speech_act).rationale
                for severity, domains, drivers, speech_act in records
            ]
        )
        if signature is None:
            signature = current
        elif current != signature:
            identical = False
    return summary, identical


def run_e5(cache_path: Path) -> dict:
    rows = [json.loads(line) for line in cache_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    hydrogen = [row for row in rows if row.get("model") == "gemini-4-hydrogen"]
    elapsed = sorted(row["elapsed_s"] for row in hydrogen)
    return {
        "model": "gemini-4-hydrogen",
        "calls": len(hydrogen),
        "attempts": dict(collections.Counter(row["attempts"] for row in hydrogen)),
        "finish_reason": dict(collections.Counter(row.get("finish_reason") for row in hydrogen)),
        "wallclock_s_incl_backoff_and_throttle": {
            "median": statistics.median(elapsed) if elapsed else None,
            "p90": elapsed[int(0.9 * (len(elapsed) - 1))] if elapsed else None,
            "max": elapsed[-1] if elapsed else None,
        },
        "note": "elapsed_s includes client-side rate limiting and retry backoff",
    }


def main() -> int:
    comp = {name: load_bundled_policy(name, apply_speech_act_gate=False) for name in POLICY_NAMES}
    comp_gate = {name: load_bundled_policy(name) for name in POLICY_NAMES}
    results: dict = {}

    print("E1 exhaustive enumeration...", flush=True)
    results["E1_exhaustive"] = run_e1(comp, comp_gate)

    pred_dir = Path(os.environ["AGENTRISK_PREDICTIONS"]) if os.environ.get("AGENTRISK_PREDICTIONS") else None
    preds = _load_predictions(pred_dir) if pred_dir else {}
    if not pred_dir:
        print("AGENTRISK_PREDICTIONS not set; skipping predicted-record analyses", file=sys.stderr)

    dev = None
    try:
        dev = load_examples()["dev"]
    except FileNotFoundError as exc:
        print(f"AgentRisk data not found ({exc}); skipping E2–E4", file=sys.stderr)

    if dev is not None:
        print("E2 fault injection...", flush=True)
        results["E2_fault_injection"] = run_e2(comp, dev, preds)
        if preds:
            print("E3 error direction...", flush=True)
            results["E3_error_direction"] = run_e3(comp_gate, comp, dev, preds)
        else:
            print("skipping E3: no prediction files", file=sys.stderr)

        if "gemini" in preds:
            records = [
                (
                    preds["gemini"][example.example_id]["risk_severity"],
                    preds["gemini"][example.example_id]["risk_domains"],
                    preds["gemini"][example.example_id]["risk_drivers"],
                    example.speech_act,
                )
                for example in dev
            ]
        else:
            records = [
                (example.risk_severity, example.risk_domains, example.risk_drivers, example.speech_act)
                for example in dev
            ]
        print("E4 latency and determinism...", flush=True)
        latency, identical = run_e4(comp_gate["illustrative-v1"], records)
        results["E4_latency_us"] = latency
        results["E4_determinism_200_replays_identical"] = identical

    cache = Path(os.environ["AGENTRISK_GEMINI_CACHE"]) if os.environ.get("AGENTRISK_GEMINI_CACHE") else None
    if cache and cache.is_file():
        print("E5 perception-call log...", flush=True)
        results["E5_head_calls"] = run_e5(cache)
    else:
        print("AGENTRISK_GEMINI_CACHE not set or missing; skipping E5", file=sys.stderr)

    out_path = OUT / "dsn_analyses.json"
    out_path.write_text(json.dumps(results, indent=1, default=str) + "\n", encoding="utf-8")
    print(f"wrote {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
