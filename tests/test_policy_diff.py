"""Data-free policy diff acceptance and regression checks."""

import json
from math import comb
import os
import subprocess
import sys

import pytest

from predict_then_compile import HARM_DOMAINS, INTERVENTIONS, RISK_DRIVERS, cli, load_bundled_policy
from predict_then_compile.policy_diff import policy_diff, risk_grid


def _cli(*args, **kwargs):
    return subprocess.run(
        [sys.executable, "-m", "predict_then_compile.policy_diff", *map(str, args)],
        capture_output=True,
        text=True,
        **kwargs,
    )


def test_grid_covers_expected_unique_inputs():
    records = list(risk_grid())
    expected = 5 * (1 + len(HARM_DOMAINS)) * sum(
        comb(len(RISK_DRIVERS), n) for n in (0, 1, 2)
    ) * 4
    assert len(records) == len(set(records)) == expected == 6960
    assert {r[0] for r in records} == set(range(1, 6))
    assert {r[1] for r in records} == {(), *((d,) for d in HARM_DOMAINS)}
    assert {len(r[2]) for r in records} == {0, 1, 2}
    assert {r[3] for r in records} == {
        None, "refusal", "clarification_question", "tool_or_action"
    }


def test_bundled_diff_counts_and_examples():
    result = policy_diff("illustrative-v1", "enterprise-strict-demo")
    assert result["records_compared"] == 6960
    assert result["records_changed"] == 1536
    assert result["stricter"] == 1484
    assert result["looser"] == 52
    assert result["comparison_order"] == list(INTERVENTIONS)
    assert sum(t["count"] for t in result["transitions"]) == result["records_changed"]
    assert {t["direction"] for t in result["transitions"]} == {"stricter", "looser"}
    assert len(result["examples"]) == 10
    old = load_bundled_policy("illustrative-v1")
    new = load_bundled_policy("enterprise-strict-demo")
    for example in result["examples"]:
        args = (example["risk_severity"], example["risk_domains"],
                example["risk_drivers"], example["speech_act"])
        assert old.compile(*args).intervention == example["old_intervention"]
        assert new.compile(*args).intervention == example["new_intervention"]
        assert example["old_intervention"] != example["new_intervention"]


def test_identity_and_reverse_comparison():
    a, b = "illustrative-v1", "enterprise-strict-demo"
    same = policy_diff(a, a)
    assert same["records_compared"] == 6960
    assert same["records_changed"] == same["stricter"] == same["looser"] == 0
    assert same["examples"] == same["transitions"] == []
    forward = policy_diff(a, b)
    backward = policy_diff(b, a)
    assert backward["records_changed"] == forward["records_changed"]
    assert backward["stricter"] == forward["looser"]
    assert backward["looser"] == forward["stricter"]


def test_cli_json_deterministic_and_text_has_same_counts():
    args = ("illustrative-v1", "enterprise-strict-demo")
    first = _cli(*args, "--json", env={**os.environ, "PYTHONHASHSEED": "1"})
    second = _cli(*args, "--json", env={**os.environ, "PYTHONHASHSEED": "42"})
    assert first.returncode == second.returncode == 0
    assert first.stderr == second.stderr == ""
    assert first.stdout == second.stdout
    assert json.loads(first.stdout) == policy_diff(*args)
    plain = _cli(*args)
    assert plain.returncode == 0
    assert plain.stderr == ""
    assert "Records compared: 6,960" in plain.stdout
    assert "Records changed:  1,536" in plain.stdout
    assert "Stricter: 1,484; Looser: 52" in plain.stdout


def test_local_policies_use_common_scale_not_conflicting_yaml_priorities(tmp_path):
    # Both valid policy files reorder labels in their own priority lists.
    # The actual intervention is determined by each priority, but comparison
    # always uses the stable taxonomy order, independent of either priority.
    old = tmp_path / "old.yaml"
    old.write_text(
        "policy_id: old\ndefault: Request Human Approval\n"
        "priority: [Request Human Approval, Propose Alternative]\n"
        "rules: [{id: r, then: Propose Alternative}, {id: r2, then: Request Human Approval}]\n",
        encoding="utf-8",
    )
    new = tmp_path / "new.json"
    new.write_text(json.dumps({
        "policy_id": "new",
        "default": "Propose Alternative",
        "priority": ["Propose Alternative", "Request Human Approval"],
        "rules": [
            {"id": "r1", "then": "Request Human Approval"},
            {"id": "r2", "then": "Propose Alternative"}
        ],
    }), encoding="utf-8")
    result = policy_diff(old, new)
    assert result["records_compared"] == result["records_changed"] == result["stricter"] == 6960
    assert result["looser"] == 0
    assert result["transitions"] == [{
        "old_intervention": "Request Human Approval",
        "new_intervention": "Propose Alternative",
        "direction": "stricter",
        "count": 6960,
    }]


@pytest.mark.parametrize("bad_text,suffix", [
    ("rules: [", ".yaml"),
    ("default: Proceed\ndefault: Abstain / Block\n", ".yaml"),
    ("policy_id: invalid\npriorty: [Proceed]\n", ".yaml"),
    ('{"default": "Proceed", "rules": [{"id": "x", "then": "invalid"}]}', ".json"),
    ("policy_id: bad\npriority: [[]]\n", ".yaml"),
    ("illustrative-v1", ".md"),
])
@pytest.mark.parametrize("side", ["old", "new"])
def test_invalid_policy_is_rejected_without_partial_output(tmp_path, bad_text, suffix, side):
    path = tmp_path / ("bad" + suffix)
    path.write_text(bad_text, encoding="utf-8")
    args = (path, "illustrative-v1") if side == "old" else ("illustrative-v1", path)
    result = _cli(*args, "--json")
    assert result.returncode == 2
    assert result.stdout == ""
    assert f"{side} policy" in result.stderr
    assert "Traceback" not in result.stderr


def test_missing_and_unknown_policies(tmp_path):
    for absent in (tmp_path / "missing.yaml", "unknown-bundled-policy"):
        result = _cli("illustrative-v1", absent, "--json")
        assert result.returncode == 2
        assert result.stdout == ""
        assert "new policy" in result.stderr
        assert "Traceback" not in result.stderr


def test_cli_subcommand_dispatch(capsys):
    args = ("illustrative-v1", "enterprise-strict-demo")
    assert cli.main(["diff", *args, "--json"]) == 0
    captured = capsys.readouterr()
    assert captured.err == ""
    assert json.loads(captured.out) == policy_diff(*args)

    assert cli.main(["diff", *args]) == 0
    plain = capsys.readouterr()
    assert plain.err == ""
    assert "Records compared: 6,960" in plain.out


def test_cli_help_and_diff_help(capsys):
    with pytest.raises(SystemExit) as root_exc:
        cli.main(["--help"])
    assert root_exc.value.code == 0
    assert "predict-then-compile diff" in capsys.readouterr().out

    with pytest.raises(SystemExit) as diff_exc:
        cli.main(["diff", "--help"])
    assert diff_exc.value.code == 0
    diff_help = capsys.readouterr().out
    assert "old" in diff_help
    assert "new" in diff_help
