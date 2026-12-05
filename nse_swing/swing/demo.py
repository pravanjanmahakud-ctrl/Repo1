"""Synthetic market generator for tests and the clearly-labelled DEMO mode.

This data is fabricated on purpose and is never mixed with real data: demo mode uses a
separate database file and every page shows a DEMO banner.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

DEMO_INDUSTRIES = ("Capital Goods", "Information Technology", "Financial Services", "Healthcare",
                   "Automobile and Auto Components", "Fast Moving Consumer Goods", "Chemicals",
                   "Metals & Mining")


def generate_market(n_symbols: int = 80, n_days: int = 900, seed: int = 5,
                    end: str = "2026-12-04") -> dict[str, pd.DataFrame]:
    rng = np.random.default_rng(seed)
    dates = pd.bdate_range(end=end, periods=n_days)
    # Market factor with alternating regimes (bull / chop / bear).
    regime_len = rng.integers(80, 180, size=20)
    drifts = []
    for i, ln in enumerate(regime_len):
        mu = [0.0012, 0.0002, -0.0010][i % 3]
        drifts.extend([mu] * int(ln))
    drift = np.array(drifts[:n_days])
    mkt_ret = drift + rng.normal(0, 0.009, n_days)
    vix = np.empty(n_days)
    vix[0] = 14.0
    for t in range(1, n_days):
        target = 14.0 - 250 * drift[t]
        vix[t] = max(9.0, vix[t - 1] + 0.08 * (target - vix[t - 1]) - 60 * mkt_ret[t] * 0.5
                     + rng.normal(0, 0.4))

    symbols = [f"DEMO{i:03d}" for i in range(n_symbols)]
    industries = [DEMO_INDUSTRIES[i % len(DEMO_INDUSTRIES)] for i in range(n_symbols)]
    rows, deliv_rows, bhav_rows = [], [], []
    for i, sym in enumerate(symbols):
        beta = rng.uniform(0.6, 1.4)
        alpha = rng.normal(0.0002, 0.0006)
        vol = rng.uniform(0.012, 0.025)
        start_px = rng.uniform(80, 3000)
        r = alpha + beta * mkt_ret + rng.normal(0, vol, n_days)
        # Occasional volatility contraction followed by an expansion (bases and breakouts).
        for _ in range(3):
            s = rng.integers(250, n_days - 40)
            r[s:s + 12] *= 0.35
            r[s + 12:s + 15] += 0.02
        close = start_px * np.exp(np.cumsum(r))
        prev = np.concatenate([[close[0]], close[:-1]])
        open_ = prev * (1 + rng.normal(0, vol / 3, n_days))
        spread = np.abs(rng.normal(0, vol * 0.8, n_days)) * close
        high = np.maximum(open_, close) + spread * rng.uniform(0.2, 1.0, n_days)
        low = np.minimum(open_, close) - spread * rng.uniform(0.2, 1.0, n_days)
        base_vol = rng.uniform(2e5, 4e6)
        up = (close > prev).astype(float)
        volume = base_vol * np.exp(rng.normal(0, 0.35, n_days)) * (1 + 0.3 * up * (alpha > 0))
        dpct = np.clip(rng.normal(45 + 10 * up * (alpha > 0), 8, n_days), 10, 95)
        for t, d in enumerate(dates):
            rows.append((sym, d, open_[t], high[t], low[t], close[t], volume[t]))
            deliv_rows.append((sym, d, volume[t], volume[t] * dpct[t] / 100, dpct[t]))
            bhav_rows.append((sym, "EQ", d, close[t] * volume[t]))

    long = pd.DataFrame(rows, columns=["symbol", "date", "open", "high", "low", "close", "volume"])
    n500 = 10000 * np.exp(np.cumsum(mkt_ret))
    n50 = 10000 * np.exp(np.cumsum(mkt_ret * 0.95 + rng.normal(0, 0.002, n_days)))
    usd = 83 * np.exp(np.cumsum(-0.15 * mkt_ret + rng.normal(0, 0.002, n_days)))
    idx = []
    for key, series in (("NIFTY500", n500), ("NIFTY50", n50), ("INDIAVIX", vix), ("USDINR", usd),
                        ("NIFTYBEES", n50 / 40)):
        prev = np.concatenate([[series[0]], series[:-1]])
        for t, d in enumerate(dates):
            o = prev[t]
            idx.append((key, d, o, max(o, series[t]) * 1.002, min(o, series[t]) * 0.998, series[t], 0.0))
    long = pd.concat([long, pd.DataFrame(idx, columns=long.columns)], ignore_index=True)
    long["source"] = "demo"
    universe = pd.DataFrame({"symbol": symbols, "company": [f"Demo Company {s[-3:]}" for s in symbols],
                             "industry": industries, "isin": "", "list_date": dates[-1].strftime("%Y-%m-%d")})
    delivery = pd.DataFrame(deliv_rows, columns=["symbol", "date", "traded_qty", "deliv_qty", "deliv_pct"])
    bhav = pd.DataFrame(bhav_rows, columns=["symbol", "series", "date", "turnover_inr"])
    fii_dates = dates[-200:]
    fii = pd.DataFrame({"date": fii_dates, "fii_net": rng.normal(0, 1500, len(fii_dates)) +
                        40000 * mkt_ret[-200:], "dii_net": rng.normal(500, 1200, len(fii_dates))})
    for df in (long, delivery, bhav, fii):
        df["date"] = pd.to_datetime(df["date"]).dt.strftime("%Y-%m-%d")
    return {"ohlcv": long, "universe": universe, "delivery": delivery, "bhav": bhav, "fii": fii}
