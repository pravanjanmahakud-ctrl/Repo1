"""Price-band inference and circuit-lock detection.

A locked day is NOT simply High == Low. It is a close at the band limit (from previous close,
within 0.1 percentage point) with a tiny range and abnormally low volume, because in a locked
counter orders queue unexecuted at the limit price.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

BANDS = (2.0, 5.0, 10.0, 20.0)


def infer_band(close: pd.Series, lookback: int = 250) -> float | None:
    """Fallback band inference: smallest standard band that contains every observed move.

    Returns None ("no band", e.g. F&O stocks) when moves exceed 20%. Use NSE's band file when
    it is available; inference is only a fallback.
    """
    r = close.pct_change().abs().dropna().tail(lookback) * 100
    if r.empty:
        return None
    mx = r.max()
    for b in BANDS:
        if mx <= b + 0.05:
            return b
    return None


def locked_days(high: pd.DataFrame, low: pd.DataFrame, close: pd.DataFrame,
                volume: pd.DataFrame, band_pct: pd.Series | float,
                tol_pp: float = 0.1, max_range_pct: float = 0.005,
                vol_frac: float = 0.5, vol_window: int = 20) -> pd.DataFrame:
    """Boolean frame of circuit-locked sessions (upper or lower).

    band_pct: per-symbol band in percent (Series indexed by symbol) or a scalar. NaN band
    (no band) never flags.
    """
    if isinstance(band_pct, (int, float)):
        band = pd.Series(float(band_pct), index=close.columns)
    else:
        band = band_pct.reindex(close.columns).astype(float)
    ret_pp = (close / close.shift(1) - 1.0).abs() * 100.0
    at_limit = ret_pp.ge(band - tol_pp, axis=1) & ret_pp.le(band + tol_pp, axis=1)
    tiny_range = (high - low) / close < max_range_pct
    med_vol = volume.rolling(vol_window, min_periods=5).median().shift(1)
    low_vol = volume < vol_frac * med_vol
    out = at_limit & tiny_range & low_vol
    out = out.fillna(False).astype(bool)
    return out & band.notna()
