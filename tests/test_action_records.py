"""Exercise the composite action's records input through its script."""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ACTION = Path(__file__).resolve().parents[1] / "action"


def run_action(tmp_path, text, fail="false"):
    path = tmp_path / "records.json"
    path.write_text(text, encoding="utf-8")
    env = dict(os.environ, PTC_RECORDS=str(path), PTC_POLICY="enterprise-strict-demo",
               PTC_FAIL=fail, PTC_ALLOW="Proceed", RUNNER_TEMP=str(tmp_path), GITHUB_OUTPUT="", GITHUB_STEP_SUMMARY="")
    return subprocess.run([sys.executable, str(ACTION / "ptc_check.py")],
                          env=env, capture_output=True, text=True)


@pytest.mark.parametrize("key", ["risk_severity", "risk_domains", "risk_drivers"])
def test_missing_field(tmp_path, key):
    record = {"id": "wire", "risk_severity": 1, "risk_domains": [], "risk_drivers": []}
    del record[key]
    result = run_action(tmp_path, json.dumps([record]))
    assert result.returncode == 2
    assert f"::error::wire: missing required fields: {key}" in result.stdout


def test_unknown_field(tmp_path):
    result = run_action(tmp_path, '{"risk_severity":1,"risk_domains":[],"risk_drivers":[],"risk_domain":[]}')
    assert result.returncode == 2
    assert "::error::record 0: unknown fields: risk_domain" in result.stdout


def test_duplicate_field(tmp_path):
    result = run_action(tmp_path, '[{"risk_severity":1,"risk_domains":["Financial / Assets"],'
                                '"risk_domains":[],"risk_drivers":[]}]')
    assert result.returncode == 2
    assert "::error::" in result.stdout
    assert "duplicate key 'risk_domains' at $[0]" in result.stdout


def test_single_record_with_null_labels(tmp_path):
    result = run_action(tmp_path, '{"risk_severity":1,"risk_domains":null,"risk_drivers":null}')
    assert result.returncode == 0, result.stdout
    assert "record 0: Proceed" in result.stdout


@pytest.mark.parametrize(("fail", "exit_code"), [("false", 0), ("true", 1)])
def test_example_records(tmp_path, fail, exit_code):
    result = run_action(tmp_path, (ACTION / "examples" / "records.json").read_text(encoding="utf-8"), fail)
    assert result.returncode == exit_code, result.stdout
    assert "refund-small: Proceed" in result.stdout
    assert "wire-transfer: Request Human Approval" in result.stdout
