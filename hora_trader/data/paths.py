"""Filesystem locations for bundled resources and per-user data."""

from __future__ import annotations

import os
import sys
from pathlib import Path


def resource_dir() -> Path:
    """Directory holding bundled data files (works under PyInstaller)."""
    base = getattr(sys, "_MEIPASS", None)
    if base:
        return Path(base) / "hora_trader" / "data"
    return Path(__file__).resolve().parent


def user_data_dir() -> Path:
    """Per-user writable directory (``%APPDATA%\\HoraTrader`` on Windows)."""
    override = os.environ.get("HORA_TRADER_HOME")
    if override:
        p = Path(override)
    elif sys.platform == "win32":
        p = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming")) / "HoraTrader"
    elif sys.platform == "darwin":
        p = Path.home() / "Library" / "Application Support" / "HoraTrader"
    else:
        p = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "HoraTrader"
    p.mkdir(parents=True, exist_ok=True)
    return p
