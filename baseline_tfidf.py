#!/usr/bin/env python3
"""Backward-compatible entry point. Prefer ``python -m predict_then_compile.baseline_tfidf``."""

from predict_then_compile.baseline_tfidf import main, parse_args  # noqa: F401

if __name__ == "__main__":
    main()
