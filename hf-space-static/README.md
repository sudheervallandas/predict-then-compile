---
title: Predict-then-Compile Guardrails
emoji: 🛡️
colorFrom: indigo
colorTo: blue
sdk: static
pinned: false
license: apache-2.0
short_description: Auditable, policy-swappable guardrails for AI agent actions
---

# Predict-then-Compile

Interactive demo of the deterministic policy compiler from
[Predict-then-Compile](https://github.com/sudheervallandas/predict-then-compile).

Enter a typed risk record (severity, harm domains, risk drivers, and an optional
speech act), pick a bundled YAML policy, and inspect the intervention together
with the rules that fired. Swap the policy without changing the risk record to
see how decisions change while the audit trail stays intact.

Paper: [DOI 10.5281/zenodo.24619315](https://doi.org/10.5281/zenodo.24619315)

This folder is the demo only. Do not upload API keys, AgentRisk data, or evaluation-phase predictions. After a new PyPI release, bump the pinned version in `index.html`.

This Space runs fully in your browser with Pyodide, using the published `predict-then-compile` package from PyPI; the first load takes about 10 to 20 seconds.
