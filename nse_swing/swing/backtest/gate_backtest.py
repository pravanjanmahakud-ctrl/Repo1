"""Gate backtest on a tradable proxy (NIFTYBEES; falls back to the Nifty 500 series).

Timing: the zone computed after the close of day T-1 sets exposure from the open of day T.
On a change day the old exposure earns close(T-1)->open(T) and the new one open(T)->close(T).
Cash (1 - exposure) earns a configurable yield. Switching costs apply to the change in exposure.
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace

import numpy as np
import pandas as pd

from swing.backtest.metrics import annualized_from_daily, cagr, max_drawdown
from swing.config import BacktestConfig, GateConfig  # noqa: F401
from swing.signals.regime import zones_from_scores

WARNINGS = [
    "Proxy composite: only signals with real history are used (PCR excluded; FII used only where history exists).",
    "Survivorship bias: breadth and follow-through use the CURRENT Nifty 500 list for all past dates.",
    "Small sample: a few years contain only a handful of regime changes. This does not prove an edge.",
    "Thresholds were fixed a priori; see the sensitivity table for robustness.",
]


@dataclass
class GateBacktest:
    daily: pd.DataFrame
    per_zone: pd.DataFrame
    summary: dict
    sensitivity: pd.DataFrame
    warnings: list[str] = field(default_factory=list)
    instrument: str = "NIFTYBEES"


def simulate_exposure(o: pd.Series, c: pd.Series, zones: pd.Series, gcfg: GateConfig,
                      bcfg: BacktestConfig) -> pd.DataFrame:
    mult = zones.map(gcfg.multipliers).astype(float)
    exp_new = mult.shift(1)              # decided at T-1 close, applied from T open
    exp_old = mult.shift(2)
    cash_daily = (1 + bcfg.cash_yield_annual) ** (1 / bcfg.trading_days_per_year) - 1
    overnight = o / c.shift(1) - 1
    intraday = c / o - 1
    cc = c / c.shift(1) - 1
    changed = (exp_new != exp_old) & exp_old.notna()
    ret = np.where(changed,
                   exp_old * overnight + exp_new * intraday,
                   exp_new * cc)
    ret = pd.Series(ret, index=c.index)
    cash_part = (1 - exp_new) * cash_daily
    cost = (exp_new - exp_old).abs().fillna(0) * bcfg.gate_switch_cost_pct
    strat = (ret + cash_part - cost).where(exp_new.notna())
    return pd.DataFrame({"zone_applied": zones.shift(1), "exposure": exp_new, "index_ret": cc,
                         "strategy_ret": strat})


def run_gate_backtest(scores: pd.DataFrame, shock: pd.Series, o: pd.Series, c: pd.Series,
                      gcfg: GateConfig, bcfg: BacktestConfig, instrument: str = "NIFTYBEES",
                      extra_warnings: list[str] | None = None) -> GateBacktest:
    proxy_weights = {k: v for k, v in gcfg.weights.items() if k != "pcr"}
    _, _, zones = zones_from_scores(scores, shock, gcfg, proxy_weights)
    daily = simulate_exposure(o, c, zones, gcfg, bcfg).dropna(subset=["strategy_ret", "index_ret"])
    fwd5 = c.shift(-5) / c - 1
    fwd20 = c.shift(-20) / c - 1
    zone_at = zones.reindex(daily.index)
    rows = []
    for z in ("FULL", "REDUCED", "DEFENSIVE"):
        m = daily["zone_applied"] == z
        sub = daily.loc[m, "index_ret"]
        eq = (1 + sub).cumprod()
        zm = zone_at == z
        rows.append({"zone": z, "days": int(m.sum()), "pct_days": round(m.mean(), 3) if len(m) else 0,
                     "avg_next_day_ret": round(sub.mean(), 5) if len(sub) else np.nan,
                     "annualized": round(annualized_from_daily(sub, bcfg.trading_days_per_year), 4),
                     "hit_rate": round((sub > 0).mean(), 3) if len(sub) else np.nan,
                     "max_dd_in_zone": round(max_drawdown(eq), 4) if len(eq) else np.nan,
                     "fwd5_mean": round(fwd5.reindex(daily.index)[zm].mean(), 4),
                     "fwd20_mean": round(fwd20.reindex(daily.index)[zm].mean(), 4),
                     "fwd20_hit": round((fwd20.reindex(daily.index)[zm] > 0).mean(), 3)})
    per_zone = pd.DataFrame(rows)
    strat_eq = (1 + daily["strategy_ret"]).cumprod()
    bh_eq = (1 + daily["index_ret"]).cumprod()
    summary = {"start": f"{daily.index[0]:%Y-%m-%d}" if len(daily) else None,
               "end": f"{daily.index[-1]:%Y-%m-%d}" if len(daily) else None,
               "strategy_cagr": round(cagr(strat_eq), 4), "strategy_max_dd": round(max_drawdown(strat_eq), 4),
               "buyhold_cagr": round(cagr(bh_eq), 4), "buyhold_max_dd": round(max_drawdown(bh_eq), 4),
               "avg_exposure": round(float(daily["exposure"].mean()), 3),
               "zone_changes": int((daily["zone_applied"] != daily["zone_applied"].shift(1)).sum() - 1)}
    warnings = list(WARNINGS) + (extra_warnings or [])
    if len(per_zone) and per_zone["pct_days"].max() > bcfg.zone_concentration_warn:
        warnings.append(f"Over {bcfg.zone_concentration_warn:.0%} of days sit in one zone: "
                        "thresholds are not discriminating in this sample.")
    if len(daily) < 2 * bcfg.trading_days_per_year:
        warnings.append("Less than 2 years of usable history.")

    sens = []
    shift = bcfg.sensitivity_threshold_shift
    variants = [("base", gcfg, proxy_weights)]
    for dz in (-shift, shift):
        variants.append((f"thresholds {dz:+.0f}", replace(gcfg, full_threshold=gcfg.full_threshold + dz,
                                                         reduced_threshold=gcfg.reduced_threshold + dz), proxy_weights))
    for k in proxy_weights:
        for sc in (1 - bcfg.sensitivity_weight_scale, 1 + bcfg.sensitivity_weight_scale):
            w = dict(proxy_weights)
            w[k] = w[k] * sc
            variants.append((f"{k} x{sc:.1f}", gcfg, w))
    for name, g, w in variants:
        _, _, zz = zones_from_scores(scores, shock, g, w)
        dd = simulate_exposure(o, c, zz, g, bcfg).dropna(subset=["strategy_ret"])
        e = (1 + dd["strategy_ret"]).cumprod()
        sens.append({"variant": name, "cagr": round(cagr(e), 4), "max_dd": round(max_drawdown(e), 4),
                     "avg_exposure": round(float(dd["exposure"].mean()), 3)})
    sensitivity = pd.DataFrame(sens)
    base = sensitivity.iloc[0]["cagr"] - summary["buyhold_cagr"]
    flips = sensitivity.apply(lambda r: np.sign(r["cagr"] - summary["buyhold_cagr"]) != np.sign(base), axis=1)
    if flips.any():
        warnings.append("Sensitivity: the sign of excess return flips under small parameter changes "
                        f"({', '.join(sensitivity.loc[flips, 'variant'])}). Not robust.")
    return GateBacktest(daily, per_zone, summary, sensitivity, warnings, instrument)
