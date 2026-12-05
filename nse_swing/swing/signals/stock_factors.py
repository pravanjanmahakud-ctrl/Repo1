"""Layer 2 factors, price-based hard filters and setup classification as wide frames.

All frames are dates x symbols, computed with backward-looking windows only, so the value at
date T can be used for orders placed for T+1 and the backtest replays exactly the live logic.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from swing.config import ScannerConfig, SetupConfig
from swing.data.panel import Panel
from swing.data.quality import unexplained_jumps
from swing.signals.circuit import infer_band, locked_days
from swing.signals.indicators import (atr, clv, close_position, ema, roc, sma, slope_pct,
                                      xs_percentile)
from swing.signals.regime import market_series

SETUP_NONE, SETUP_BREAKOUT, SETUP_BREAKOUT_FRESH, SETUP_PULLBACK = 0, 1, 2, 3
SETUP_NAMES = {SETUP_NONE: "NONE", SETUP_BREAKOUT: "BREAKOUT",
               SETUP_BREAKOUT_FRESH: "BREAKOUT_FRESH", SETUP_PULLBACK: "PULLBACK"}

FILTER_ORDER = ("price", "history", "turnover", "locked_circuit", "trend", "near_52wh",
                "delivery", "data_anomaly")


@dataclass
class StockSignals:
    filters: dict[str, pd.DataFrame]          # name -> bool frame (True = passes)
    passed: pd.DataFrame                      # all price filters pass
    extended: pd.DataFrame
    factors: dict[str, pd.DataFrame]          # 0-100 factor scores
    score: pd.DataFrame                       # L2 composite 0-100
    rs_pct: pd.DataFrame
    tightness: pd.DataFrame                   # range7 / ATR14 (lower = tighter)
    setup: pd.DataFrame                       # int codes
    trigger: pd.DataFrame                     # stop-buy trigger or limit-zone high
    limit_low: pd.DataFrame                   # limit zone low for BREAKOUT_FRESH (NaN otherwise)
    stop: pd.DataFrame
    validity: pd.DataFrame
    atr14: pd.DataFrame
    ema10: pd.DataFrame
    ema20: pd.DataFrame
    ema50: pd.DataFrame
    high52: pd.DataFrame
    swing_low20: pd.DataFrame
    median_turnover: pd.DataFrame
    deliv_pct5: pd.DataFrame
    delivery_available: bool
    raw: dict[str, pd.DataFrame] = field(default_factory=dict)


def _ratio_of_sums(x: pd.DataFrame, up: pd.DataFrame, down: pd.DataFrame, n: int) -> pd.DataFrame:
    u = x.where(up, 0.0).rolling(n, min_periods=int(n * 0.8)).sum()
    d = x.where(down, 0.0).rolling(n, min_periods=int(n * 0.8)).sum()
    return u / d.replace(0, np.nan)


def _weighted(parts: dict[str, pd.DataFrame], weights: dict[str, float]) -> pd.DataFrame:
    """Cell-wise weighted mean that renormalizes over non-NaN parts."""
    num = None
    den = None
    for k, w in weights.items():
        p = parts.get(k)
        if p is None:
            continue
        num = p.fillna(0) * w if num is None else num + p.fillna(0) * w
        den = p.notna() * w if den is None else den + p.notna() * w
    return num / den.replace(0, np.nan)


def compute_stock_signals(panel: Panel, cfg: ScannerConfig, scfg: SetupConfig,
                          bands: pd.Series | None = None) -> StockSignals:
    c, h, lo, v = panel.close, panel.high, panel.low, panel.volume_avg
    e10, e20, e50, e200 = ema(c, 10), ema(c, 20), ema(c, 50), ema(c, 200)
    a14 = atr(h, lo, c, 14)
    a10, a50 = atr(h, lo, c, 10), atr(h, lo, c, 50)
    high52 = h.rolling(252, min_periods=200).max()
    vol50_prev = sma(v, 50).shift(1)
    ret1 = c.pct_change(fill_method=None)
    up, down = ret1 > 0, ret1 < 0

    # ------------------------------------------------------------------ hard filters
    med_turn = panel.turnover.rolling(cfg.turnover_window, min_periods=int(cfg.turnover_window * 0.75)).median()
    if bands is None or bands.empty:
        band_pct = pd.Series({s: infer_band(c[s]) for s in c.columns}, dtype=float)
    else:
        band_pct = pd.to_numeric(bands.reindex(c.columns), errors="coerce")
    locked = locked_days(h, lo, c, panel.volume, band_pct)
    n_locked = locked.astype(float).rolling(cfg.locked_window, min_periods=1).sum()

    dp = panel.deliv_pct
    dp5 = dp.rolling(5, min_periods=3).mean()
    dp_med = dp.rolling(cfg.delivery_median_window, min_periods=20).median()
    floor = np.minimum(dp_med, cfg.min_delivery_pct)
    delivery_ok = (dp5 >= floor) | dp5.isna() | dp_med.isna()

    filters = {
        "price": c >= cfg.min_price,
        "history": c.notna().cumsum() >= cfg.min_bars,
        "turnover": med_turn >= cfg.min_median_turnover_cr * 1e7,
        "locked_circuit": n_locked < cfg.max_locked_days,
        "trend": (c > e50) & (e50 > e200) & (slope_pct(e200, cfg.ema200_slope_window) >= 0),
        "near_52wh": c >= cfg.min_close_to_52wh * high52,
        "delivery": delivery_ok,
        "data_anomaly": ~unexplained_jumps(c, cfg.anomaly_move_pct, cfg.anomaly_window),
    }
    passed = c.notna()
    for f in filters.values():
        passed = passed & f.fillna(False)
    extended = ((c / e20 - 1) > cfg.extended_ema20_pct) | (roc(c, 5) > cfg.extended_5d_ret)

    # ------------------------------------------------------------------ factors
    mkt, _ = market_series(panel)
    rs_raw = None
    for n, w in cfg.rs_horizons:
        part = (roc(c, n)).sub(roc(mkt, n), axis=0) * w
        rs_raw = part if rs_raw is None else rs_raw + part
    rs_pct = xs_percentile(rs_raw, passed)
    rs_masked = rs_raw.where(passed)
    ind_med = rs_masked.T.groupby(panel.industry.reindex(c.columns)).median().T
    ind_by_sym = pd.DataFrame({s: ind_med[panel.industry.get(s, "Unknown")]
                               if panel.industry.get(s, "Unknown") in ind_med else np.nan
                               for s in c.columns}, index=c.index)
    ind_pct = xs_percentile(ind_by_sym, passed)
    ws, wi = cfg.rs_stock_industry_mix
    f_rs = (ws * rs_pct + wi * ind_pct.fillna(50.0)).where(passed)

    dq = panel.deliv_qty
    acc_parts = {
        "updown_volume": xs_percentile(_ratio_of_sums(v, up, down, 50), passed),
        "delivery_updown": xs_percentile(_ratio_of_sums(dq, up, down, 20), passed),
        "delivery_ratio": xs_percentile(sma(dq, 5) / sma(dq, 20), passed),
        "clv": xs_percentile(sma(clv(h, lo, c), 20), passed),
    }
    acc = _weighted(acc_parts, cfg.accum_mix)
    dist = ((ret1 < cfg.distribution_drop) & (v > vol50_prev)).astype(float) \
        .rolling(cfg.distribution_window, min_periods=1).sum()
    penalty = (dist - cfg.distribution_free).clip(lower=0) * cfg.distribution_penalty
    f_acc = (acc - penalty).clip(0, 100).where(passed)

    range10 = h.rolling(10).max() - lo.rolling(10).min()
    trend_parts = {
        "align": xs_percentile(((e10 > e20) & (e20 > e50)).astype(float).where(c.notna()), passed),
        "slope": xs_percentile(slope_pct(e50, 10), passed),
        "atr_ratio": xs_percentile(-(a10 / a50), passed),
        "range": xs_percentile(-(range10 / a14), passed),
        "dryup": xs_percentile(-(sma(v, 5, 0.6) / sma(v, 50)), passed),
    }
    f_trend = _weighted(trend_parts, {k: 1.0 for k in trend_parts}).where(passed)

    prox = c / high52
    prox_score = ((prox - cfg.prox_zero) / (cfg.prox_full - cfg.prox_zero) * 100).clip(0, 100)
    new_high_vol = (h >= high52) & (v >= cfg.new_high_volume_mult * vol50_prev)
    f_prox = prox_score.mask(new_high_vol, 100.0).where(passed)

    factors = {"relative_strength": f_rs, "accumulation": f_acc,
               "trend_contraction": f_trend, "high_proximity": f_prox}
    score = _weighted(factors, cfg.weights).where(passed)

    # ------------------------------------------------------------------ setups
    pivot = h.rolling(scfg.pivot_lookback, min_periods=scfg.pivot_lookback).max()
    prior_pivot = pivot.shift(1)
    base_low = lo.rolling(scfg.base_lookback, min_periods=scfg.base_lookback).min()
    depth = 1 - base_low / pivot
    low7 = lo.rolling(scfg.tight_lookback, min_periods=scfg.tight_lookback).min()
    range7 = h.rolling(scfg.tight_lookback, min_periods=scfg.tight_lookback).max() - low7
    tightness = range7 / a14
    tight = tightness <= scfg.tight_atr_mult

    pending = (depth <= scfg.max_base_depth) & tight & (c <= pivot) & \
              (c >= pivot * (1 - scfg.near_pivot_pct))
    fresh = (c > prior_pivot) & (v >= scfg.breakout_volume_mult * vol50_prev) & \
            (close_position(h, lo, c) >= scfg.breakout_close_position) & \
            (tightness.shift(1) <= scfg.tight_atr_mult) & (depth.shift(1) <= scfg.max_base_depth)
    near_ema = ((lo - e20).abs() <= scfg.pullback_ema_tolerance_atr * a14) | \
               ((lo - e50).abs() <= scfg.pullback_ema_tolerance_atr * a14)
    pullback = near_ema & (sma(v, 5, 0.6) < sma(v, 20)) & (c >= scfg.pullback_min_to_52wh * high52) & \
               (c > e50)

    setup = pd.DataFrame(SETUP_NONE, index=c.index, columns=c.columns)
    setup = setup.mask(pullback.fillna(False), SETUP_PULLBACK)
    setup = setup.mask(pending.fillna(False), SETUP_BREAKOUT)
    setup = setup.mask(fresh.fillna(False), SETUP_BREAKOUT_FRESH)

    tb, sb = scfg.trigger_buffer_atr, scfg.stop_buffer_atr
    pb_low = lo.rolling(scfg.pullback_stop_lookback, min_periods=scfg.pullback_stop_lookback).min()
    trigger = pd.DataFrame(np.nan, index=c.index, columns=c.columns)
    trigger = trigger.mask(setup == SETUP_PULLBACK, h + tb * a14)
    trigger = trigger.mask(setup == SETUP_BREAKOUT, pivot + tb * a14)
    trigger = trigger.mask(setup == SETUP_BREAKOUT_FRESH, prior_pivot + scfg.chase_limit_atr * a14)
    limit_low = prior_pivot.where(setup == SETUP_BREAKOUT_FRESH)
    stop = pd.DataFrame(np.nan, index=c.index, columns=c.columns)
    stop = stop.mask(setup == SETUP_PULLBACK, pb_low - sb * a14)
    stop = stop.mask(setup == SETUP_BREAKOUT, low7 - sb * a14)
    stop = stop.mask(setup == SETUP_BREAKOUT_FRESH, low7.shift(1) - sb * a14)
    validity = pd.DataFrame(0, index=c.index, columns=c.columns)
    validity = validity.mask(setup == SETUP_PULLBACK, scfg.pullback_validity)
    validity = validity.mask(setup.isin([SETUP_BREAKOUT, SETUP_BREAKOUT_FRESH]), scfg.breakout_validity)

    return StockSignals(
        filters=filters, passed=passed, extended=extended.fillna(False), factors=factors,
        score=score, rs_pct=rs_pct, tightness=tightness, setup=setup, trigger=trigger,
        limit_low=limit_low, stop=stop, validity=validity, atr14=a14, ema10=e10, ema20=e20,
        ema50=e50, high52=high52, swing_low20=lo.rolling(20, min_periods=20).min(),
        median_turnover=med_turn, deliv_pct5=dp5, delivery_available=panel.has_delivery(),
        raw={"rs_raw": rs_raw, "distribution_days": dist, "band_pct": band_pct.to_frame("band").T})


def grade_candidates(df: pd.DataFrame, scfg: SetupConfig) -> pd.Series:
    """A if score >= threshold, RS percentile >= threshold and tightness in the best tercile of
    today's candidates; else B."""
    if df.empty:
        return pd.Series(dtype=object)
    cut = df["tightness"].quantile(1 / 3)
    a = (df["score"] >= scfg.grade_a_min_score) & (df["rs_pct"] >= scfg.grade_a_min_rs_pct) & \
        (df["tightness"] <= cut)
    return pd.Series(np.where(a, "A", "B"), index=df.index)
