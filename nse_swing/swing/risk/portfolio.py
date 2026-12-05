"""Open positions, open risk, sector exposure and the account drawdown governor."""
from __future__ import annotations

from typing import Any

import pandas as pd

from swing.config import AccountConfig, GateConfig
from swing.risk.sizing import PortfolioState


def open_positions(positions: pd.DataFrame) -> pd.DataFrame:
    if positions.empty:
        return positions
    return positions[positions["exit_date"].isna() | (positions["exit_date"] == "")]


def portfolio_state(positions: pd.DataFrame, last_close: pd.Series) -> PortfolioState:
    """Open risk = sum of max(0, (price - current stop) * qty). Price falls back to entry."""
    op = open_positions(positions)
    if op.empty:
        return PortfolioState()
    risk = 0.0
    sectors: dict[str, int] = {}
    for _, r in op.iterrows():
        px = last_close.get(r["symbol"], r["entry_price"])
        if pd.isna(px):
            px = r["entry_price"]
        risk += max(0.0, (float(px) - float(r["stop"])) * float(r["qty"]))
        sec = r.get("sector") or "Unknown"
        sectors[sec] = sectors.get(sec, 0) + 1
    return PortfolioState(open_risk_inr=risk, sector_counts=sectors, open_symbols=set(op["symbol"]))


def drawdown_governor(positions: pd.DataFrame, acct: AccountConfig, cfg: GateConfig) -> dict[str, Any]:
    """Halve risk after an 8% equity drawdown or a 4-trade losing streak; stop new entries
    after a 15% drawdown (until the user resets by recording new capital)."""
    out: dict[str, Any] = {"multiplier": 1.0, "drawdown": 0.0, "losing_streak": 0, "state": "NORMAL",
                           "closed_trades": 0}
    if positions.empty:
        return out
    closed = positions[positions["exit_date"].notna() & (positions["exit_date"] != "")].copy()
    if closed.empty:
        return out
    closed = closed.sort_values("exit_date")
    pnl = (closed["exit_price"] - closed["entry_price"]) * closed["qty"]
    equity = acct.capital_inr + pnl.cumsum()
    peak = pd.concat([pd.Series([acct.capital_inr]), equity]).cummax().iloc[1:]
    dd = float(((peak - equity) / peak).iloc[-1])
    streak = 0
    for v in reversed(pnl.tolist()):
        if v < 0:
            streak += 1
        else:
            break
    out.update(drawdown=round(dd, 4), losing_streak=streak, closed_trades=len(closed))
    if dd >= cfg.dd_stop_new:
        out.update(multiplier=0.0, state="STOP_NEW_ENTRIES")
    elif dd >= cfg.dd_half_risk or streak >= cfg.losing_streak_half:
        out.update(multiplier=0.5, state="HALF_RISK")
    return out
