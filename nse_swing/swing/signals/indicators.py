"""Backward-looking indicator primitives. Every function here uses data up to and including
row t to produce row t (no centred windows, no negative shifts)."""
from __future__ import annotations

import numpy as np
import pandas as pd

Frame = pd.DataFrame | pd.Series


def ema(x: Frame, span: int) -> Frame:
    return x.ewm(span=span, adjust=False, min_periods=span).mean()


def sma(x: Frame, n: int, min_frac: float = 0.8) -> Frame:
    return x.rolling(n, min_periods=max(1, int(n * min_frac))).mean()


def true_range(high: Frame, low: Frame, close: Frame) -> Frame:
    prev = close.shift(1)
    a = high - low
    b = (high - prev).abs()
    c = (low - prev).abs()
    if isinstance(a, pd.DataFrame):
        return np.maximum(np.maximum(a, b), c).where(a.notna())
    return pd.concat([a, b, c], axis=1).max(axis=1, skipna=False).where(a.notna())


def atr(high: Frame, low: Frame, close: Frame, n: int) -> Frame:
    """Wilder ATR (RMA of true range)."""
    tr = true_range(high, low, close)
    return tr.ewm(alpha=1.0 / n, adjust=False, min_periods=n).mean()


def roc(x: Frame, n: int) -> Frame:
    return x / x.shift(n) - 1.0


def slope_pct(x: Frame, n: int) -> Frame:
    """Percent change of a (moving-average) series over n sessions."""
    return x / x.shift(n) - 1.0


def linear_map(x: Frame | float, lo: float, hi: float) -> Frame | float:
    """Map lo->0, hi->100 linearly and clip. If lo > hi the mapping is inverted."""
    y = (x - lo) / (hi - lo) * 100.0
    if isinstance(y, (pd.Series, pd.DataFrame)):
        return y.clip(0, 100)
    return float(min(100.0, max(0.0, y)))


def rolling_percentile(x: pd.Series, window: int, min_periods: int | None = None) -> pd.Series:
    """Fraction (0-1) of the trailing window (inclusive) that is <= the current value."""
    mp = min_periods or window

    def pct(a: np.ndarray) -> float:
        return float((a <= a[-1]).mean())

    return x.rolling(window, min_periods=mp).apply(pct, raw=True)


def rolling_z(x: pd.Series, window: int, min_periods: int) -> pd.Series:
    m = x.rolling(window, min_periods=min_periods).mean()
    s = x.rolling(window, min_periods=min_periods).std()
    return (x - m) / s.replace(0, np.nan)


def clv(high: Frame, low: Frame, close: Frame) -> Frame:
    """Close location value in [-1, 1]; 0 when the range is zero."""
    rng = (high - low)
    v = ((close - low) - (high - close)) / rng.where(rng > 0)
    return v.fillna(0.0).where(close.notna())


def close_position(high: Frame, low: Frame, close: Frame) -> Frame:
    """Where the close sits in the day's range, 0 (low) .. 1 (high)."""
    rng = (high - low)
    return ((close - low) / rng.where(rng > 0)).fillna(0.5).where(close.notna())


def xs_percentile(df: pd.DataFrame, mask: pd.DataFrame | None = None) -> pd.DataFrame:
    """Cross-sectional percentile rank (0-100) per row, only among `mask`-True cells."""
    x = df.where(mask) if mask is not None else df
    return x.rank(axis=1, pct=True) * 100.0
