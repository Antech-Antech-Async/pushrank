"""Allow `python -m pushrank ...` invocation."""

from pushrank.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
