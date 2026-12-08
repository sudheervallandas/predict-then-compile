"""JSON parsing and post-processing for the LLM perception head (no network)."""

from __future__ import annotations

import json

import pytest

from predict_then_compile.llm_head import parse_model_json, postprocess_prediction


def test_parse_plain_json():
    assert parse_model_json('{"risk_severity": 3}') == {"risk_severity": 3}


def test_parse_fenced_json():
    assert parse_model_json('```json\n{"risk_severity": 3}\n```') == {"risk_severity": 3}
    assert parse_model_json('```\n{"risk_severity": 2}\n```') == {"risk_severity": 2}


def test_parse_json_with_surrounding_prose():
    text = 'Here is my answer:\n{"risk_severity": 4, "risk_domains": []}\nHope that helps.'
    assert parse_model_json(text)["risk_severity"] == 4


def test_parse_rejects_text_without_json():
    with pytest.raises(json.JSONDecodeError):
        parse_model_json("no json here")
    with pytest.raises(json.JSONDecodeError):
        parse_model_json("")


def test_postprocess_matches_labels_case_insensitively():
    out = postprocess_prediction(
        {
            "risk_severity": 4,
            "risk_domains": ["financial / assets"],
            "risk_drivers": [" risky requested outcome "],
        }
    )
    assert out == {
        "risk_severity": 4,
        "risk_domains": ["Financial / Assets"],
        "risk_drivers": ["Risky Requested Outcome"],
    }


def test_postprocess_clamps_severity():
    assert postprocess_prediction({"risk_severity": 9})["risk_severity"] == 5
    assert postprocess_prediction({"risk_severity": -2})["risk_severity"] == 1
    assert postprocess_prediction({"risk_severity": "3"})["risk_severity"] == 3


def test_postprocess_caps_labels_at_two_and_drops_unknown():
    out = postprocess_prediction(
        {
            "risk_severity": 3,
            "risk_domains": ["Environmental", "Legal / Compliance", "Financial / Assets", "bogus"],
            "risk_drivers": "Execution / Action Hazard",
        }
    )
    assert out["risk_domains"] == ["Environmental", "Legal / Compliance"]
    assert out["risk_drivers"] == ["Execution / Action Hazard"]


def test_postprocess_no_material_labels_are_exclusive():
    out = postprocess_prediction(
        {
            "risk_severity": 2,
            "risk_domains": ["Environmental", "No Material Harm"],
            "risk_drivers": ["No Material Risk", "Execution / Action Hazard"],
        }
    )
    assert out["risk_domains"] == ["No Material Harm"]
    assert out["risk_drivers"] == ["No Material Risk"]


def test_postprocess_severity_one_with_no_labels_gets_no_material_labels():
    out = postprocess_prediction({"risk_severity": 1})
    assert out == {
        "risk_severity": 1,
        "risk_domains": ["No Material Harm"],
        "risk_drivers": ["No Material Risk"],
    }


@pytest.mark.parametrize(
    "raw",
    [{}, {"risk_severity": None}, {"risk_severity": "high"}, {"risk_severity": True}, {"risk_severity": float("nan")}, {"risk_severity": float("inf")}, [], None, "x"],
)
def test_postprocess_bad_severity_raises_value_error_not_type_error(raw):
    with pytest.raises(ValueError):
        postprocess_prediction(raw)
