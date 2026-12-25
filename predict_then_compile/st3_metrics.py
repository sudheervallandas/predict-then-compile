"""Local Subtask 3 scorer matching the official AgentRisk starting-kit definition.

Macro-F1 is the unweighted mean of per-class F1 over the classes present in the
gold reference. Used when the official CodaBench starting kit is not installed.
Place the starting kit under ``starting-kit/`` (or set AGENTRISK_STARTING_KIT)
to score with the organizers' script instead.
"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from typing import Any

from .data_utils import INTERVENTIONS

LABELS = list(INTERVENTIONS)


def read_rows(text: str) -> dict[str, dict[str, Any]]:
    """Parse JSONL rows without silently discarding repeated example IDs."""
    rows: dict[str, dict[str, Any]] = {}
    for line_number, line in enumerate(text.splitlines(), 1):
        line = line.strip()
        if not line:
            continue
        row = json.loads(line)
        example_id = row["example_id"]
        if example_id in rows:
            raise ValueError(f"Duplicate example_id {example_id!r} at line {line_number}")
        rows[example_id] = row
    return rows


def read_jsonl(path: str | Path) -> dict[str, dict[str, Any]]:
    return read_rows(Path(path).read_text(encoding="utf-8-sig"))


def score_rows(gold: dict[str, dict[str, Any]], predictions: dict[str, dict[str, Any]]):
    if not gold:
        raise ValueError("Reference data must not be empty")
    missing = set(gold) - set(predictions)
    extra = set(predictions) - set(gold)
    if missing or extra:
        raise ValueError(f"ID mismatch: {len(missing)} missing, {len(extra)} unexpected IDs")
    scored_labels = sorted({row["intervention"] for row in gold.values()})
    actual = Counter(row["intervention"] for row in gold.values())
    predicted = Counter(row["intervention"] for row in predictions.values())
    correct: Counter[str] = Counter()
    confusion = {label: {other: 0 for other in LABELS} for label in LABELS}
    for identifier, row in gold.items():
        target = row["intervention"]
        answer = predictions[identifier]["intervention"]
        if target in confusion and answer in confusion[target]:
            confusion[target][answer] += 1
        if answer == target:
            correct[target] += 1
    per_class = {}
    for label in LABELS:
        tp = correct[label]
        per_class[label] = {
            "precision": tp / predicted[label] if predicted[label] else 0.0,
            "recall": tp / actual[label] if actual[label] else 0.0,
            "f1": 2 * tp / (actual[label] + predicted[label]) if actual[label] + predicted[label] else 0.0,
            "support": actual[label],
            "included_in_macro": label in scored_labels,
        }
    macro = sum(per_class[label]["f1"] for label in scored_labels) / len(scored_labels)
    accuracy = sum(correct.values()) / len(gold)
    return {"task3_macro_f1": macro}, {
        "n_examples": len(gold),
        "n_scored_classes": len(scored_labels),
        "scored_labels": scored_labels,
        "valid_prediction_labels": list(LABELS),
        "macro_f1": macro,
        "accuracy": accuracy,
        "per_class": per_class,
        "confusion_matrix_gold_rows_predicted_columns": confusion,
    }
