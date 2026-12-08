# Contributing to Predict-then-Compile

Thanks for your interest. This project is small and early, so every contribution matters, including a bug report, a docs fix, or a question that shows where the README is unclear.

## Ways to help

- Pick an issue labeled [`good first issue`](https://github.com/sudheervallandas/predict-then-compile/labels/good%20first%20issue) or [`help wanted`](https://github.com/sudheervallandas/predict-then-compile/labels/help%20wanted).
- Report a bug, or a policy that loads but behaves unexpectedly.
- Add tests, examples, or documentation.
- Tell us how you used it (an issue titled "Usage report" is fine).

## Development setup

```bash
git clone https://github.com/sudheervallandas/predict-then-compile
cd predict-then-compile
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
pytest
```

Python 3.9 or later is supported. Please do not use syntax that needs a newer version in code under `predict_then_compile/` (use `from __future__ import annotations` for modern type hints).

## Ground rules

- **Open an issue first** for anything bigger than a small fix, so we agree on the approach before you write code.
- **Keep behavior deterministic.** The compiler must return the same result for the same record and policy. No randomness, no network calls, no model calls inside `predict_then_compile/policy_compiler.py` or `policy_validation.py`.
- **Fail closed.** When a policy or input is ambiguous or invalid, prefer raising an error or choosing the most restrictive outcome over silently falling back to a permissive default.
- **Add a test** for every behavior change. Tests must run without the AgentRisk dataset or API keys.
- **Bundled policies are demonstrations.** Do not copy text from the AgentRisk starting kit or any other source whose license does not allow redistribution. Do not contribute data, API responses, or evaluation-phase predictions.
- **Keep the two copies of bundled policies identical** (`policies/` and `predict_then_compile/policies/`); a test checks this.
- **Changelog.** User-visible changes get a line in `CHANGELOG.md`.

## Pull requests

1. Fork the repository and create a branch from `main`.
2. Make a focused change with tests.
3. Run `pytest`. If you touched packaging, also run `python -m build && twine check dist/*`.
4. Open a pull request and fill in the template. Link the issue it closes.

Maintainers aim to respond within a week. Small, focused pull requests are reviewed fastest.

## AI-assisted contributions

You may use AI tools, but you are responsible for the result. Please read and test what you submit, and say so in the pull request if a tool wrote a substantial part.

## Questions

Open an issue labeled `question`. For conduct concerns, see [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md).

By contributing, you agree that your contributions are licensed under the Apache License 2.0.
