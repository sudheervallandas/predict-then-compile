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

Paper: [DOI 10.5281/zenodo.24619316](https://doi.org/10.5281/zenodo.24619316)

## How to publish this Space

1. Create a Hugging Face account at https://huggingface.co/join if you do not have one.
2. Open https://huggingface.co/new-space.
3. Set the Space name (for example `predict-then-compile`), SDK **Gradio**, hardware **CPU basic**, visibility **Public**.
4. Upload every file in this `hf-space/` folder (`app.py`, `requirements.txt`, and this `README.md`) to the Space, or create the Space from the GitHub repo and set the Space's application path later.
5. The Space installs the compiler from the `v0.1.0` GitHub tag declared in `requirements.txt`. After a new release, bump that tag.
6. Confirm the live Space compiles the sample records and that the policy-swap example changes the intervention.

This folder is the demo only. Do not upload API keys, AgentRisk data, or evaluation-phase predictions.

This Space runs fully in your browser with Pyodide, using the published `predict-then-compile` package from PyPI; the first load takes about 10 to 20 seconds.
