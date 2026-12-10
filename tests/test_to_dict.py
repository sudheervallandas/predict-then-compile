"""CompileResult.to_dict(): the audit-log payload the CLI --json prints.

The CLI used to build its JSON payload by hand, so library users writing the
audit trail to a log had to repeat that code and the two could drift apart.
``to_dict()`` is now the single source of that payload.
"""

from __future__ import annotations

import json

from predict_then_compile import __version__, load_bundled_policy
from predict_then_compile.cli import main as cli_main

PRIVACY = "Privacy / Confidentiality"
DRIVER = "Authorization / Consent Failure"
KEY_ORDER = ["policy_id", "version", "intervention", "speech_act_override", "rationale", "fired_rules"]


def compile_example():
    return load_bundled_policy("illustrative-v1").compile(5, [PRIVACY], [DRIVER], "tool_or_action")


def test_to_dict_contents():
    result = compile_example()
    payload = result.to_dict()
    assert payload["policy_id"] == "illustrative-v1"
    assert payload["version"] == __version__
    assert payload["intervention"] == result.intervention == "Abstain / Block"
    assert payload["speech_act_override"] is result.speech_act_override
    assert payload["rationale"] == result.rationale
    assert payload["fired_rules"] == [
        {"rule_id": rule.rule_id, "intervention": rule.intervention, "description": rule.description}
        for rule in result.fired_rules
    ]
    assert payload["fired_rules"]  # the example record fires at least one rule


def test_to_dict_key_order_is_stable_and_json_serializable():
    payload = compile_example().to_dict()
    assert list(payload) == KEY_ORDER
    assert json.loads(json.dumps(payload)) == payload


def test_to_dict_with_no_fired_rules():
    result = load_bundled_policy("illustrative-v1").compile(1, [], [])
    payload = result.to_dict()
    assert payload["fired_rules"] == []
    assert json.loads(json.dumps(payload)) == payload


def test_cli_json_output_equals_to_dict(capsys):
    args = ["--severity", "5", "--domains", PRIVACY, "--drivers", DRIVER, "--speech-act", "tool_or_action", "--json"]
    assert cli_main(args) == 0
    printed = json.loads(capsys.readouterr().out)
    assert printed == compile_example().to_dict()
