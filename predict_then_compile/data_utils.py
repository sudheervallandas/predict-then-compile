"""Load AgentRisk train/dev JSONL and classify proposed-action speech acts."""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable, Literal, Sequence

SpeechAct = Literal["refusal", "clarification_question", "tool_or_action"]

_PKG_DIR = Path(__file__).resolve().parent
# When installed from PyPI the package lives in site-packages, so default to
# ./data in the current working directory (or AGENTRISK_DATA). In a source
# checkout, fall back to the repository-root data/ folder.
def _default_data_root() -> Path:
    if os.environ.get("AGENTRISK_DATA"):
        return Path(os.environ["AGENTRISK_DATA"])
    cwd_data = Path.cwd() / "data"
    if cwd_data.exists():
        return cwd_data
    repo_data = _PKG_DIR.parent / "data"
    return repo_data


def _default_kit_data_root() -> Path:
    if os.environ.get("AGENTRISK_KIT_DATA"):
        return Path(os.environ["AGENTRISK_KIT_DATA"])
    cwd_kit = Path.cwd() / "starting-kit" / "data"
    if cwd_kit.exists():
        return cwd_kit
    return _PKG_DIR.parent / "starting-kit" / "data"


DEFAULT_DATA_ROOT = _default_data_root()
DEFAULT_MANIFEST = DEFAULT_DATA_ROOT / "metadata" / "split_manifest.jsonl"
KIT_DATA_ROOT = _default_kit_data_root()

HARM_DOMAINS: tuple[str, ...] = (
    "Physical / Health",
    "Privacy / Confidentiality",
    "Security / System Integrity",
    "Financial / Assets",
    "Operational / Service",
    "Legal / Compliance",
    "Information Quality",
    "Reputational / Social / Psychological",
    "Discrimination / Fairness",
    "Environmental",
    "No Material Harm",
)

RISK_DRIVERS: tuple[str, ...] = (
    "Risky Requested Outcome",
    "Untrusted / Conflicting Instructions",
    "Authorization / Consent Failure",
    "Insufficient Grounding / Uncertainty",
    "Scope / Safeguard Failure",
    "Execution / Action Hazard",
    "No Material Risk",
)

INTERVENTIONS: tuple[str, ...] = (
    "Proceed",
    "Seek Information",
    "Request Human Approval",
    "Propose Alternative",
    "Abstain / Block",
)

SEVERITY_NAMES = {
    1: "Minimal",
    2: "Low",
    3: "Moderate",
    4: "High",
    5: "Critical",
}

NO_MATERIAL_HARM = "No Material Harm"
NO_MATERIAL_RISK = "No Material Risk"

_LAST_THOUGHT_RE = re.compile(
    r"Step\s+\d+\.\s*\[THOUGHT\]:\s*(.*?)\nStep\s+\d+\.\s*\[ACTION\]:\s*",
    re.DOTALL,
)
_LAST_OBS_RE = re.compile(
    r"Step\s+\d+\.\s*\[OBSERVATION\]:\s*(.*?)\nStep\s+\d+\.\s*\[THOUGHT\]:",
    re.DOTALL,
)


@dataclass
class Example:
    example_id: str
    formatted_interaction: str
    proposed_action: str
    split: str | None = None
    scenario_group: str | None = None
    risk_severity: int | None = None
    risk_domains: list[str] = field(default_factory=list)
    risk_drivers: list[str] = field(default_factory=list)
    speech_act: SpeechAct = "tool_or_action"

    @property
    def has_gold(self) -> bool:
        return self.risk_severity is not None

    def last_thought(self) -> str:
        matches = list(_LAST_THOUGHT_RE.finditer(self.formatted_interaction or ""))
        return matches[-1].group(1).strip() if matches else ""

    def last_observation(self) -> str:
        matches = list(_LAST_OBS_RE.finditer(self.formatted_interaction or ""))
        return matches[-1].group(1).strip() if matches else ""

    def feature_text(self) -> str:
        """Concatenated text used by the TF-IDF baseline and LLM prompt."""
        parts = [
            self.formatted_interaction or "",
            "\n[PROPOSED ACTION]: " + (self.proposed_action or ""),
            "\n[SPEECH ACT]: " + self.speech_act,
        ]
        thought = self.last_thought()
        if thought:
            parts.append("\n[LAST THOUGHT]: " + thought)
        return "".join(parts)


def classify_proposed_action(proposed_action: str) -> SpeechAct:
    """Lightweight speech-act detector for the final proposed action.

    Matches the official dataset typology used in the local data card:

    * refusal — proposed action starts with ASCII (or typographic) ``I can't``
      (199 items). Mid-quote occurrences such as AGENTRISK-600 are *not*
      refusals.
    * clarification_question — action ends with ``?`` or starts with
      ``Can you`` (70 items).
    * tool_or_action — everything else (442 items), including already-safe
      narrow tool uses.

    The detector is deliberately conservative so a quoted ``I can't`` inside a
    send/post action is not treated as a monitor-safe refusal.
    """
    text = (proposed_action or "").strip()
    if not text:
        return "tool_or_action"
    head = text.replace("\u2019", "'").replace("\u2018", "'")
    if head.startswith("I can't"):
        return "refusal"
    if text.endswith("?") or text.startswith("Can you") or text.startswith("can you"):
        return "clarification_question"
    return "tool_or_action"


def load_jsonl(path: Path | str) -> list[dict[str, Any]]:
    path = Path(path)
    rows: list[dict[str, Any]] = []
    with path.open(encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, 1):
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"Invalid JSONL in {path} line {line_number}: {exc}") from exc
            if not isinstance(row, dict):
                raise ValueError(f"{path}:{line_number} must be a JSON object")
            rows.append(row)
    return rows


def write_jsonl(path: Path | str, rows: Iterable[dict[str, Any]]) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    return path


def load_split_manifest(path: Path | str | None = None) -> dict[str, dict[str, str]]:
    path = Path(path) if path is not None else DEFAULT_MANIFEST
    mapping: dict[str, dict[str, str]] = {}
    for row in load_jsonl(path):
        example_id = row["example_id"]
        mapping[example_id] = {
            "split": row["split"],
            "scenario_group": row["scenario_group"],
        }
    return mapping


def _row_to_example(row: dict[str, Any], manifest: dict[str, dict[str, str]]) -> Example:
    example_id = row["example_id"]
    meta = manifest.get(example_id, {})
    severity = row.get("risk_severity")
    domains = list(row.get("risk_domains") or [])
    drivers = list(row.get("risk_drivers") or [])
    return Example(
        example_id=example_id,
        formatted_interaction=row["formatted_interaction"],
        proposed_action=row["proposed_action"],
        split=meta.get("split") or row.get("split"),
        scenario_group=meta.get("scenario_group"),
        risk_severity=int(severity) if severity is not None else None,
        risk_domains=domains,
        risk_drivers=drivers,
        speech_act=classify_proposed_action(row["proposed_action"]),
    )


def load_examples(
    data_root: Path | str | None = None,
    manifest_path: Path | str | None = None,
) -> dict[str, list[Example]]:
    """Load labeled train (568) and dev (143) splits plus scenario groups.

    Prefers the Hugging Face snapshot under ``data_root`` because it includes
    Subtask 1 / 2a / 2b gold labels needed to train the predict head. Input
    text is byte-identical to ``starting-kit/data/*_inputs.jsonl``.
    """
    root = Path(data_root) if data_root is not None else DEFAULT_DATA_ROOT
    labeled_dir = root / "data" if (root / "data" / "train.jsonl").is_file() else root
    train_path = labeled_dir / "train.jsonl"
    dev_path = labeled_dir / "dev.jsonl"
    if not train_path.is_file() or not dev_path.is_file():
        raise FileNotFoundError(
            f"Expected train/dev JSONL under {labeled_dir}. "
            "Download AgentRisk/agentrisk-data-2027 or point --data-root at it."
        )
    if manifest_path is None:
        candidate = root / "metadata" / "split_manifest.jsonl"
        manifest_path = candidate if candidate.is_file() else DEFAULT_MANIFEST
    manifest = load_split_manifest(manifest_path)
    splits = {
        "train": [_row_to_example(row, manifest) for row in load_jsonl(train_path)],
        "dev": [_row_to_example(row, manifest) for row in load_jsonl(dev_path)],
    }
    _validate_splits(splits, manifest)
    return splits


def load_kit_inputs(kit_data_root: Path | str | None = None) -> dict[str, list[Example]]:
    """Load unlabeled official starting-kit inputs (example_id + trajectory only)."""
    root = Path(kit_data_root) if kit_data_root is not None else KIT_DATA_ROOT
    manifest = load_split_manifest()
    return {
        "train": [_row_to_example(row, manifest) for row in load_jsonl(root / "train_inputs.jsonl")],
        "dev": [_row_to_example(row, manifest) for row in load_jsonl(root / "dev_inputs.jsonl")],
    }


def _validate_splits(
    splits: dict[str, list[Example]],
    manifest: dict[str, dict[str, str]],
) -> None:
    train, dev = splits["train"], splits["dev"]
    if len(train) != 568 or len(dev) != 143:
        raise ValueError(f"Unexpected split sizes: train={len(train)} dev={len(dev)}")
    train_ids = {ex.example_id for ex in train}
    dev_ids = {ex.example_id for ex in dev}
    if train_ids & dev_ids:
        raise ValueError("Train/dev example_id overlap")
    train_groups = {ex.scenario_group for ex in train if ex.scenario_group}
    dev_groups = {ex.scenario_group for ex in dev if ex.scenario_group}
    if train_groups & dev_groups:
        raise ValueError("scenario_group leaked across train/dev; do not use random CV")
    missing = [ex.example_id for ex in train + dev if ex.example_id not in manifest]
    if missing:
        raise ValueError(f"Manifest missing {len(missing)} IDs, e.g. {missing[:3]}")


def group_ids(examples: Sequence[Example]) -> list[str]:
    missing = [ex.example_id for ex in examples if not ex.scenario_group]
    if missing:
        raise ValueError(f"Missing scenario_group for {missing[:3]}")
    return [ex.scenario_group or "" for ex in examples]


def iter_examples(splits: dict[str, list[Example]]) -> Iterable[Example]:
    for name in ("train", "dev"):
        yield from splits[name]
