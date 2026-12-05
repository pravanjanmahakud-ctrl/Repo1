"""Data-quality checks: missing bars, stale series, unexplained jumps."""
from __future__ import annotations

from dataclasses import dataclass

import pandas as pd


@dataclass(frozen=True)
class QualityResult:
    symbol: str
    ok: bool
    reason: str = ""


def validate_history(close: pd.DataFrame, window: int, max_missing_pct: float) -> list[QualityResult]:
    """Flag symbols with > max_missing_pct missing bars in the last `window` sessions
    (counted from the first bar the symbol has inside the window) or a stale last bar."""
    out: list[QualityResult] = []
    if close.empty:
        return out
    last_session = close.index[-1]
    tail = close.tail(window)
    for sym in close.columns:
        s = tail[sym]
        first = s.first_valid_index()
        if first is None:
            out.append(QualityResult(sym, False, "no bars in validation window"))
            continue
        seg = s.loc[first:]
        missing = seg.isna().mean()
        if close[sym].last_valid_index() != last_session:
            out.append(QualityResult(sym, False, f"stale: last bar {close[sym].last_valid_index():%Y-%m-%d}"))
        elif missing > max_missing_pct:
            out.append(QualityResult(sym, False, f"{missing:.1%} missing bars"))
        else:
            out.append(QualityResult(sym, True))
    return out


def unexplained_jumps(close: pd.DataFrame, threshold: float, window: int) -> pd.DataFrame:
    """True where a single-day move larger than `threshold` happened within the trailing
    `window` sessions. No NSE price band allows > 20%, so a > 25% move is almost always an
    unadjusted split/bonus or a bad print."""
    big = (close / close.shift(1) - 1.0).abs() > threshold
    return big.astype(float).rolling(window, min_periods=1).max().fillna(0).astype(bool)
