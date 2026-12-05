"""Layer 1: market regime (deployment) gate.

Every signal is a 0-100 time series computed only from data up to and including date T; the
value at T is used for decisions executed from T+1 open. The same functions feed the live gate
and the backtest.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import yaml

from swing.config import GateConfig
from swing.data.panel import Panel
from swing.signals.indicators import (ema, linear_map, roc, rolling_percentile, rolling_z, sma,
                                      slope_pct)

ZONES = ("DEFENSIVE", "REDUCED", "FULL")
SIGNALS = ("index_trend", "breadth", "breakout_follow_through", "volatility", "risk_appetite",
           "flows_fx")

DESCRIPTIONS = {
    "index_trend": "Nifty 500 vs its 50/200-DMA and their slopes",
    "breadth": "% of Nifty 500 above 200/50-DMA and net new 52-week highs",
    "breakout_follow_through": "Share of recent 50-day-high breakouts still holding 5 sessions later",
    "volatility": "India VIX level percentile and velocity",
    "risk_appetite": "Equal-weight Nifty 500 vs Nifty 50 (broad participation)",
    "flows_fx": "10-day FII cash flow z-score and USD/INR trend",
    "pcr": "Nifty option-chain PCR (information only)",
}


# --------------------------------------------------------------------------- helpers
def equal_weight_index(close: pd.DataFrame) -> pd.Series:
    """Median-constituent daily return, compounded. Robust to a few bad prints."""
    r = close.pct_change(fill_method=None).median(axis=1).fillna(0.0)
    return (1.0 + r).cumprod() * 100.0


def market_series(panel: Panel) -> tuple[pd.Series, str]:
    """Nifty 500 close, or the equal-weight constituent index if the index feed is missing."""
    s = panel.index_close("NIFTY500")
    if s.notna().sum() >= 0.9 * len(s) and len(s) > 0:
        return s.ffill(), "NIFTY500"
    return equal_weight_index(panel.close), "EW_NIFTY500_PROXY"


def zone_of(score: float, cfg: GateConfig) -> int:
    if score >= cfg.full_threshold:
        return 2
    if score >= cfg.reduced_threshold:
        return 1
    return 0


# --------------------------------------------------------------------------- signals
def index_trend(mkt: pd.Series, cfg: GateConfig) -> pd.Series:
    d50, d200 = sma(mkt, 50, 1.0), sma(mkt, 200, 1.0)
    p = cfg.trend_points
    score = ((mkt > d50) * p["above_50"] + (mkt > d200) * p["above_200"]
             + (d50 > d200) * p["dma50_gt_200"] + (slope_pct(d200, 20) > 0) * p["slope200"]
             + (slope_pct(d50, 10) > 0) * p["slope50"]).astype(float)
    return score.where(d200.notna() & slope_pct(d200, 20).notna())


def breadth_components(close: pd.DataFrame, min_names: int = 50) -> pd.DataFrame:
    d200 = sma(close, 200, 1.0)
    d50 = sma(close, 50, 1.0)
    v200 = d200.notna() & close.notna()
    v50 = d50.notna() & close.notna()
    pct200 = ((close > d200) & v200).sum(axis=1) / v200.sum(axis=1).replace(0, np.nan) * 100
    pct50 = ((close > d50) & v50).sum(axis=1) / v50.sum(axis=1).replace(0, np.nan) * 100
    prior_max = close.rolling(252, min_periods=200).max().shift(1)
    prior_min = close.rolling(252, min_periods=200).min().shift(1)
    vh = prior_max.notna() & close.notna()
    nh = ((close > prior_max) & vh).sum(axis=1)
    nl = ((close < prior_min) & vh).sum(axis=1)
    nhnl = (nh - nl) / vh.sum(axis=1).replace(0, np.nan) * 100
    out = pd.DataFrame({"pct_above_200": pct200.where(v200.sum(axis=1) >= min_names),
                        "pct_above_50": pct50.where(v50.sum(axis=1) >= min_names),
                        "nhnl_pct": nhnl.where(vh.sum(axis=1) >= min_names)})
    out["nhnl_10d"] = out["nhnl_pct"].rolling(10, min_periods=10).mean()
    return out


def breadth(comp: pd.DataFrame, cfg: GateConfig) -> pd.Series:
    a, b, c = cfg.breadth_mix
    return (a * linear_map(comp["pct_above_200"], cfg.breadth_200_lo, cfg.breadth_200_hi)
            + b * linear_map(comp["pct_above_50"], cfg.breadth_50_lo, cfg.breadth_50_hi)
            + c * linear_map(comp["nhnl_10d"], cfg.nhnl_lo, cfg.nhnl_hi))


def follow_through(close: pd.DataFrame, high: pd.DataFrame, cfg: GateConfig) -> tuple[pd.Series, pd.Series]:
    """Success rate of breakouts dated T-(window+horizon) .. T-(horizon+1).

    Outcome of an event at t0 is close[t0+h] >= close[t0]; with t0 <= T-h-1 that outcome is
    known by T-1, so the value at T uses no future data.
    """
    h = cfg.ft_horizon
    prior_high = high.rolling(cfg.ft_lookback_high, min_periods=cfg.ft_lookback_high).max().shift(1)
    event = (close > prior_high) & prior_high.notna()
    success = event & (close.shift(-h) >= close)
    lag = h + 1
    n_events = event.sum(axis=1).shift(lag).rolling(cfg.ft_window, min_periods=cfg.ft_window).sum()
    n_success = success.sum(axis=1).shift(lag).rolling(cfg.ft_window, min_periods=cfg.ft_window).sum()
    rate = n_success / n_events.replace(0, np.nan)
    score = linear_map(rate, cfg.ft_lo, cfg.ft_hi).where(n_events >= cfg.ft_min_events)
    return score, rate


def volatility(vix: pd.Series, cfg: GateConfig) -> tuple[pd.Series, pd.Series, pd.Series]:
    pct = rolling_percentile(vix, cfg.vix_pct_window, min_periods=cfg.vix_pct_window // 2)
    lo_adj, hi_adj, ex_adj = cfg.vix_adj
    adj = pd.Series(0.0, index=vix.index)
    adj = adj.mask(vix < cfg.vix_low, lo_adj).mask(vix > cfg.vix_high, hi_adj).mask(vix > cfg.vix_extreme, ex_adj)
    level = (100.0 - pct * 100.0 + adj).clip(0, 100)
    ratio = ema(vix, cfg.vix_ema_fast) / ema(vix, cfg.vix_ema_slow)
    ratio_score = linear_map(ratio, cfg.vix_ratio_bad, cfg.vix_ratio_good)
    roc_pct = rolling_percentile(roc(vix, cfg.vix_roc_window), cfg.vix_pct_window,
                                 min_periods=cfg.vix_pct_window // 2)
    velocity = 0.5 * ratio_score + 0.5 * (100.0 - roc_pct * 100.0)
    a, b = cfg.vol_mix
    return (a * level + b * velocity), level, velocity


def risk_appetite(ew: pd.Series, nifty50: pd.Series, cfg: GateConfig) -> pd.Series:
    ratio = ew / nifty50
    z20 = rolling_z(roc(ratio, 20), cfg.z_window, cfg.z_min_periods)
    z63 = rolling_z(roc(ratio, 63), cfg.z_window, cfg.z_min_periods)
    z = pd.concat([z20, z63], axis=1).mean(axis=1, skipna=False)
    return (50.0 + cfg.z_scale * z).clip(0, 100)


def flows_fx(fii: pd.Series, usdinr: pd.Series, dates: pd.DatetimeIndex,
             cfg: GateConfig) -> tuple[pd.Series, pd.Series]:
    """Returns (score, fii_available flag)."""
    fx_z = -rolling_z(roc(usdinr.ffill(), cfg.fx_roc_window), cfg.z_window, cfg.z_min_periods)
    fx_score = (50.0 + cfg.z_scale * fx_z).clip(0, 100)
    if fii is None or fii.empty:
        return fx_score, pd.Series(False, index=dates)
    f = fii.reindex(dates)
    cum = f.rolling(cfg.fii_window, min_periods=cfg.fii_window).sum()
    hist = f.notna().cumsum()
    fz = rolling_z(cum, cfg.z_window, cfg.fii_min_history)
    fii_score = (50.0 + cfg.z_scale * fz).clip(0, 100)
    ok = (hist >= cfg.fii_min_history) & fii_score.notna()
    blended = (0.5 * fii_score + 0.5 * fx_score).where(ok, fx_score)
    return blended, ok


def pcr_score(pcr: float | None, cfg: GateConfig) -> float | None:
    """Information-only score: 100 inside the best band, falling linearly to 0 at the bad edges."""
    if pcr is None:
        return None
    lo_best, hi_best = cfg.pcr_best
    lo_bad, hi_bad = cfg.pcr_bad
    if lo_best <= pcr <= hi_best:
        return 100.0
    if pcr < lo_best:
        return float(linear_map(pcr, lo_bad, lo_best))
    return float(linear_map(pcr, hi_bad, hi_best))


# --------------------------------------------------------------------------- composite
@dataclass
class RegimeFrame:
    scores: pd.DataFrame                 # date x signal (0-100, NaN = unavailable)
    details: pd.DataFrame                # supporting raw values
    composite: pd.Series
    smoothed: pd.Series
    zone: pd.Series                      # "FULL" / "REDUCED" / "DEFENSIVE"
    shock: pd.Series
    market_source: str
    fii_available: pd.Series


def compute_signals(panel: Panel, cfg: GateConfig) -> tuple[pd.DataFrame, pd.DataFrame, str, pd.Series]:
    mkt, src = market_series(panel)
    ew = equal_weight_index(panel.close)
    vix = panel.index_close("INDIAVIX")
    n50 = panel.index_close("NIFTY50")
    comp = breadth_components(panel.close)
    ft_score, ft_rate = follow_through(panel.close, panel.high, cfg)
    vol, vlevel, vvel = volatility(vix, cfg) if vix.notna().sum() > cfg.vix_pct_window // 2 else (
        pd.Series(np.nan, index=panel.dates),) * 3
    ra = risk_appetite(ew, n50, cfg) if n50.notna().sum() > 130 else pd.Series(np.nan, index=panel.dates)
    usd = panel.index_close("USDINR")
    if usd.notna().sum() > 130:
        ff, fii_ok = flows_fx(panel.fii, usd, panel.dates, cfg)
    else:
        ff, fii_ok = pd.Series(np.nan, index=panel.dates), pd.Series(False, index=panel.dates)
    scores = pd.DataFrame({
        "index_trend": index_trend(mkt, cfg),
        "breadth": breadth(comp, cfg),
        "breakout_follow_through": ft_score,
        "volatility": vol,
        "risk_appetite": ra,
        "flows_fx": ff,
    }, index=panel.dates)
    details = pd.concat([comp, pd.DataFrame({
        "market": mkt, "nifty50": n50, "vix": vix, "vix_level_score": vlevel,
        "vix_velocity_score": vvel, "ft_success_rate": ft_rate, "usdinr": usd,
    }, index=panel.dates)], axis=1)
    return scores, details, src, fii_ok


def composite_score(scores: pd.DataFrame, weights: dict[str, float]) -> pd.Series:
    """Weighted mean over available signals; weights renormalize when a signal is NaN."""
    w = pd.Series({k: v for k, v in weights.items() if k in scores.columns and v > 0})
    s = scores[w.index]
    avail = s.notna()
    num = (s.fillna(0) * w).sum(axis=1)
    den = (avail * w).sum(axis=1)
    return (num / den.replace(0, np.nan)).where(den >= 0.5 * w.sum())


def shock_series(mkt: pd.Series, vix: pd.Series, cfg: GateConfig) -> pd.Series:
    drop = mkt.pct_change(fill_method=None) <= cfg.shock_index_drop
    spike = vix.pct_change(fill_method=None) >= cfg.shock_vix_jump
    return (drop.fillna(False) | spike.fillna(False)).astype(bool)


def assign_zones(smoothed: pd.Series, shock: pd.Series, cfg: GateConfig) -> pd.Series:
    """Asymmetric hysteresis: upgrade after `upgrade_confirm_days` consecutive closes in a higher
    zone, downgrade after `downgrade_confirm_days`; a shock day drops one zone immediately."""
    out: list[str | None] = []
    state: int | None = None
    up = down = 0
    for t, v in smoothed.items():
        if pd.isna(v):
            out.append(ZONES[state] if state is not None else None)
            continue
        cand = zone_of(float(v), cfg)
        if state is None:
            state = cand
        elif bool(shock.get(t, False)):
            state = max(0, state - 1)
            up = down = 0
        elif cand > state:
            up += 1
            down = 0
            if up >= cfg.upgrade_confirm_days:
                state, up = cand, 0
        elif cand < state:
            down += 1
            up = 0
            if down >= cfg.downgrade_confirm_days:
                state, down = cand, 0
        else:
            up = down = 0
        out.append(ZONES[state])
    return pd.Series(out, index=smoothed.index, dtype=object)


def zones_from_scores(scores: pd.DataFrame, shock: pd.Series, cfg: GateConfig,
                      weights: dict[str, float] | None = None) -> tuple[pd.Series, pd.Series, pd.Series]:
    comp = composite_score(scores, weights or cfg.weights)
    smoothed = comp.ewm(span=cfg.smoothing_span, adjust=False, min_periods=1).mean().where(comp.notna())
    return comp, smoothed, assign_zones(smoothed, shock, cfg)


def compute_regime(panel: Panel, cfg: GateConfig, weights: dict[str, float] | None = None) -> RegimeFrame:
    scores, details, src, fii_ok = compute_signals(panel, cfg)
    mkt = details["market"]
    shock = shock_series(mkt, details["vix"], cfg)
    comp, smoothed, zone = zones_from_scores(scores, shock, cfg, weights)
    return RegimeFrame(scores, details, comp, smoothed, zone, shock, src, fii_ok)


# --------------------------------------------------------------------------- live gate output
@dataclass
class GateResult:
    as_of: str
    composite: float | None
    smoothed: float | None
    zone: str
    base_multiplier: float
    multiplier: float
    signals: dict[str, dict[str, Any]]
    contributors_positive: list[str]
    contributors_negative: list[str]
    flags: list[str] = field(default_factory=list)
    events: list[str] = field(default_factory=list)
    governor: dict[str, Any] = field(default_factory=dict)
    market_source: str = "NIFTY500"
    data_as_of: dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return self.__dict__.copy()


def load_events(path: Path) -> list[dict[str, Any]]:
    """User-maintained events.yaml. Lenient: a malformed file never crashes the app."""
    if not path.exists():
        return []
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError:
        return []
    out = []
    for item in data.get("events", []) or []:
        try:
            out.append({"date": pd.Timestamp(str(item["date"])).date(), "name": str(item.get("name", "event"))})
        except (KeyError, ValueError, TypeError):
            continue
    return out


def upcoming_events(events: list[dict[str, Any]], window_dates: list[date]) -> list[str]:
    ws = set(window_dates)
    return [f"{e['name']} on {e['date']:%d-%b-%Y}" for e in events if e["date"] in ws]


def build_gate_result(rf: RegimeFrame, cfg: GateConfig, pcr: float | None = None,
                      events: list[str] | None = None, governor: dict[str, Any] | None = None,
                      data_as_of: dict[str, str] | None = None) -> GateResult:
    t = rf.scores.index[-1]
    row = rf.scores.loc[t]
    signals: dict[str, dict[str, Any]] = {}
    for name in SIGNALS:
        v = row.get(name)
        status = "OK" if pd.notna(v) else "UNAVAILABLE"
        if name == "flows_fx" and pd.notna(v) and not bool(rf.fii_available.loc[t]):
            status = "SHORT_HISTORY"
        signals[name] = {"score": None if pd.isna(v) else round(float(v), 1), "status": status,
                         "weight": cfg.weights.get(name, 0.0), "description": DESCRIPTIONS[name]}
    ps = pcr_score(pcr, cfg)
    signals["pcr"] = {"score": None if ps is None else round(ps, 1),
                      "status": "INFO_ONLY" if pcr is not None else "UNAVAILABLE",
                      "weight": 0.0, "value": pcr, "description": DESCRIPTIONS["pcr"]}

    d = rf.details.loc[t]
    plain = {
        "index_trend": lambda s: f"Index trend {s:.0f}/100 (Nifty 500 vs 50/200-DMA and slopes)",
        "breadth": lambda s: f"Breadth {s:.0f}: {d['pct_above_200']:.0f}% of Nifty 500 above 200-DMA",
        "breakout_follow_through": lambda s: f"Breakout follow-through {s:.0f}: {d['ft_success_rate']:.0%} of recent breakouts held",
        "volatility": lambda s: f"Volatility {s:.0f}: India VIX {d['vix']:.1f}",
        "risk_appetite": lambda s: f"Risk appetite {s:.0f}: broad market vs Nifty 50",
        "flows_fx": lambda s: f"Flows/FX {s:.0f}",
    }
    avail = [(n, signals[n]["score"]) for n in SIGNALS if signals[n]["score"] is not None]
    pos = sorted(avail, key=lambda x: -x[1])[:2]
    neg = sorted(avail, key=lambda x: x[1])[:2]

    def describe(n: str, s: float) -> str:
        try:
            return plain[n](s)
        except (ValueError, TypeError, KeyError):
            return f"{n} {s:.0f}"

    flags = []
    missing = [n for n in SIGNALS if signals[n]["score"] is None]
    if missing:
        flags.append("Unavailable (weights renormalized): " + ", ".join(missing))
    if rf.market_source != "NIFTY500":
        flags.append("Nifty 500 index feed missing: using equal-weight constituent proxy")
    n50 = d.get("nifty50")
    n50_d50 = sma(rf.details["nifty50"], 50, 1.0).loc[t] if "nifty50" in rf.details else np.nan
    if pd.notna(n50) and pd.notna(n50_d50) and pd.notna(d["pct_above_50"]):
        if n50 > n50_d50 and d["pct_above_50"] < 50 - cfg.divergence_flag_pp:
            flags.append(f"Narrow market: Nifty 50 above its 50-DMA but only {d['pct_above_50']:.0f}% "
                         "of Nifty 500 above theirs")
        elif n50 < n50_d50 and d["pct_above_50"] > 50 + cfg.divergence_flag_pp:
            flags.append(f"Positive divergence: Nifty 50 below its 50-DMA while {d['pct_above_50']:.0f}% "
                         "of Nifty 500 are above theirs")
    if bool(rf.shock.loc[t]):
        flags.append("Shock day: zone dropped immediately")

    zone = str(rf.zone.loc[t]) if rf.zone.loc[t] is not None else "DEFENSIVE"
    base = cfg.multipliers[zone]
    mult = base
    ev = events or []
    if ev and mult > cfg.event_multiplier_cap:
        mult = cfg.event_multiplier_cap
        flags.append(f"Scheduled event within {cfg.event_lookahead_sessions} sessions: size capped at {mult:.1f}x")
    gov = governor or {}
    mult *= float(gov.get("multiplier", 1.0))
    return GateResult(
        as_of=f"{t:%Y-%m-%d}",
        composite=None if pd.isna(rf.composite.loc[t]) else round(float(rf.composite.loc[t]), 1),
        smoothed=None if pd.isna(rf.smoothed.loc[t]) else round(float(rf.smoothed.loc[t]), 1),
        zone=zone, base_multiplier=base, multiplier=round(mult, 3), signals=signals,
        contributors_positive=[describe(n, s) for n, s in pos],
        contributors_negative=[describe(n, s) for n, s in neg],
        flags=flags, events=ev, governor=gov, market_source=rf.market_source,
        data_as_of=data_as_of or {})
