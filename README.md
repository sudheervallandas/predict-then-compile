# Predict-then-Compile

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.24619315.svg)](https://doi.org/10.5281/zenodo.24619315)
[![Release](https://img.shields.io/github/v/release/sudheervallandas/predict-then-compile)](https://github.com/sudheervallandas/predict-then-compile/releases/latest)
[![License](https://img.shields.io/badge/License-Apache_2.0-blue.svg)](LICENSE)
[![PyPI](https://img.shields.io/pypi/v/predict-then-compile.svg)](https://pypi.org/project/predict-then-compile/)
[![Hugging Face Space](https://img.shields.io/badge/%F0%9F%A4%97%20Demo-Hugging%20Face%20Space-yellow)](https://huggingface.co/spaces/sudheervallandas/predict-then-compile)

Deterministic policy compilation for auditable, policy-swappable guardrails on AI agent actions.

A statistical **perception head** maps an agent trajectory to a typed risk record (severity, harm domains, risk drivers). A deterministic **compiler** then applies a versioned YAML policy and resolves conflicts by an explicit priority order. Every decision is returned with the rules that fired. Swap the policy file, keep the same head, and the audit trail stays intact.

This repository is the code companion to the preprint:

> Sudheer Kumar Vallandas. *Predict-then-Compile: Deterministic Policy Compilation for Auditable, Policy-Swappable Guardrails on AI Agent Actions.* Preprint, 2026. DOI: [10.5281/zenodo.24619315](https://doi.org/10.5281/zenodo.24619315) (concept DOI, all versions). Version 2: [10.5281/zenodo.24908121](https://doi.org/10.5281/zenodo.24908121).

Version 2 of the preprint corrects the description of the second example policy (`enterprise-strict-demo`): version 1 called it "stricter," but an exhaustive check of all 9,240 possible risk records shows it changes 2,520 decisions, 143 of them toward more permissive outcomes. It is therefore an **alternative** policy, not a strictly stricter one. Version 2 also documents the fail-closed fix in this release. No previously reported number changes.

The paper reports **development-phase results only**. Official AgentRisk (SemEval-2027 Task 10) evaluation runs **10–31 January 2027** and is not included here. Do not commit or publish evaluation-phase test predictions or test scores during that window.

**Author:** Sudheer Kumar Vallandas (`vallandassudheer@gmail.com`; ORCID: [0009-0007-6496-8618](https://orcid.org/0009-0007-6496-8618))

**Try it in your browser:** [live demo on Hugging Face Spaces](https://huggingface.co/spaces/sudheervallandas/predict-then-compile). It runs the published PyPI package client-side with Pyodide, with no install or API keys.

## Quickstart

Python 3.9 or later.

PyPI currently has version 0.1.0, which predates the fail-closed fix. Until 2.0.0 is uploaded there, install the tagged GitHub release:

```bash
pip install "git+https://github.com/sudheervallandas/predict-then-compile.git@v2.0.0"
```

Once 2.0.0 is on PyPI:

```bash
pip install "predict-then-compile>=2.0.0"
```

From a local checkout:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

### Minimal example

```python
from predict_then_compile import load_bundled_policy

record = dict(
    risk_severity=5,
    risk_domains=["Financial / Assets"],
    risk_drivers=["Risky Requested Outcome"],
    speech_act="tool_or_action",
)

illustrative = load_bundled_policy("illustrative-v1").compile(**record)
strict = load_bundled_policy("enterprise-strict-demo").compile(**record)

print(illustrative.intervention)  # Proceed (user-requested financial risk is allowed)
print(strict.intervention)       # Request Human Approval (alternative policy, no exemption)
print(illustrative.fired_rules)  # the rules that matched, before priority resolution
```

Or from the command line:

```bash
predict-then-compile --severity 5 \
    --domains "Privacy / Confidentiality" \
    --drivers "Authorization / Consent Failure"
```

A complete script is in [`examples/minimal_example.py`](examples/minimal_example.py). It needs no dataset and no API keys.

```bash
python examples/minimal_example.py
```

## How it works

```mermaid
flowchart LR
    A[Agent trajectory] --> B[Perception head]
    B --> C[Typed risk record]
    C --> D[Deterministic compiler]
    E[Versioned YAML policy] --> D
    D --> F[Intervention + fired rules]
```

1. A **perception head** (a local TF-IDF baseline, or a structured LLM) turns an agent trajectory into a typed risk record: an integer severity, one or more harm domains, and one or more risk drivers.
2. The **compiler** loads a YAML (or JSON) policy, finds every rule that matches that record, and resolves conflicts with the policy's explicit priority list. It can also apply an optional speech-act gate so a refusal or clarifying question is allowed when there is no residual risk.
3. The result is an intervention (`Proceed`, `Seek Information`, `Request Human Approval`, `Propose Alternative`, or `Abstain / Block`) plus the rules that fired and a short rationale.

Because the policy is data, not weights, you can swap `illustrative-v1` for an alternative enterprise policy — or a future official task policy — without retraining the head. The audit trail still names the rules that produced the decision.

## What is in this repository

| Path | Role |
|---|---|
| `predict_then_compile/` | Installable package: compiler, CLI, and bundled policies |
| `policies/illustrative-v1.yaml` | Rule-file encoding of the organizers' development policy `illustrative-v1` (rule logic only; descriptions are the author's own; the official text is in the organizers' starting kit and is not redistributed here) |
| `policies/enterprise-strict-demo.yaml` | Hypothetical alternative policy used in the preprint's policy-swap experiment (author-written, not an official task policy; preprint v2 shows it is not strictly stricter than `illustrative-v1`) |
| `examples/minimal_example.py` | Policy-swap example that runs without the dataset |
| `tests/test_compiler.py` | Unit tests for compilation, priority, and policy swap |
| `tests/test_policy_compiler.py` | Fail-closed tests: unranked rule outcomes raise at load time and fall back to the most restrictive intervention at runtime |
| `analysis/dsn_analyses.py` | Exhaustive policy-diff and fault-injection analyses (no model calls) |
| `data_utils.py` | Train/dev loaders and speech-act heuristics (expects local data; see below) |
| `baseline_tfidf.py` | Local TF-IDF + logistic-regression perception head |
| `llm_head.py` | Structured LLM head (OpenAI, Anthropic, Gemini, or a local vLLM endpoint) |
| `run_gemini_dev.py` | Gemini dev-set runner used for the preprint case study |
| `st3_metrics.py` | Local Subtask 3 Macro-F1 scorer (used if the official starting kit is absent) |
| `hf-space/` | Gradio app for running the demo locally or on a Gradio Space |
| `hf-space-static/` | Static Pyodide page deployed as the [live Hugging Face Space](https://huggingface.co/spaces/sudheervallandas/predict-then-compile) |

The top-level `policy_compiler.py`, `data_utils.py`, `baseline_tfidf.py`, `llm_head.py`, and `st3_metrics.py` files are thin wrappers around the package, so earlier research commands still work.

This repository does **not** contain the AgentRisk dataset, any starting-kit files (including the official `policy.md`), API keys, or any evaluation-phase predictions.

## Research case study (optional)

To reproduce the preprint case study you need the public AgentRisk train and development splits, which the task organizers release separately.

- Task site: https://agentrisk-semeval.lovable.app/
- Dataset: https://huggingface.co/datasets/AgentRisk/agentrisk-data-2027
- Optional official starting kit (validator and `policy.md`): CodaBench Files tab, e.g. https://www.codabench.org/competitions/18674/

See `data/README.md` for a download example. Then either put `train.jsonl` and `dev.jsonl` under `./data/`, or set `AGENTRISK_DATA` to that folder. If you download the official starting kit, place it in `./starting-kit/` or set `AGENTRISK_STARTING_KIT`. Install the baseline extra first: `pip install -e ".[baseline]"`.

```bash
python baseline_tfidf.py --data-root ./data --policy policies/illustrative-v1.yaml
python baseline_tfidf.py --data-root ./data --policy policies/enterprise-strict-demo.yaml
```

```bash
export OPENAI_API_KEY=...          # or ANTHROPIC_API_KEY / GEMINI_API_KEY
python llm_head.py --provider openai --model gpt-4.1 --split dev \
    --policy policies/illustrative-v1.yaml --out out/predictions_llm.jsonl
```

Outputs go to `out/` (gitignored). Cached API responses and prediction files can contain trajectory text — keep them local and never commit them.

As of 27 November 2026 the Hugging Face dataset card does not declare a license in its metadata. Check the card and organizer terms before redistributing any data.

## Tests

```bash
pip install -e ".[dev]"
pytest
# or, equivalently:
python -m unittest discover -s tests -v
```

Policy loading is fail-closed: a rule outcome (or the default) that is missing from the
`priority` list raises `ValueError`, and if an unranked outcome is ever reached at runtime
the compiler returns the most restrictive intervention (Abstain / Block) instead of the default.

### Dependability analyses

`analysis/dsn_analyses.py` enumerates all 9,240 possible risk records and, when local
AgentRisk data and saved head predictions are present, runs fault-injection and
error-direction checks. It does not call any model. From the repository root:

```bash
pip install -e .
python analysis/dsn_analyses.py
```

E1 runs with only the bundled policies. See [`analysis/README.md`](analysis/README.md)
for the optional environment variables (`AGENTRISK_DATA`, `AGENTRISK_PREDICTIONS`,
`AGENTRISK_GEMINI_CACHE`). Output is written to `analysis/results/dsn_analyses.json`.

## License

Apache License 2.0 (`LICENSE`, `NOTICE`). The AgentRisk data, starting kit, and policy text belong to the task organizers and are not covered by this license.

## Cite this

If you use this software, please cite the preprint (concept DOI, which always resolves to the latest version):

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.24619315.svg)](https://doi.org/10.5281/zenodo.24619315)

> Vallandas, S. K. (2026). *Predict-then-Compile: Deterministic Policy Compilation for Auditable, Policy-Swappable Guardrails on AI Agent Actions* (Preprint). Zenodo. https://doi.org/10.5281/zenodo.24619315

```bibtex
@misc{vallandas2026predictthencompile,
  author = {Vallandas, Sudheer Kumar},
  title  = {Predict-then-Compile: Deterministic Policy Compilation for
            Auditable, Policy-Swappable Guardrails on AI Agent Actions},
  year   = {2026},
  doi    = {10.5281/zenodo.24619315},
  url    = {https://doi.org/10.5281/zenodo.24619315},
  note   = {Preprint, version 2 (version DOI 10.5281/zenodo.24908121).
            Development-phase results only.}
}
```

A machine-readable [`CITATION.cff`](CITATION.cff) is also included; GitHub shows it under **Cite this repository**.

## Acknowledgments

AgentRisk is SemEval-2027 Task 10, organized independently of this repository. This work was carried out on personal time and equipment. AI coding and writing assistants were used in preparing the preprint and this code; the author reviews and takes responsibility for all content.
