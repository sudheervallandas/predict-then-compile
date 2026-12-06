# Changelog

All notable changes to this project are documented in this file.

## [Unreleased]

- Fail closed when a rule outcome is missing from the policy `priority` list:
  loading raises `ValueError`, and a runtime backstop returns
  Abstain / Block instead of the default.
- Add unit tests for that behaviour (`tests/test_policy_compiler.py`).
- Add `analysis/dsn_analyses.py` for the exhaustive policy-diff and
  fault-injection analyses used in the DSN 2027 Industry Track draft and
  the preprint v2 correction.

## [0.1.0] — 2026-12-02

First installable release of the Predict-then-Compile compiler.

- Package the compiler, data helpers, and bundled YAML policies as
  `predict-then-compile` (import: `predict_then_compile`).
- Add a `predict-then-compile` CLI and a minimal policy-swap example that
  runs without the AgentRisk dataset.
- Add `CITATION.cff`, a Zenodo DOI badge, and packaging metadata for PyPI.
- Keep the original module paths (`policy_compiler`, `baseline_tfidf`, and
  so on) as thin wrappers so existing research commands still work.

[0.1.0]: https://github.com/sudheervallandas/predict-then-compile/releases/tag/v0.1.0
