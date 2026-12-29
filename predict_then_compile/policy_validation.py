"""Strict validation of policy files (fail closed).

``PolicyCompiler`` has always rejected a few structural mistakes at load time
(an unranked outcome, a duplicate priority label, an unknown outcome label).
Strict validation, added in 2.1.0, also rejects mistakes that older versions
accepted silently even though they make a policy behave differently from what
its author wrote:

* a label name that is not in the taxonomy (``"Financial/Assets"``), which makes
  the rule inert, so the records it was meant to catch fall to the default;
* a severity level outside 1-5, an empty severity list, or severity written as
  something other than a list of integers (``"4-5"``), which makes the rule inert
  or crashes later;
* a condition written as a bare string instead of a list, which is read as a
  list of characters and never matches;
* a misspelled key at the top level (``priorty``) or in a rule (``serverity``),
  which silently drops the setting: the stated priority is replaced by the
  built-in order, or a rule loses its severity condition and fires at every level;
* duplicate rule ids, which make audit trails ambiguous;
* unknown speech acts in the speech-act gate;
* a ``residual_min_severity`` that is not an integer from 1 to 5, which crashes
  or silently changes when the speech-act gate lets a refusal through.

Every problem is collected and reported together in one ``ValueError``.
"""

from __future__ import annotations

from typing import Any

from .data_utils import HARM_DOMAINS, INTERVENTIONS, RISK_DRIVERS

ALLOWED_TOP_LEVEL_KEYS = frozenset(
    {
        "policy_id",
        "provenance",
        "source",
        "description",
        "version",
        "default",
        "priority",
        "speech_act_gate",
        "rules",
    }
)
ALLOWED_RULE_KEYS = frozenset(
    {"id", "description", "domains", "severity", "drivers_any", "drivers_all", "drivers_none", "then"}
)
ALLOWED_GATE_KEYS = frozenset({"enabled", "safe_acts", "residual_min_severity"})
SPEECH_ACTS = frozenset({"tool_or_action", "refusal", "clarification_question"})
SEVERITIES = (1, 2, 3, 4, 5)

_LABEL_FIELDS = (
    ("domains", HARM_DOMAINS, "harm domain"),
    ("drivers_any", RISK_DRIVERS, "risk driver"),
    ("drivers_all", RISK_DRIVERS, "risk driver"),
    ("drivers_none", RISK_DRIVERS, "risk driver"),
)


def structure_problems(policy: dict[str, Any]) -> list[str]:
    """Container-type problems that must be reported before anything is read."""
    problems: list[str] = []
    if "priority" in policy and policy["priority"] is not None and not isinstance(policy["priority"], list):
        problems.append("'priority' must be a list of intervention names")
    rules = policy.get("rules")
    if rules is not None and not isinstance(rules, list):
        problems.append("'rules' must be a list of rule mappings")
    elif isinstance(rules, list):
        for index, rule in enumerate(rules):
            if not isinstance(rule, dict):
                problems.append(f"rule #{index + 1} is not a mapping")
    gate = policy.get("speech_act_gate")
    if gate is not None and not isinstance(gate, dict):
        problems.append("'speech_act_gate' must be a mapping")
    return problems


def strict_problems(policy: dict[str, Any]) -> list[str]:
    """Problems accepted by the basic load-time checks but unsafe to run."""
    problems: list[str] = []
    for key in policy:
        if key not in ALLOWED_TOP_LEVEL_KEYS:
            problems.append(
                f"unknown top-level key {key!r} (misspelled? known keys: "
                f"{', '.join(sorted(ALLOWED_TOP_LEVEL_KEYS))})"
            )
    gate = policy.get("speech_act_gate") or {}
    if isinstance(gate, dict):
        for key in gate:
            if key not in ALLOWED_GATE_KEYS:
                problems.append(f"unknown speech_act_gate key {key!r}")
        enabled = gate.get("enabled")
        if enabled is not None and not isinstance(enabled, bool):
            problems.append(
                f"speech_act_gate.enabled must be a boolean, got {enabled!r}"
            )
        safe_acts = gate.get("safe_acts")
        if safe_acts is not None and not isinstance(safe_acts, list):
            problems.append("speech_act_gate.safe_acts must be a list")
        elif safe_acts == []:
            problems.append(
                "speech_act_gate.safe_acts must not be empty; omit it to use the default acts "
                "or disable the gate"
            )
        else:
            for act in safe_acts or []:
                if act not in SPEECH_ACTS:
                    problems.append(f"unknown speech act {act!r} in speech_act_gate.safe_acts")
        min_severity = gate.get("residual_min_severity")
        if min_severity is not None and (
            not isinstance(min_severity, int) or isinstance(min_severity, bool) or min_severity not in SEVERITIES
        ):
            problems.append(
                f"speech_act_gate.residual_min_severity must be an integer from 1 to 5, got {min_severity!r}"
            )
    seen_ids: set[Any] = set()
    for index, rule in enumerate(policy.get("rules") or []):
        if not isinstance(rule, dict):
            continue
        rid = rule.get("id")
        name = f"rule {rid!r}" if isinstance(rid, str) else f"rule #{index + 1}"
        if rid is not None and not isinstance(rid, str):
            problems.append(
                f"{name}: 'id' must be a string, got {type(rid).__name__} {rid!r}"
            )
        elif rid is not None:
            if rid in seen_ids:
                problems.append(f"duplicate rule id {rid!r}")
            seen_ids.add(rid)
        for key in rule:
            if key not in ALLOWED_RULE_KEYS:
                problems.append(
                    f"{name}: unknown key {key!r} (misspelled? known keys: "
                    f"{', '.join(sorted(ALLOWED_RULE_KEYS))})"
                )
        for field, vocabulary, kind in _LABEL_FIELDS:
            if field not in rule:
                continue
            value = rule[field]
            if not isinstance(value, list):
                problems.append(f"{name}: '{field}' must be a list, got {type(value).__name__}")
                continue
            for label in value:
                if label not in vocabulary:
                    problems.append(f"{name}: unknown {kind} {label!r} in '{field}'")
        if "severity" in rule:
            severity = rule["severity"]
            if not isinstance(severity, list) or not all(
                isinstance(s, int) and not isinstance(s, bool) for s in severity
            ):
                problems.append(f"{name}: 'severity' must be a list of integers 1-5")
            elif not severity:
                problems.append(
                    f"{name}: 'severity' must not be empty (matches nothing; "
                    "omit 'severity' to match every level)"
                )
            else:
                for s in severity:
                    if s not in SEVERITIES:
                        problems.append(f"{name}: severity level {s} is outside 1-5")
    return problems


def format_error(policy_id: str, problems: list[str]) -> str:
    bullets = "\n".join(f"  - {p}" for p in problems)
    noun = "problem" if len(problems) == 1 else "problems"
    return (
        f"Policy {policy_id!r} failed strict validation ({len(problems)} {noun}):\n{bullets}\n"
        "Fix the policy file. To load it anyway, pass strict=False "
        "(or --no-strict on the command line); unsafe rules may then be inert."
    )
