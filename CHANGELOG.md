# Changelog

All notable changes to this project are documented in this file.

## [2.0.0] — 2026-12-07

Code release aligned with version 2 of the preprint
(concept DOI [10.5281/zenodo.24619315](https://doi.org/10.5281/zenodo.24619315),
v2 DOI [10.5281/zenodo.24908121](https://doi.org/10.5281/zenodo.24908121)).

- Fail closed when a rule outcome is missing from the policy `priority` list:
  loading raises `ValueError`, and a runtime backstop returns
  Abstain / Block instead of the default.
- Add unit tests for that behaviour (`tests/test_policy_compiler.py`).
- Add `analysis/dsn_analyses.py` for the exhaustive policy-diff and
  fault-injection analyses used in the DSN 2027 Industry Track draft and
  the preprint v2 correction.
- Cite the concept DOI `10.5281/zenodo.24619315` in `CITATION.cff`, the README
  "Cite this" section, and the DOI badge (previously the v1 version DOI
  `10.5281/zenodo.24619316`).
- Describe `enterprise-strict-demo` as an alternative policy rather than a
  "stricter" one, matching the preprint v2 correction.
- Include `tests/` in the source distribution.

## [0.1.0] — 2026-12-02

First installable release of the Predict-then-Compile compiler.

- Package the compiler, data helpers, and bundled YAML policies as
  `predict-then-compile` (import: `predict_then_compile`).
- Add a `predict-then-compile` CLI and a minimal policy-swap example that
  runs without the AgentRisk dataset.
- Add `CITATION.cff`, a Zenodo DOI badge, and packaging metadata for PyPI.
- Keep the original module paths (`policy_compiler`, `baseline_tfidf`, and
  so on) as thin wrappers so existing research commands still work.

[2.0.0]: https://github.com/sudheervallandas/predict-then-compile/releases/tag/v2.0.0
[0.1.0]: https://github.com/sudheervallandas/predict-then-compile/releases/tag/v0.1.0

