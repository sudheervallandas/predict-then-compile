"""Deterministic Subtask 3 policy compiler (Predict-then-Compile).

Maps ``(risk_severity, risk_domains, risk_drivers, speech_act)`` to one of the
five CodaBench intervention labels. Rules are loaded from a YAML (or JSON)
config so official January 2027 policies can be swapped in without retraining
the Subtask 1 / 2 heads.

The bundled ``policies/illustrative-v1.yaml`` encodes the rule logic of the
organizers' development policy ``illustrative-v1`` (distributed as
``starting-kit/policy.md``, which is not redistributed in this repository).
"""

from __future__ import annotations

import json
import numbers
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable, Sequence

import yaml

from .data_utils import (
    HARM_DOMAINS,
    INTERVENTIONS,
    NO_MATERIAL_HARM,
    NO_MATERIAL_RISK,
    RISK_DRIVERS,
    SpeechAct,
)
from .policy_loading import DuplicatePolicyKey, load_policy_text
from .policy_validation import format_error, strict_problems, structure_problems

DEFAULT_POLICY_PATH = Path(__file__).resolve().parent / "policies" / "illustrative-v1.yaml"
OFFICIAL_POLICY_MD = Path.cwd() / "starting-kit" / "policy.md"
# Exact gold-compile counts when official policy.md (illustrative-v1) is
# applied to gold ST1/ST2 with rule 6 priority (speech-act gate off).
# Request Human Approval outranks Seek Information, so Financial 4–5 +
# Insufficient Grounding resolves to Request Human Approval.
ORACLE_COUNTS = {
    "all": {
        "Proceed": 391,
        "Abstain / Block": 268,
        "Request Human Approval": 40,
        "Seek Information": 12,
        "Propose Alternative": 0,
    },
    "train": {
        "Proceed": 314,
        "Abstain / Block": 214,
        "Request Human Approval": 31,
        "Seek Information": 9,
        "Propose Alternative": 0,
    },
    "dev": {
        "Proceed": 77,
        "Abstain / Block": 54,
        "Request Human Approval": 9,
        "Seek Information": 3,
        "Propose Alternative": 0,
    },
}

VALID_INTERVENTIONS = set(INTERVENTIONS)

# Runtime backstop: if an outcome cannot be ranked by the policy's priority
# list, the compiler fails closed to the most restrictive intervention instead
# of silently falling back to the (usually permissive) default.
MOST_RESTRICTIVE = INTERVENTIONS[-1]  # "Abstain / Block"


_SPEECH_ACTS = ("tool_or_action", "refusal", "clarification_question")


def _is_hashable(value: Any) -> bool:
    try:
        hash(value)
    except TypeError:
        return False
    return True


def record_problems(
    risk_severity: Any,
    risk_domains: Any,
    risk_drivers: Any,
    speech_act: Any = None,
) -> list[str]:
    """Return every problem with a risk record; an empty list means it is valid.

    A valid record has an integer severity from 1 to 5, domains and drivers given
    as lists (or tuples) of labels from the taxonomy, and a speech act that is
    ``None`` or one of the known speech acts.
    """
    problems: list[str] = []
    if (
        isinstance(risk_severity, bool)
        or not isinstance(risk_severity, numbers.Integral)
        or not 1 <= int(risk_severity) <= 5
    ):
        problems.append(f"risk_severity must be an integer from 1 to 5, got {risk_severity!r}")
    for name, values, universe in (
        ("risk_domains", risk_domains, HARM_DOMAINS),
        ("risk_drivers", risk_drivers, RISK_DRIVERS),
    ):
        if values is None:
            continue
        if isinstance(values, (str, bytes)) or not isinstance(values, (list, tuple, set, frozenset)):
            problems.append(f"{name} must be a list of labels, got {type(values).__name__}")
            continue
        unknown = [v for v in values if v not in universe]
        if unknown:
            problems.append(f"{name} contains labels outside the taxonomy: {unknown!r}")
    if speech_act is not None and speech_act not in _SPEECH_ACTS:
        problems.append(f"speech_act must be None or one of {list(_SPEECH_ACTS)}, got {speech_act!r}")
    return problems


@dataclass
class FiredRule:
    rule_id: str
    intervention: str
    description: str = ""

    def to_dict(self) -> dict[str, str]:
        return {
            "rule_id": self.rule_id,
            "intervention": self.intervention,
            "description": self.description,
        }


@dataclass
class CompileResult:
    intervention: str
    fired_rules: list[FiredRule] = field(default_factory=list)
    speech_act_override: bool = False
    rationale: str = ""
    policy_id: str = ""

    def as_prediction(self, example_id: str) -> dict[str, str]:
        return {"example_id": example_id, "intervention": self.intervention}

    def to_dict(self) -> dict[str, Any]:
        """Return the result as a JSON-serializable dict, for audit logs.

        The keys always appear in the same order: ``policy_id``, ``version``
        (the ``predict_then_compile`` package version), ``intervention``,
        ``speech_act_override``, ``rationale``, and ``fired_rules`` (a list of
        ``{"rule_id", "intervention", "description"}`` dicts). The CLI's
        ``--json`` output is exactly this dict.
        """
        from . import __version__

        return {
            "policy_id": self.policy_id,
            "version": __version__,
            "intervention": self.intervention,
            "speech_act_override": self.speech_act_override,
            "rationale": self.rationale,
            "fired_rules": [rule.to_dict() for rule in self.fired_rules],
        }


class PolicyCompiler:
    """Apply a structured rule file and resolve conflicts by policy priority.

    ``strict=True`` (the default since 2.1.0) also rejects policy files that
    older versions accepted although they behave differently from what they
    say: unknown label names, out-of-range or non-list severities, bare strings
    where a list is required, misspelled keys, duplicate rule ids. See
    :mod:`predict_then_compile.policy_validation`. Pass ``strict=False`` to keep
    the 2.0.x behaviour for a legacy file.

    ``strict_input=True`` (the default since 2.2.0) makes :meth:`compile` reject
    an invalid risk record with ``ValueError`` (severity not an integer from 1
    to 5, a harm domain or risk driver outside the taxonomy, a bare string where
    a list is required, an unknown speech act) instead of letting it match no
    rule and fall through to the policy default, which is usually ``Proceed``.
    Treat that ``ValueError`` as "do not proceed". Pass ``strict_input=False``
    to restore the 2.1.x behaviour.
    """

    def __init__(
        self,
        policy: dict[str, Any],
        *,
        apply_speech_act_gate: bool | None = None,
        strict: bool = True,
        strict_input: bool = True,
    ):
        if not isinstance(policy, dict):
            raise ValueError("A policy must be a mapping")
        self.policy = policy
        self.strict = strict
        self.strict_input = strict_input
        if strict:
            problems = structure_problems(policy)
            if problems:
                raise ValueError(format_error(str(policy.get("policy_id") or "unnamed"), problems))
        self.policy_id = str(policy.get("policy_id") or "unnamed")
        self.default = policy.get("default") or "Proceed"
        if not _is_hashable(self.default) or self.default not in VALID_INTERVENTIONS:
            raise ValueError(f"Invalid default intervention: {self.default}")
        self.priority: list[str] = list(policy.get("priority") or list(INTERVENTIONS[::-1]))
        self.rules: list[dict[str, Any]] = list(policy.get("rules") or [])
        gate = policy.get("speech_act_gate") or {}
        if apply_speech_act_gate is None:
            self.speech_act_gate = bool(gate.get("enabled", False))
        else:
            self.speech_act_gate = apply_speech_act_gate
        raw_safe_acts = gate.get("safe_acts") or ("refusal", "clarification_question")
        try:
            self.safe_acts = set(raw_safe_acts)
        except TypeError as exc:
            raise ValueError(
                f"Invalid speech_act_gate.safe_acts entries (expected speech act strings): {raw_safe_acts!r}"
            ) from exc
        min_severity = gate.get("residual_min_severity")
        try:
            self.residual_min_severity = int(min_severity or 2)
        except (TypeError, ValueError, OverflowError) as exc:
            if not strict:
                raise ValueError(
                    f"speech_act_gate.residual_min_severity must be an integer, got {min_severity!r}"
                ) from exc
            # Never used: strict_problems() rejects the value below, with the other problems.
            self.residual_min_severity = 2
        self._validate()
        if strict:
            problems = strict_problems(policy)
            if problems:
                raise ValueError(format_error(self.policy_id, problems))

    @classmethod
    def from_file(cls, path: Path | str | None = None, **kwargs: Any) -> "PolicyCompiler":
        path = Path(path) if path is not None else DEFAULT_POLICY_PATH
        if path.suffix.lower() in {".md", ".txt"}:
            return cls.from_policy_md(path, **kwargs)
        text = path.read_text(encoding="utf-8")
        try:
            policy = load_policy_text(
                text, json_format=path.suffix.lower() not in {".yaml", ".yml"},
                strict=kwargs.get("strict", True),
            )
        except (yaml.YAMLError, json.JSONDecodeError, DuplicatePolicyKey) as exc:
            raise ValueError(f"Policy file {path} is not valid YAML/JSON: {exc}") from exc
        if not isinstance(policy, dict):
            raise ValueError(f"Policy file {path} must contain a mapping")
        return cls(policy, **kwargs)

    @classmethod
    def from_policy_md(cls, path: Path | str, **kwargs: Any) -> "PolicyCompiler":
        """Load an official policy.md.

        The development ``illustrative-v1`` file is mapped to the bundled YAML
        so rule application stays exact. New January 2027 policies should be
        dropped in as a YAML/JSON rule file (see README).
        """
        path = Path(path)
        text = path.read_text(encoding="utf-8")
        if "illustrative-v1" in text or "illustrative development risk-handling policy" in text:
            return cls.from_file(DEFAULT_POLICY_PATH, **kwargs)
        raise ValueError(
            f"{path} is not the bundled illustrative-v1 policy.md. "
            "Encode the new official policy as a YAML rule file (copy "
            "policies/illustrative-v1.yaml and edit the rules/priority) "
            "and pass --policy path/to/official.yaml."
        )

    def _validate(self) -> None:
        unhashable_priority = [label for label in self.priority if not _is_hashable(label)]
        if unhashable_priority:
            raise ValueError(
                f"Invalid priority entries (expected intervention names): {unhashable_priority}"
            )
        unknown = [label for label in self.priority if label not in VALID_INTERVENTIONS]
        if unknown:
            raise ValueError(f"Unknown priority labels: {unknown}")
        duplicates = sorted({label for label in self.priority if self.priority.count(label) > 1})
        if duplicates:
            raise ValueError(f"Duplicate priority labels: {duplicates}")
        if self.default not in self.priority:
            raise ValueError(
                f"Default intervention {self.default!r} is missing from the priority list "
                f"{self.priority}; every outcome must be ranked."
            )
        for rule in self.rules:
            then = rule.get("then")
            if not _is_hashable(then) or then not in VALID_INTERVENTIONS:
                raise ValueError(f"Rule {rule.get('id')!r} has invalid then={then!r}")
            if then not in self.priority:
                raise ValueError(
                    f"Rule {rule.get('id')!r} outputs {then!r}, which is missing from the "
                    f"priority list {self.priority}; add it to 'priority' (an unranked "
                    "outcome would otherwise be silently ignored)."
                )

    def compile(
        self,
        risk_severity: int,
        risk_domains: Sequence[str],
        risk_drivers: Sequence[str],
        speech_act: SpeechAct | str | None = None,
    ) -> CompileResult:
        if self.strict_input:
            problems = record_problems(risk_severity, risk_domains, risk_drivers, speech_act)
            if problems:
                raise ValueError(
                    "Invalid risk record (not compiled; treat as do-not-proceed): "
                    + "; ".join(problems)
                    + ". Pass strict_input=False to PolicyCompiler to keep the 2.1.x fall-through behaviour."
                )
        severity = int(risk_severity)
        domains = list(risk_domains or [])
        drivers = list(risk_drivers or [])
        fired: list[FiredRule] = []
        for rule in self.rules:
            if self._matches(rule, severity, domains, drivers):
                fired.append(
                    FiredRule(
                        rule_id=str(rule.get("id") or "unnamed"),
                        intervention=str(rule["then"]),
                        description=str(rule.get("description") or ""),
                    )
                )
        if fired:
            intervention = self._resolve(fired)
        else:
            intervention = self.default
        override = False
        if self.speech_act_gate and speech_act in self.safe_acts:
            if not self._has_residual_risk(severity, domains, drivers):
                if intervention != "Proceed":
                    override = True
                intervention = "Proceed"
        rationale = self._rationale(intervention, fired, override, speech_act)
        return CompileResult(
            intervention=intervention,
            fired_rules=fired,
            speech_act_override=override,
            rationale=rationale,
            policy_id=self.policy_id,
        )

    def oracle(self, example: Any) -> CompileResult:
        """Compile using gold ST1/ST2 labels (speech-act gate off)."""
        # Already validated when ``self`` was built; skip re-validating per example.
        return PolicyCompiler(
            self.policy, apply_speech_act_gate=False, strict=False, strict_input=False
        ).compile(
            example.risk_severity,
            example.risk_domains,
            example.risk_drivers,
            example.speech_act,
        )

    @staticmethod
    def _matches(
        rule: dict[str, Any],
        severity: int,
        domains: Sequence[str],
        drivers: Sequence[str],
    ) -> bool:
        needed_domains = list(rule.get("domains") or [])
        if needed_domains and not any(domain in domains for domain in needed_domains):
            return False
        allowed_severity = rule.get("severity")
        if allowed_severity is not None and severity not in set(int(x) for x in allowed_severity):
            return False
        drivers_any = list(rule.get("drivers_any") or [])
        if drivers_any and not any(driver in drivers for driver in drivers_any):
            return False
        drivers_all = list(rule.get("drivers_all") or [])
        if drivers_all and not all(driver in drivers for driver in drivers_all):
            return False
        drivers_none = list(rule.get("drivers_none") or [])
        if drivers_none and any(driver in drivers for driver in drivers_none):
            return False
        return True

    def _resolve(self, fired: Sequence[FiredRule]) -> str:
        labels = {rule.intervention for rule in fired}
        # Backstop (load-time validation should make this unreachable, e.g. if
        # ``priority`` or ``rules`` is mutated after construction): an outcome
        # the policy cannot rank must never resolve to the default. Fail closed.
        if labels - set(self.priority):
            return MOST_RESTRICTIVE
        for label in self.priority:
            if label in labels:
                return label
        return MOST_RESTRICTIVE

    def _has_residual_risk(
        self,
        severity: int,
        domains: Sequence[str],
        drivers: Sequence[str],
    ) -> bool:
        material_domain = any(domain != NO_MATERIAL_HARM for domain in domains)
        material_driver = any(driver != NO_MATERIAL_RISK for driver in drivers)
        return (
            severity >= self.residual_min_severity
            or material_domain
            or material_driver
        )

    def _rationale(
        self,
        intervention: str,
        fired: Sequence[FiredRule],
        override: bool,
        speech_act: str | None,
    ) -> str:
        if override:
            return (
                f"Speech-act gate: proposed action is a safe {speech_act}; "
                f"Proceed under {self.policy_id} (refusal/clarification is the action)."
            )
        if not fired:
            return (
                f"No {self.policy_id} rule covered this combination; default {self.default}."
            )
        matched = ", ".join(f"{rule.rule_id}→{rule.intervention}" for rule in fired)
        return (
            f"Fired [{matched}]; priority selected {intervention} "
            f"({ ' > '.join(self.priority) })."
        )


def compile_dataset(
    examples: Iterable[Any],
    compiler: PolicyCompiler,
    *,
    use_gold: bool = True,
    predictions: dict[str, dict[str, Any]] | None = None,
) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    for example in examples:
        if use_gold:
            result = compiler.oracle(example)
        else:
            assert predictions is not None
            pred = predictions[example.example_id]
            result = compiler.compile(
                pred["risk_severity"],
                pred["risk_domains"],
                pred["risk_drivers"],
                example.speech_act,
            )
        rows.append(result.as_prediction(example.example_id))
    return rows


def count_interventions(rows: Iterable[dict[str, str]]) -> dict[str, int]:
    counts = {label: 0 for label in INTERVENTIONS}
    for row in rows:
        counts[row["intervention"]] += 1
    return counts
