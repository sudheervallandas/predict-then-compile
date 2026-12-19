"""Exercise policy file dispatch using synthetic input only."""

import pytest

from predict_then_compile.policy_compiler import PolicyCompiler


@pytest.mark.parametrize("suffix", [".md", ".txt"])
def test_development_policy_loads_bundled_rules(tmp_path, suffix):
    path = tmp_path / ("policy" + suffix)
    path.write_text("# Sample policy (illustrative-v1)\n", encoding="utf-8")

    assert PolicyCompiler.from_file(path).policy_id == "illustrative-v1"


def test_unknown_markdown_suggests_yaml(tmp_path):
    path = tmp_path / "policy.md"
    path.write_text("# Another development policy\n", encoding="utf-8")

    with pytest.raises(ValueError) as error:
        PolicyCompiler.from_file(path)

    assert "not the bundled illustrative-v1 policy" in str(error.value)
    assert "YAML rule file" in str(error.value)


def test_yaml_policy_requires_mapping(tmp_path):
    path = tmp_path / "rules.yaml"
    path.write_text("- a\n", encoding="utf-8")

    with pytest.raises(ValueError, match="must contain a mapping"):
        PolicyCompiler.from_file(path)


def test_constructor_rejects_non_mapping():
    with pytest.raises(ValueError, match="A policy must be a mapping"):
        PolicyCompiler(["a"])
