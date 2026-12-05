"""Performance metrics."""
from __future__ import annotations

import numpy as np
import pandas as pd


def max_drawdown(equity: pd.Series) -> float:
    """Max peak-to-trough decline as a positive fraction."""
    if equity.empty:
        return 0.0
    peak = equity.cummax()
    return float(((peak - equity) / peak).max())


def cagr(equity: pd.Series, periods_per_year: int = 252) -> float:
    if len(equity) < 2 or equity.iloc[0] <= 0:
        return 0.0
    years = (len(equity) - 1) / periods_per_year
    return float((equity.iloc[-1] / equity.iloc[0]) ** (1 / years) - 1) if years > 0 else 0.0


def annualized_from_daily(returns: pd.Series, periods_per_year: int = 252) -> float:
    r = returns.dropna()
    if r.empty:
        return 0.0
    return float((1 + r).prod() ** (periods_per_year / len(r)) - 1)


def trade_stats(r: pd.Series) -> dict[str, float]:
    """Stats on a series of per-trade net R multiples."""
    r = r.dropna()
    n = len(r)
    if n == 0:
        return {"trades": 0, "win_rate": np.nan, "avg_win_r": np.nan, "avg_loss_r": np.nan,
                "expectancy_r": np.nan, "profit_factor": np.nan, "total_r": 0.0}
    wins, losses = r[r > 0], r[r <= 0]
    pf = wins.sum() / -losses.sum() if losses.sum() < 0 else np.inf
    return {"trades": int(n), "win_rate": round(float(len(wins) / n), 3),
            "avg_win_r": round(float(wins.mean()), 3) if len(wins) else 0.0,
            "avg_loss_r": round(float(losses.mean()), 3) if len(losses) else 0.0,
            "expectancy_r": round(float(r.mean()), 3),
            "profit_factor": round(float(pf), 2) if np.isfinite(pf) else float("inf"),
            "total_r": round(float(r.sum()), 2)}
