"""Strict validation of policy files (fail closed).

``PolicyCompiler`` has always rejected a few structural mistakes at load time
(an unranked outcome, a duplicate priority label, an unknown outcome label).
Strict validation, added in 2.1.0, also rejects mistakes that older versions
accepted silently even though they make a policy behave differently from what
its author wrote:

* a label name that is not in the taxonomy (``"Financial/Assets"``), which makes
  the rule inert, so the records it was meant to catch fall to the default;
* a severity level outside 1-5, or severity written as something other than a
  list of integers (``"4-5"``), which makes the rule inert or crashes later;
* a condition written as a bare string instead of a list, which is read as a
  list of characters and never matches;
* a misspelled key at the top level (``priorty``) or in a rule (``serverity``),
  which silently drops the setting: the stated priority is replaced by the
  built-in order, or a rule loses its severity condition and fires at every level;
* a key written twice in the same mapping, where YAML and JSON parsers silently keep
  only the last value;
* duplicate rule ids, which make audit trails ambiguous;
* unknown speech acts in the speech-act gate;
* a ``residual_min_severity`` that is not an integer from 1 to 5, which crashes
  or silently changes when the speech-act gate lets a refusal through.

Every problem is collected and reported together in one ``ValueError``. Repeated keys
are reported first, on their own, because the other checks only see the last value.
"""

from __future__ import annotations

import json
from typing import Any

import yaml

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


def yaml_repeated_keys(text: str) -> list[str]:
    """Keys written more than once in one mapping of a YAML text that already parses.

    This looks at the parsed nodes, before ``<<`` merges are applied, so a key that
    overrides a merged one is not reported.
    """
    problems: list[str] = []
    seen_nodes: set[int] = set()

    def walk(node: Any, where: str) -> None:
        if id(node) in seen_nodes:  # an alias to a node that was already checked
            return
        seen_nodes.add(id(node))
        if isinstance(node, yaml.SequenceNode):
            for index, item in enumerate(node.value):
                walk(item, _item_name(where, index))
        elif isinstance(node, yaml.MappingNode):
            lines: dict[Any, list[int]] = {}
            for key_node, value_node in node.value:
                key = key_node.value
                if isinstance(key_node, yaml.ScalarNode):
                    if key_node.tag not in ("tag:yaml.org,2002:merge", "tag:yaml.org,2002:value"):
                        key = loader.construct_object(key_node)
                    lines.setdefault(key, []).append(key_node.start_mark.line + 1)
                walk(value_node, _key_name(where, key))
            for key, found in lines.items():
                if len(found) > 1:
                    problems.append(f"{_repeated(key, where)} (lines {', '.join(map(str, found))})")

    loader = yaml.SafeLoader(text)
    try:
        walk(loader.get_single_node(), "")
    finally:
        loader.dispose()
    return problems


def json_repeated_keys(text: str) -> list[str]:
    """Keys written more than once in one object of a JSON text that already parses."""
    problems: list[str] = []

    class Pairs(list):
        """The (key, value) pairs of one JSON object, repeats included."""

    def walk(value: Any, where: str) -> None:
        if isinstance(value, Pairs):
            counts: dict[str, int] = {}
            for key, item in value:
                counts[key] = counts.get(key, 0) + 1
                walk(item, _key_name(where, key))
            problems.extend(_repeated(key, where) for key, count in counts.items() if count > 1)
        elif isinstance(value, list):
            for index, item in enumerate(value):
                walk(item, _item_name(where, index))

    walk(json.loads(text, object_pairs_hook=Pairs), "")
    return problems


def _key_name(where: str, key: Any) -> str:
    return f"{where}.{key}" if where else str(key)


def _item_name(where: str, index: int) -> str:
    return f"rule #{index + 1}" if where == "rules" else f"{where}[{index}]"


def _repeated(key: Any, where: str) -> str:
    return f"repeated key {key!r} {'in ' + where if where else 'at the top level'}"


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
        safe_acts = gate.get("safe_acts")
        if safe_acts is not None and not isinstance(safe_acts, list):
            problems.append("speech_act_gate.safe_acts must be a list")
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
        name = f"rule {rid!r}" if rid is not None else f"rule #{index + 1}"
        if rid is not None:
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
