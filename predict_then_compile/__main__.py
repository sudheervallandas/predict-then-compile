"""Allow `python -m predict_then_compile`."""

from .cli import main

if __name__ == "__main__":
    raise SystemExit(main())
