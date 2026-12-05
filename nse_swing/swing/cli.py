"""Shared CLI helpers for the run_*.py entry points."""
from __future__ import annotations

import argparse
import logging
import sys

from swing.config import Settings, load_settings
from swing.data.storage import Storage
from swing.logging_setup import setup_logging


def base_parser(desc: str) -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=desc)
    p.add_argument("--demo", action="store_true",
                   help="Use the separate DEMO database with synthetic data (never real data).")
    p.add_argument("-v", "--verbose", action="store_true")
    return p


def init(args: argparse.Namespace) -> tuple[Settings, Storage]:
    s = load_settings(demo=args.demo)
    setup_logging(s.paths.logs, logging.DEBUG if args.verbose else logging.INFO)
    storage = Storage(s.db_path)
    if args.demo and not storage.scalar("SELECT COUNT(*) FROM ohlcv"):
        from swing.pipeline import seed_demo
        seed_demo(s, storage)
    return s, storage


def fail(msg: str, code: int = 2) -> None:
    logging.getLogger("swing").error(msg)
    print(f"ERROR: {msg}", file=sys.stderr)
    sys.exit(code)
