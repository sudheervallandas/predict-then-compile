# Data (not included)

This repository does **not** ship the AgentRisk dataset, starting-kit inputs, or
any predictions (development or evaluation-phase).

## How to obtain the public train/dev data

1. Shared-task page: <https://agentrisk-semeval.lovable.app/>
2. Hugging Face dataset: <https://huggingface.co/datasets/AgentRisk/agentrisk-data-2027>

```bash
# Example: download with the Hugging Face datasets library (not a repo dependency)
pip install datasets
python - <<'PY'
from datasets import load_dataset
from pathlib import Path
ds = load_dataset("AgentRisk/agentrisk-data-2027")
root = Path("data")
root.mkdir(exist_ok=True)
# The card also documents metadata/split_manifest.jsonl on the Hub.
for split in ("train", "dev"):
    ds[split].to_json(root / f"{split}.jsonl")
print("Wrote", list(root.glob("*.jsonl")))
PY
```

If the Hub layout uses a nested `data/` folder plus `metadata/split_manifest.jsonl`,
place the snapshot so that either `data/train.jsonl` and `data/dev.jsonl` exist, or
`data/data/train.jsonl` exists (the loaders accept both). Then:

```bash
export AGENTRISK_DATA=./data   # default already
python baseline_tfidf.py
```

As of 27 November 2026 the Hugging Face dataset card does **not** declare a
license in its metadata. The CodaBench terms ask participants to respect
applicable dataset licenses and terms — check the dataset card and organizer
channels before redistributing any data. Do not add dataset files to this git
repo.

The official evaluation set (10–31 January 2027) is unreleased and must not be
posted here.
