# Predict-then-Compile

Deterministic policy compilation for auditable, policy-swappable guardrails on AI agent actions.

A statistical **perception head** maps an agent trajectory to a typed risk record (severity, harm domains, risk drivers). A deterministic **compiler** then applies a versioned YAML policy and resolves conflicts by an explicit priority order. Every decision is returned with the rules that fired.

This is the code companion to the preprint:

> Sudheer Kumar Vallandas. *Predict-then-Compile: Deterministic Policy Compilation for Auditable, Policy-Swappable Guardrails on AI Agent Actions.* 2026. DOI: [10.5281/zenodo.24619316](https://doi.org/10.5281/zenodo.24619316).

The paper reports **development-phase results only**. Official AgentRisk (SemEval-2027 Task 10) evaluation runs **10–31 January 2027** and is not included here. Do not commit or publish evaluation-phase test predictions or test scores during that window.

**Author:** Sudheer Kumar Vallandas (`vallandassudheer@gmail.com`; ORCID: [0009-0007-6496-8618](https://orcid.org/0009-0007-6496-8618))

**Repository:** https://github.com/sudheervallandas/predict-then-compile

## What is in this repository

| Path | Role |
|---|---|
| `policy_compiler.py` | Deterministic YAML/JSON policy compiler |
| `policies/illustrative-v1.yaml` | Rule-file encoding of the organizers' development policy `illustrative-v1` (rule logic only; descriptions are the author's own; the official text is in the organizers' starting kit and is not redistributed here) |
| `policies/enterprise-strict-demo.yaml` | Hypothetical stricter policy used in the preprint’s policy-swap experiment (author-written, not an official task policy) |
| `data_utils.py` | Train/dev loaders and speech-act heuristics (expects local data; see below) |
| `baseline_tfidf.py` | Local TF-IDF + logistic-regression perception head |
| `llm_head.py` | Structured LLM head (OpenAI, Anthropic, Gemini, or a local vLLM endpoint) |
| `run_gemini_dev.py` | Gemini dev-set runner used for the preprint case study |
| `st3_metrics.py` | Local Subtask 3 Macro-F1 scorer (used if the official starting kit is absent) |

This repository does **not** contain the AgentRisk dataset, any starting-kit files (including the official `policy.md`), API keys, or any evaluation-phase predictions.

## Install

Python 3.9+ recommended.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Obtain the data (required to run the case study)

The public train (568) and development (143) splits are released by the task organizers, not in this repo.

- Task site: https://agentrisk-semeval.lovable.app/
- Dataset: https://huggingface.co/datasets/AgentRisk/agentrisk-data-2027
- Optional official starting kit (validator and `policy.md`): CodaBench Files tab, e.g. https://www.codabench.org/competitions/18674/

See `data/README.md` for a download example. Then either put `train.jsonl` and `dev.jsonl` under `./data/`, or set `AGENTRISK_DATA` to that folder. If you download the official starting kit, place it in `./starting-kit/` or set `AGENTRISK_STARTING_KIT`.

As of 27 November 2026 the Hugging Face dataset card does not declare a license in its metadata. Check the card and organizer terms before redistributing any data.

## Usage

Compile gold (or predicted) risk records under the illustrative policy:

```bash
python -c "from policy_compiler import PolicyCompiler, DEFAULT_POLICY_PATH; print(DEFAULT_POLICY_PATH)"
```

Train the local TF-IDF baseline and write a CodaBench-style `out/predictions.jsonl`:

```bash
python baseline_tfidf.py --data-root ./data --policy policies/illustrative-v1.yaml
```

Swap in the hypothetical stricter policy (no retraining):

```bash
python baseline_tfidf.py --data-root ./data --policy policies/enterprise-strict-demo.yaml
```

Run a structured LLM head (keys stay in the environment; see `.env.example`):

```bash
export OPENAI_API_KEY=...          # or ANTHROPIC_API_KEY / GEMINI_API_KEY
python llm_head.py --provider openai --model gpt-4.1 --split dev \
    --policy policies/illustrative-v1.yaml --out out/predictions_llm.jsonl
```

Gemini dev runner (the preprint case study used a frozen Gemini head; set `GEMINI_API_KEY`):

```bash
export GEMINI_API_KEY=...
python run_gemini_dev.py --model gemini-4-hydrogen
```

Outputs go to `out/` (gitignored). Cached API responses and prediction files can contain trajectory text — keep them local and never commit them.

## Tests

```bash
python -m unittest discover -s tests -v   # no dataset needed; pytest also works
```

Policy loading is fail-closed: a rule outcome (or the default) that is missing from the
`priority` list raises `ValueError`, and if an unranked outcome is ever reached at runtime
the compiler returns the most restrictive intervention (Abstain / Block) instead of the default.

## License

Apache License 2.0 (`LICENSE`, `NOTICE`). The AgentRisk data, starting kit, and policy text belong to the task organizers and are not covered by this license.

## Citation

```
@misc{vallandas2026predictthencompile,
  author = {Vallandas, Sudheer Kumar},
  title  = {Predict-then-Compile: Deterministic Policy Compilation for
            Auditable, Policy-Swappable Guardrails on AI Agent Actions},
  year   = {2026},
  doi    = {10.5281/zenodo.24619316},
  url    = {https://doi.org/10.5281/zenodo.24619316},
  note   = {Preprint. Development-phase results only.}
}
```

A machine-readable `CITATION.cff` is also included.

## Acknowledgments

AgentRisk is SemEval-2027 Task 10, organized independently of this repository. This work was carried out on personal time and equipment. AI coding and writing assistants were used in preparing the preprint and this code; the author reviews and takes responsibility for all content.
