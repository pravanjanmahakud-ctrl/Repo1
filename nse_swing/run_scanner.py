"""Layers 1+2 (no fundamentals / AI). Equivalent to `run_daily.py --skip-refresh --skip-ai`."""
from __future__ import annotations

import sys

import run_daily

if __name__ == "__main__":
    for flag in ("--skip-refresh", "--skip-ai"):
        if flag not in sys.argv:
            sys.argv.append(flag)
    raise SystemExit(run_daily.main())
