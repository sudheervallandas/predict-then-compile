# Dependability analyses

`dsn_analyses.py` enumerates the finite risk-record space and, when local
files are present, reuses saved perception-head outputs. It does not call
any model. The measurements support the DSN 2027 Industry Track draft and
the version-2 correction of the preprint (the alternative policy is not
strictly stricter: over all 9,240 possible records it loosens 143
severity-1 security decisions).

## Run

From the repository root, with the package installed:

```bash
pip install -e .
python analysis/dsn_analyses.py
```

E1 (exhaustive policy verification) runs with only the bundled policies.
The later analyses need local inputs, set as environment variables:

| Variable | Used by | Contents |
|---|---|---|
| `AGENTRISK_DATA` | E2, E3, E4 | Public AgentRisk train/dev splits (see the repository README) |
| `AGENTRISK_PREDICTIONS` | E2 on predicted records, E3, and E4 if present | Directory with `predictions_full.jsonl` (TF-IDF head) and `predictions_gemini_v2_full.jsonl` |
| `AGENTRISK_GEMINI_CACHE` | E5 | Path to the saved Gemini call log, `gemini_dev_cache.jsonl` |

Prediction and cache files are not in this repository. Analyses whose
inputs are missing are skipped. Output is written to
`analysis/results/dsn_analyses.json`.

E4 latency numbers depend on the machine; the checked-in JSON records a
run from 5 December 2026. E1 and the gold-record half of E2 are
deterministic and should match that file.
