"""Layers 1-3 on cached data: `python run_analysis.py --scan-and-analyze`."""
from __future__ import annotations

import sys

import run_daily

if __name__ == "__main__":
    if "--scan-and-analyze" in sys.argv:
        sys.argv.remove("--scan-and-analyze")
    if "--skip-refresh" not in sys.argv:
        sys.argv.append("--skip-refresh")
    raise SystemExit(run_daily.main())
