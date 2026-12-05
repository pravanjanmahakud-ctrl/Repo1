"""Layer 2 live scan for the latest session: price filters (from the shared signal frames) plus
live-only filters (series, surveillance, price band, results blackout), tags, watchlists and
unsized trade plans."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date

import numpy as np
import pandas as pd

from swing.config import Settings
from swing.data.calendar import next_sessions
from swing.data.panel import Panel
from swing.risk.sizing import TradePlan, plan_trade
from swing.signals.stock_factors import (FILTER_ORDER, SETUP_NAMES, StockSignals,
                                         grade_candidates)

FILTER_LABELS = {
    "price": "Price below minimum", "history": "Not enough history (EMA200 warm-up)",
    "turnover": "20D median turnover below minimum", "locked_circuit": "Circuit-locked days",
    "trend": "Trend filter failed (Close > EMA50 > EMA200, EMA200 rising)",
    "near_52wh": "Too far below 52-week high", "delivery": "5D delivery % below floor",
    "data_anomaly": "Unexplained >25% single-day move (data/corporate-action anomaly)",
}


@dataclass
class LiveInputs:
    series: pd.Series | None = None              # symbol -> series on latest bhavcopy
    surveillance: pd.DataFrame | None = None     # symbol, list_name
    bands: pd.Series | None = None               # symbol -> band string
    board_meetings: pd.DataFrame | None = None   # symbol, date, purpose
    corp_actions: pd.DataFrame | None = None     # symbol, ex_date, purpose
    holidays: list[str] = field(default_factory=list)
    fno_ban: set[str] = field(default_factory=set)
    missing: list[str] = field(default_factory=list)   # sources that were unavailable


@dataclass
class ScanResult:
    as_of: str
    zone: str
    candidates: pd.DataFrame      # eligible, ranked
    plans: list[TradePlan]
    watch_no_setup: pd.DataFrame
    watch_extended: pd.DataFrame
    rs_leaders: pd.DataFrame
    rejected: pd.DataFrame
    universe_size: int
    passed_count: int
    warnings: list[str] = field(default_factory=list)


def _is_results(purpose: str) -> bool:
    return bool(re.search(r"financial result|quarterly result|results", purpose or "", re.I))


def _dividend_pct(purpose: str, close: float) -> float:
    m = re.search(r"(?:rs\.?|re\.?|₹)\s*([0-9]+(?:\.[0-9]+)?)", purpose or "", re.I)
    if not m or not close:
        return 0.0
    return float(m.group(1)) / close


def _tags(sym: str, close: float, as_of: date, live: LiveInputs, panel: Panel, s: Settings) -> list[str]:
    tags: list[str] = []
    window = next_sessions(as_of, 20, live.holidays)
    wset = set(window)
    bm = live.board_meetings
    if bm is not None and not bm.empty:
        mine = bm[bm["symbol"] == sym]
        fut = [pd.Timestamp(d).date() for d, p in zip(mine["date"], mine["purpose"]) if _is_results(p)]
        if any(d in wset for d in fut):
            tags.append("RESULTS_IN_WINDOW")
        past = [pd.Timestamp(d) for d, p in zip(mine["date"], mine["purpose"])
                if _is_results(p) and pd.Timestamp(d).date() <= as_of]
        if past:
            if _earnings_gap(sym, max(past), panel):
                tags.append("EARNINGS_GAP")
    ca = live.corp_actions
    if ca is not None and not ca.empty:
        for d, p in zip(ca.loc[ca["symbol"] == sym, "ex_date"], ca.loc[ca["symbol"] == sym, "purpose"]):
            if pd.Timestamp(d).date() in wset:
                pl = (p or "").lower()
                if "split" in pl or "bonus" in pl or _dividend_pct(p, close) >= 0.02:
                    tags.append("EX_DATE_IN_WINDOW")
                    break
    if sym in live.fno_ban:
        tags.append("FNO_BAN")
    return tags


def _earnings_gap(sym: str, meeting: pd.Timestamp, panel: Panel, min_gap: float = 0.04,
                  vol_mult: float = 2.0, within: int = 20) -> bool:
    """Gap-up >= 4% on >= 2x volume on the session after results, gap still held."""
    c, o, v = panel.close[sym], panel.open[sym], panel.volume[sym]
    idx = c.index
    after = idx[idx > meeting]
    if len(after) == 0 or idx.get_loc(after[0]) < len(idx) - within - 1:
        return False
    d0 = after[0]
    i0 = idx.get_loc(d0)
    if i0 < 1:
        return False
    prev_close = c.iloc[i0 - 1]
    vol_avg = v.iloc[max(0, i0 - 50):i0].mean()
    gap = o.iloc[i0] / prev_close - 1
    held = c.iloc[i0:].min() >= prev_close * (1 + min_gap / 2)
    return bool(gap >= min_gap and v.iloc[i0] >= vol_mult * vol_avg and held)


def run_scan(panel: Panel, ss: StockSignals, zone: str, s: Settings, live: LiveInputs,
             open_symbols: set[str] | None = None) -> ScanResult:
    t = panel.dates[-1]
    as_of = t.date()
    i = -1
    syms = panel.symbols
    warnings: list[str] = []
    reasons: dict[str, str] = {}

    # price-based filters, first failing reason
    for sym in syms:
        if pd.isna(panel.close[sym].iloc[i]):
            reasons[sym] = "No bar on the latest session"
            continue
        for f in FILTER_ORDER:
            if not bool(ss.filters[f][sym].iloc[i]):
                reasons[sym] = FILTER_LABELS[f]
                break

    # live-only filters
    if live.series is not None and not live.series.empty:
        for sym in syms:
            ser = live.series.get(sym)
            if sym not in reasons and ser is not None and ser not in s.scanner.allowed_series:
                reasons[sym] = f"Series {ser} (trade-for-trade / not EQ)"
    if live.surveillance is not None and not live.surveillance.empty:
        lists = live.surveillance.groupby("symbol")["list_name"].apply(lambda x: "/".join(sorted(set(x))))
        for sym in syms:
            if sym not in reasons and sym in lists.index:
                reasons[sym] = f"Under surveillance ({lists[sym]})"
    else:
        warnings.append("Surveillance lists (ASM/GSM/ESM) unavailable: surveillance filter NOT applied")
    if live.bands is not None and not live.bands.empty:
        for sym in syms:
            b = str(live.bands.get(sym, "")).strip()
            if sym not in reasons and b in s.scanner.exclude_bands:
                reasons[sym] = f"{b}% price band"
    else:
        warnings.append("NSE price-band file unavailable: band filter NOT applied (bands inferred for circuits)")
    if s.scanner.results_blackout_enabled:
        bm = live.board_meetings
        if bm is not None and not bm.empty:
            window = set(next_sessions(as_of, s.scanner.results_blackout_sessions, live.holidays))
            for sym, d, p in zip(bm["symbol"], bm["date"], bm["purpose"]):
                if sym in syms and sym not in reasons and _is_results(p) and pd.Timestamp(d).date() in window:
                    reasons[sym] = f"Results on {pd.Timestamp(d):%d-%b} (within {s.scanner.results_blackout_sessions} sessions)"
        else:
            warnings.append("Results calendar unavailable: results blackout NOT applied; check dates manually")
    if not ss.delivery_available:
        warnings.append("Delivery data unavailable: delivery sub-factors reweighted, delivery floor not applied")
    if panel.turnover_is_estimate:
        warnings.append("Turnover estimated as close x volume (bhavcopy turnover unavailable)")

    ok_syms = [x for x in syms if x not in reasons]
    passed_count = len(ok_syms)
    if passed_count < s.scanner.min_universe_for_percentiles:
        warnings.append(f"Only {passed_count} stocks passed filters: factor percentiles are noisy")

    row = lambda f: f.iloc[i]  # noqa: E731
    base = pd.DataFrame({
        "symbol": syms, "sector": [panel.industry.get(x, "Unknown") for x in syms],
        "close": row(panel.close).to_numpy(), "score": row(ss.score).to_numpy(),
        **{f"f_{k}": row(v).to_numpy() for k, v in ss.factors.items()},
        "rs_pct": row(ss.rs_pct).to_numpy(), "tightness": row(ss.tightness).to_numpy(),
        "setup_code": row(ss.setup).to_numpy(), "trigger": row(ss.trigger).to_numpy(),
        "limit_low": row(ss.limit_low).to_numpy(), "stop": row(ss.stop).to_numpy(),
        "validity": row(ss.validity).to_numpy(), "atr14": row(ss.atr14).to_numpy(),
        "swing_low20": row(ss.swing_low20).to_numpy(), "high52": row(ss.high52).to_numpy(),
        "deliv_pct5": row(ss.deliv_pct5).to_numpy(),
        "median_turnover": row(ss.median_turnover).to_numpy(),
        "extended": row(ss.extended).to_numpy(),
        "rs_raw": row(ss.raw["rs_raw"]).to_numpy(),
    }).set_index("symbol", drop=False)
    base["turnover_cr"] = base["median_turnover"] / 1e7
    base["setup"] = base["setup_code"].fillna(0).astype(int).map(SETUP_NAMES)
    base["dist_to_52wh"] = base["close"] / base["high52"] - 1

    ok = base.loc[ok_syms]
    eligible = ok[(~ok["extended"].astype(bool)) & (ok["setup_code"] > 0) & ok["score"].notna()].copy()
    eligible["grade"] = grade_candidates(eligible, s.setups)
    eligible["tags"] = [_tags(x, c, as_of, live, panel, s) for x, c in zip(eligible.index, eligible["close"])]
    if zone == "REDUCED":
        drop = eligible[(eligible["score"] < 70) | (eligible["grade"] != "A")].index
        for x in drop:
            reasons[x] = "REDUCED zone: needs score >= 70 and grade A"
        eligible = eligible.drop(drop)
    eligible = eligible.sort_values("score", ascending=False)

    plans: list[TradePlan] = []
    if zone != "DEFENSIVE":
        for sym, r in eligible.iterrows():
            res = r["high52"] if r["high52"] > r["trigger"] * 1.0001 else None
            p = plan_trade(sym, r["setup"], float(r["trigger"]), float(r["stop"]), float(r["atr14"]),
                           float(r["close"]), int(r["validity"]), s.risk, s.costs,
                           limit_low=None if pd.isna(r["limit_low"]) else float(r["limit_low"]),
                           median_turnover=float(r["median_turnover"]) if pd.notna(r["median_turnover"]) else None,
                           grade=str(r["grade"]), sector=str(r["sector"]), score=round(float(r["score"]), 1),
                           resistance=res)
            p.tags = list(r["tags"]) + p.tags
            if "RESULTS_IN_WINDOW" in p.tags:
                p.warnings.append("Results inside the likely holding window: be at breakeven or reduce before them")
            if "EX_DATE_IN_WINDOW" in p.tags:
                p.warnings.append("Ex-date inside holding window: brokers may cancel/alter GTT orders; re-check levels")
            plans.append(p)

    watch_cols = ["symbol", "sector", "close", "score", "rs_pct", "setup", "dist_to_52wh", "turnover_cr"]
    no_setup = ok[(~ok["extended"].astype(bool)) & (ok["setup_code"] == 0)].sort_values("score", ascending=False)
    extended = ok[ok["extended"].astype(bool)].sort_values("score", ascending=False)
    liquid = base[[bool(ss.filters["turnover"][x].iloc[i]) and bool(ss.filters["history"][x].iloc[i])
                   for x in syms]]
    leaders = liquid.dropna(subset=["rs_raw"]).sort_values("rs_raw", ascending=False).head(s.scanner.rs_leaders_n)
    rejected = pd.DataFrame([{"symbol": k, "reason": v} for k, v in reasons.items()])
    cand_cols = ["symbol", "sector", "close", "score", "f_relative_strength", "f_accumulation",
                 "f_trend_contraction", "f_high_proximity", "rs_pct", "setup", "grade", "trigger",
                 "stop", "atr14", "swing_low20", "deliv_pct5", "turnover_cr", "dist_to_52wh", "tags"]
    return ScanResult(as_of=f"{t:%Y-%m-%d}", zone=zone,
                      candidates=eligible[cand_cols].reset_index(drop=True) if len(eligible) else
                      pd.DataFrame(columns=cand_cols),
                      plans=plans, watch_no_setup=no_setup[watch_cols].head(30).reset_index(drop=True),
                      watch_extended=extended[watch_cols].head(30).reset_index(drop=True),
                      rs_leaders=leaders[watch_cols].reset_index(drop=True),
                      rejected=rejected, universe_size=len(syms), passed_count=passed_count,
                      warnings=warnings)


def deliv_text(x: float) -> str:
    return "n/a" if x is None or (isinstance(x, float) and np.isnan(x)) else f"{x:.0f}%"
