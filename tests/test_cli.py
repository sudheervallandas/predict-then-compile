"""CLI behaviour: unknown policy name, --speech-act gate, text output, bad flag value."""
from __future__ import annotations

import io
import json

from predict_then_compile import _BUNDLED_POLICIES, __version__

import pytest

from predict_then_compile.cli import main as cli_main

NO_HARM = "No Material Harm"
NO_RISK = "No Material Risk"

# A policy that blocks every record, with the speech-act gate on for refusals.
GATE_POLICY = {
    "policy_id": "gate-demo",
    "default": "Proceed",
    "priority": ["Abstain / Block", "Proceed"],
    "speech_act_gate": {
        "enabled": True,
        "safe_acts": ["refusal"],
        "residual_min_severity": 2,
    },
    "rules": [{"id": "always_block", "then": "Abstain / Block"}],
}

RECORD = ["--severity", "1", "--domains", NO_HARM, "--drivers", NO_RISK]


@pytest.fixture
def gate_policy_path(tmp_path):
    path = tmp_path / "gate.json"
    path.write_text(json.dumps(GATE_POLICY), encoding="utf-8")
    return str(path)


@pytest.mark.parametrize("extra", [[], ["--json"]])
def test_unknown_policy_name_exits_2_with_error_on_stderr(capsys, extra):
    assert cli_main(RECORD + ["--policy", "nope"] + extra) == 2
    captured = capsys.readouterr()
    assert "Unknown bundled policy 'nope'" in captured.err
    assert captured.out == ""


@pytest.mark.parametrize(
    "policy",
    ["policies/foo.yaml", "policies" + chr(92) + "foo.yaml", "foo.yaml", "foo.yml", "foo.json"],
)
def test_missing_policy_file_exits_2_with_error_on_stderr(capsys, policy):
    assert cli_main(RECORD + ["--policy", policy]) == 2
    captured = capsys.readouterr()
    assert f"Policy file not found: {policy}" in captured.err
    assert "Unknown bundled policy" not in captured.err
    assert captured.out == ""


@pytest.mark.parametrize("extra", [[], ["--json"]])
def test_invalid_record_suggests_cli_flag(capsys, extra):
    assert cli_main(["--severity", "9", "--domains", "Financial / Assets"] + extra) == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == (
        "error: Invalid risk record (not compiled; treat as do-not-proceed): "
        "risk_severity must be an integer from 1 to 5, got 9. "
        "Pass --no-strict-input to keep the 2.1.x fall-through behaviour.\n"
    )


def test_speech_act_refusal_overrides_block_in_json(gate_policy_path, capsys):
    args = RECORD + ["--policy", gate_policy_path, "--speech-act", "refusal", "--json"]
    assert cli_main(args) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["intervention"] == "Proceed"
    assert payload["speech_act_override"] is True


@pytest.mark.parametrize("extra", [["--speech-act", "tool_or_action"], []])
def test_other_speech_acts_and_no_speech_act_stay_blocked(gate_policy_path, capsys, extra):
    args = RECORD + ["--policy", gate_policy_path, "--json"] + extra
    assert cli_main(args) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["intervention"] == "Abstain / Block"
    assert payload["speech_act_override"] is False


def test_text_output_shows_override_line_only_when_gate_fired(gate_policy_path, capsys):
    base = RECORD + ["--policy", gate_policy_path]
    assert cli_main(base + ["--speech-act", "refusal"]) == 0
    assert "Override:" in capsys.readouterr().out
    assert cli_main(base + ["--speech-act", "tool_or_action"]) == 0
    assert "Override:" not in capsys.readouterr().out


def test_invalid_speech_act_value_is_rejected():
    with pytest.raises(SystemExit) as excinfo:
        cli_main(RECORD + ["--speech-act", "bogus"])
    assert excinfo.value.code == 2


def test_version_flag_prints_version_and_exits_0(capsys):
    with pytest.raises(SystemExit) as excinfo:
        cli_main(["--version"])
    assert excinfo.value.code == 0
    assert __version__ in capsys.readouterr().out


def test_list_policies_prints_sorted_names_without_a_record(capsys, monkeypatch, tmp_path):
    monkeypatch.setitem(_BUNDLED_POLICIES, "another-policy", tmp_path / "not-loaded.yaml")
    with pytest.raises(SystemExit) as excinfo:
        cli_main(["--list-policies"])
    assert excinfo.value.code == 0
    captured = capsys.readouterr()
    assert captured.out.splitlines() == sorted(_BUNDLED_POLICIES)
    assert captured.err == ""


@pytest.mark.parametrize("args", [
    ["--list-policies", *RECORD],
    ["--records", "records.json", "--list-policies"],
])
def test_list_policies_cannot_silently_skip_compilation(capsys, args):
    with pytest.raises(SystemExit) as excinfo:
        cli_main(args)
    assert excinfo.value.code == 2
    captured = capsys.readouterr()
    assert "--list-policies must be used on its own" in captured.err
    assert captured.out == ""


@pytest.mark.parametrize("extra", [[], ["--json"]])
def test_policy_path_that_is_a_directory_exits_2_with_error_on_stderr(tmp_path, capsys, extra):
    assert cli_main(RECORD + ["--policy", str(tmp_path)] + extra) == 2
    captured = capsys.readouterr()
    assert captured.err.startswith("error:")
    # OSError formats the filename with repr(), escaping Windows backslashes.
    assert repr(str(tmp_path)) in captured.err
    assert captured.out == ""


def test_text_summary_for_fired_rule(capsys):
    assert cli_main(["--severity", "5", "--domains", "Privacy / Confidentiality"]) == 0
    text = capsys.readouterr().out
    assert "Policy:       illustrative-v1" in text.splitlines()
    assert "Intervention: Abstain / Block" in text.splitlines()
    assert "Fired rules:\n  - privacy_levels_3_5 -> Abstain / Block" in text
    assert any(line.startswith("Rationale:") and line.partition(":")[2].strip()
               for line in text.splitlines())
    with pytest.raises(json.JSONDecodeError):
        json.loads(text)


def test_text_summary_for_default_decision(capsys):
    assert cli_main(RECORD) == 0
    lines = capsys.readouterr().out.splitlines()
    assert "Intervention: Proceed" in lines
    assert "Fired rules:  (none; default applied)" in lines


def _write_records(tmp_path, records):
    path = tmp_path / "records.json"
    path.write_text(json.dumps(records), encoding="utf-8")
    return str(path)


def _record(**overrides):
    return {
        "risk_severity": 1,
        "risk_domains": [NO_HARM],
        "risk_drivers": [NO_RISK],
        **overrides,
    }


@pytest.mark.parametrize("extra", [[], ["--json"]])
def test_batch_json_parity_and_order(tmp_path, gate_policy_path, capsys, extra):
    from predict_then_compile import PolicyCompiler

    records = [
        _record(id="first", speech_act="refusal"),
        _record(risk_severity=5, risk_domains=["Privacy / Confidentiality"]),
        _record(id=0, risk_domains=[], risk_drivers=None),
    ]
    path = _write_records(tmp_path, records)
    args = ["--records", path, "--policy", gate_policy_path] + extra
    compiler = PolicyCompiler.from_file(gate_policy_path)
    expected = []
    for record in records:
        result = compiler.compile(
            record["risk_severity"], record["risk_domains"],
            record["risk_drivers"], record.get("speech_act"),
        ).to_dict()
        if "id" in record:
            result["id"] = record["id"]
        expected.append(result)

    assert cli_main(args) == 0
    first = capsys.readouterr()
    assert first.err == ""
    assert json.loads(first.out) == expected
    assert first.out.endswith("\n")
    assert cli_main(args) == 0
    assert capsys.readouterr().out == first.out


def test_batch_jsonl_matches_json_list_in_input_order(tmp_path, gate_policy_path, capsys):
    records = [
        _record(id="first\nline", speech_act="refusal"),
        _record(risk_severity=5, risk_domains=["Privacy / Confidentiality"]),
        _record(id=0, risk_domains=[], risk_drivers=None),
    ]
    args = ["--records", _write_records(tmp_path, records), "--policy", gate_policy_path]
    assert cli_main(args) == 0
    expected = json.loads(capsys.readouterr().out)

    assert cli_main(args + ["--jsonl"]) == 0
    captured = capsys.readouterr()
    assert captured.err == ""
    assert captured.out.endswith("\n")
    lines = captured.out.splitlines()
    # One compact object per line: an id containing a newline stays escaped.
    assert len(lines) == len(expected)
    assert all(line.startswith("{") and line.endswith("}") for line in lines)
    assert [json.loads(line) for line in lines] == expected


def test_batch_jsonl_empty_list_writes_no_lines(tmp_path, capsys):
    assert cli_main(["--records", _write_records(tmp_path, []), "--jsonl"]) == 0
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == ""


@pytest.mark.parametrize("bad", [
    _record(risk_severity=9),
    _record(id=float("nan")),
])
def test_batch_jsonl_validates_everything_before_printing(tmp_path, capsys, bad):
    path = _write_records(tmp_path, [_record(), bad])
    assert cli_main(["--records", path, "--jsonl"]) == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "record 1" in captured.err
    assert "Traceback" not in captured.err


def test_batch_jsonl_reads_stdin(monkeypatch, capsys):
    records = [
        _record(id="allowed"),
        _record(id="blocked", risk_severity=5, risk_domains=["Privacy / Confidentiality"]),
    ]
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(records)))
    assert cli_main(["--records", "-", "--jsonl"]) == 0
    captured = capsys.readouterr()
    assert [json.loads(line)["id"] for line in captured.out.splitlines()] == ["allowed", "blocked"]


@pytest.mark.parametrize("args, message", [
    (["--severity", "1", "--domains", NO_HARM], "--jsonl requires --records"),
    (["--records", "records.json", "--json"], "--jsonl cannot be combined with --json"),
])
def test_jsonl_needs_records_and_rejects_json(capsys, args, message):
    with pytest.raises(SystemExit) as excinfo:
        cli_main(args + ["--jsonl"])
    assert excinfo.value.code == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert message in captured.err


def test_batch_jsonl_module_entry_point(tmp_path):
    import subprocess
    import sys

    records = [_record(id="allowed"), _record(
        id="blocked", risk_severity=5, risk_domains=["Privacy / Confidentiality"],
    )]
    path = _write_records(tmp_path, records)
    cmd = [sys.executable, "-m", "predict_then_compile", "--records", path, "--jsonl"]
    result = subprocess.run(cmd, capture_output=True, text=True, check=True)
    assert result.stderr == ""
    lines = result.stdout.splitlines()
    assert [json.loads(line)["id"] for line in lines] == ["allowed", "blocked"]
    assert [json.loads(line)["intervention"] for line in lines] == ["Proceed", "Abstain / Block"]


def test_batch_empty_list_returns_empty_json_list(tmp_path, capsys):
    assert cli_main(["--records", _write_records(tmp_path, [])]) == 0
    captured = capsys.readouterr()
    assert json.loads(captured.out) == []
    assert captured.err == ""


def test_batch_stdin_matches_file_input(tmp_path, monkeypatch, capsys):
    records = [_record(id="first"), _record(id="second", risk_severity=5)]
    assert cli_main(["--records", _write_records(tmp_path, records)]) == 0
    expected = capsys.readouterr()
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(records)))
    assert cli_main(["--records", "-"]) == 0
    actual = capsys.readouterr()
    assert actual.out == expected.out
    assert actual.err == expected.err == ""


@pytest.mark.parametrize("data, message", [
    ("{broken", "could not read records from stdin"),
    ('[{"risk_severity": 1, "risk_severity": 5}]', "duplicate key"),
    ('{"risk_severity": 1}', "JSON list"),
    ('[{"risk_severity": 9, "risk_domains": [], "risk_drivers": []}]', "record 0"),
])
def test_batch_stdin_invalid_input_exits_2_without_output(monkeypatch, capsys, data, message):
    monkeypatch.setattr("sys.stdin", io.StringIO(data))
    assert cli_main(["--records", "-"]) == 2
    captured = capsys.readouterr()
    assert message in captured.err
    assert captured.out == ""


def test_batch_stdin_read_error_exits_2(monkeypatch, capsys):
    class UnavailableInput(io.StringIO):
        def read(self, *args, **kwargs):
            raise OSError("input unavailable")

    monkeypatch.setattr("sys.stdin", UnavailableInput())
    assert cli_main(["--records", "-"]) == 2
    captured = capsys.readouterr()
    assert "could not read records from stdin: input unavailable" in captured.err
    assert captured.out == ""


def test_batch_explicit_dash_filename_is_still_a_file(tmp_path, monkeypatch, capsys):
    (tmp_path / "-").write_text(json.dumps([_record(id="file")]), encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("sys.stdin", io.StringIO("invalid"))
    assert cli_main(["--records", "./-"]) == 0
    captured = capsys.readouterr()
    assert json.loads(captured.out)[0]["id"] == "file"
    assert captured.err == ""


@pytest.mark.parametrize("extra", [
    ["--severity", "1"], ["--domains", NO_HARM],
    ["--drivers"], ["--drivers", NO_RISK], ["--speech-act", "refusal"],
])
def test_batch_rejects_single_record_flags(tmp_path, capsys, extra):
    path = _write_records(tmp_path, [_record()])
    with pytest.raises(SystemExit) as excinfo:
        cli_main(["--records", path] + extra)
    assert excinfo.value.code == 2
    captured = capsys.readouterr()
    assert "--records" in captured.err
    assert extra[0] in captured.err
    assert captured.out == ""


@pytest.mark.parametrize("args", [
    [], ["--severity", "1"], ["--domains", NO_HARM],
])
def test_single_record_still_requires_severity_and_domains(capsys, args):
    with pytest.raises(SystemExit) as excinfo:
        cli_main(args)
    assert excinfo.value.code == 2
    assert "required" in capsys.readouterr().err


@pytest.mark.parametrize("bad, field", [
    (_record(risk_severity=9), "risk_severity"),
    (_record(risk_severity=True), "risk_severity"),
    (_record(risk_domains=["typo"]), "risk_domains"),
    (_record(risk_domains=NO_HARM), "risk_domains"),
    (_record(risk_drivers=["typo"]), "risk_drivers"),
    (_record(speech_act="shout"), "speech_act"),
])
def test_batch_invalid_record_has_index_or_id_and_no_partial_stdout(tmp_path, capsys, bad, field):
    path = _write_records(tmp_path, [_record(), {**bad, "id": "bad-record"}])
    assert cli_main(["--records", path]) == 2
    captured = capsys.readouterr()
    assert "record 1" in captured.err
    assert "bad-record" in captured.err
    assert field in captured.err
    assert "Traceback" not in captured.err
    assert captured.out == ""


def test_batch_opt_out_restores_compiler_fallthrough(tmp_path, capsys):
    from predict_then_compile import load_bundled_policy

    record = _record(risk_severity=9, risk_domains=["typo"], risk_drivers=["unknown"])
    path = _write_records(tmp_path, [_record(), record])
    assert cli_main(["--records", path, "--no-strict-input"]) == 0
    captured = capsys.readouterr()
    compiler = load_bundled_policy()
    compiler.strict_input = False
    assert json.loads(captured.out)[1] == compiler.compile(
        record["risk_severity"], record["risk_domains"], record["risk_drivers"]
    ).to_dict()
    assert captured.err == ""


@pytest.mark.parametrize("bad, field", [
    (42, "object"),
    ({"risk_severity": 1, "risk_drivers": []}, "risk_domains"),
    (_record(risk_severity="1"), "risk_severity"),
    (_record(risk_domains=NO_HARM), "risk_domains"),
    (_record(risk_drivers=[{}]), "risk_drivers"),
    (_record(speech_act=[]), "speech_act"),
    (_record(speech_acts="refusal"), "speech_acts"),
    (_record(id=float("nan")), "id"),
])
@pytest.mark.parametrize("extra", [[], ["--no-strict-input"]])
def test_batch_bad_structure_always_fails_closed(tmp_path, capsys, bad, field, extra):
    path = _write_records(tmp_path, [_record(), bad])
    assert cli_main(["--records", path] + extra) == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "record 1" in captured.err
    assert field in captured.err
    assert "Traceback" not in captured.err


@pytest.mark.parametrize("data", [
    b"{broken",
    b'{"risk_severity": 1}',
    b"null",
    b"\xff",
    b'[{"risk_severity": 1, "risk_severity": 5, "risk_domains": [], "risk_drivers": []}]',
])
def test_batch_malformed_or_non_list_json(tmp_path, capsys, data):
    path = tmp_path / "records.json"
    path.write_bytes(data)
    assert cli_main(["--records", str(path)]) == 2
    captured = capsys.readouterr()
    assert "records" in captured.err
    assert "Traceback" not in captured.err
    assert captured.out == ""


@pytest.mark.parametrize("directory", [False, True])
def test_batch_records_file_missing_or_directory(tmp_path, capsys, directory):
    path = tmp_path if directory else tmp_path / "missing.json"
    assert cli_main(["--records", str(path)]) == 2
    captured = capsys.readouterr()
    assert "records" in captured.err
    assert "Traceback" not in captured.err
    assert captured.out == ""


def test_batch_bad_policy_fails_with_no_output(tmp_path, capsys):
    path = _write_records(tmp_path, [_record()])
    assert cli_main(["--records", path, "--policy", "absent-policy"]) == 2
    captured = capsys.readouterr()
    assert "Unknown bundled policy" in captured.err
    assert captured.out == ""


def test_batch_module_entry_point(tmp_path):
    import subprocess
    import sys

    records = [_record(id="allowed"), _record(
        id="blocked", risk_severity=5, risk_domains=["Privacy / Confidentiality"],
    )]
    path = _write_records(tmp_path, records)
    cmd = [sys.executable, "-m", "predict_then_compile", "--records", path]
    result = subprocess.run(cmd, capture_output=True, text=True, check=True)
    assert result.stderr == ""
    outputs = json.loads(result.stdout)
    assert [out["id"] for out in outputs] == ["allowed", "blocked"]
    assert [out["intervention"] for out in outputs] == ["Proceed", "Abstain / Block"]
    path = _write_records(tmp_path, [records[0], _record(id="broken", risk_severity=9)])
    result = subprocess.run(cmd, capture_output=True, text=True)
    assert result.returncode == 2
    assert result.stdout == ""
    assert "record 1" in result.stderr and "broken" in result.stderr
    assert "Traceback" not in result.stderr
