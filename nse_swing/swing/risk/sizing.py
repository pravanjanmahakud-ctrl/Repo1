"""Trade plans and position sizing.

Sizing: shares = floor(capital * risk% * gate_mult * governor_mult / R), then capped by
max position %, ADTV participation, sector limit and the portfolio open-risk budget.
Candidates are allocated in rank order until the open-risk budget is used up.
"""
from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field
from typing import Any

from swing.config import AccountConfig, CostConfig, RiskConfig
from swing.risk.costs import cost_per_share_estimate, round_trip_costs


@dataclass
class TradePlan:
    symbol: str
    setup: str
    grade: str
    order_type: str              # "SL-LIMIT BUY (stop-buy)" or "LIMIT BUY"
    entry: float                 # price used for sizing (trigger / upper end of zone)
    limit_low: float | None      # lower end of the limit zone (fresh breakouts)
    limit_price: float           # limit for the SL-limit order
    stop: float
    atr: float
    r_per_share: float
    t1: float
    t2: float
    validity_sessions: int
    close: float
    sector: str = ""
    score: float = 0.0
    median_turnover: float | None = None
    tags: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    net_rr_t1: float = 0.0
    est_cost_per_share: float = 0.0
    qty: int = 0
    allocation_inr: float = 0.0
    risk_inr: float = 0.0
    risk_pct_capital: float = 0.0
    status: str = "PLANNED"      # PLANNED / SIZED / SKIPPED
    skip_reason: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def plan_trade(symbol: str, setup: str, entry: float, stop: float, atr_: float, close: float,
               validity: int, rcfg: RiskConfig, ccfg: CostConfig, limit_low: float | None = None,
               median_turnover: float | None = None, grade: str = "B", sector: str = "",
               score: float = 0.0, resistance: float | None = None) -> TradePlan:
    """Apply stop-width sanity, targets, costs and the net R:R check."""
    order_type = "LIMIT BUY" if setup == "BREAKOUT_FRESH" else "SL-LIMIT BUY (stop-buy)"
    limit_price = entry if setup == "BREAKOUT_FRESH" else round(entry * (1 + rcfg.sl_limit_buffer_pct), 2)
    plan = TradePlan(symbol=symbol, setup=setup, grade=grade, order_type=order_type,
                     entry=round(entry, 2), limit_low=None if limit_low is None else round(limit_low, 2),
                     limit_price=limit_price, stop=round(stop, 2), atr=round(atr_, 2),
                     r_per_share=0.0, t1=0.0, t2=0.0, validity_sessions=validity,
                     close=round(close, 2), sector=sector, score=score, median_turnover=median_turnover)
    if not (math.isfinite(entry) and math.isfinite(stop) and math.isfinite(atr_)) or atr_ <= 0:
        plan.status, plan.skip_reason = "SKIPPED", "missing entry/stop/ATR"
        return plan
    r = entry - stop
    if r < rcfg.min_stop_atr * atr_:
        stop = entry - rcfg.min_stop_atr * atr_
        plan.warnings.append(f"Stop widened to {rcfg.min_stop_atr:.1f} ATR below entry")
        r = entry - stop
    if r > rcfg.max_stop_atr * atr_ or r > rcfg.max_stop_pct * entry:
        plan.status = "SKIPPED"
        plan.skip_reason = (f"Stop too wide: {r / atr_:.1f} ATR / {r / entry:.1%} of entry "
                            f"(max {rcfg.max_stop_atr} ATR, {rcfg.max_stop_pct:.0%})")
        plan.r_per_share = round(r, 2)
        plan.stop = round(stop, 2)
        return plan
    plan.stop = round(stop, 2)
    plan.r_per_share = round(r, 2)
    plan.t1 = round(entry + rcfg.t1_r * r, 2)
    plan.t2 = round(entry + rcfg.t2_r * r, 2)
    cps = cost_per_share_estimate(entry, ccfg, median_turnover)
    plan.est_cost_per_share = round(cps, 2)
    plan.net_rr_t1 = round((plan.t1 - entry - cps) / (r + cps), 2)
    if resistance is not None and entry < resistance < entry + r:
        plan.tags.append("RESISTANCE_NEAR")
        plan.grade = "B"
        plan.warnings.append(f"Overhead resistance at {resistance:.2f} within 1R")
    if plan.net_rr_t1 < rcfg.min_net_rr_t1:
        plan.status = "SKIPPED"
        plan.skip_reason = f"Net R:R to T1 after costs {plan.net_rr_t1:.2f} < {rcfg.min_net_rr_t1}"
    return plan


@dataclass
class PortfolioState:
    open_risk_inr: float = 0.0
    sector_counts: dict[str, int] = field(default_factory=dict)
    open_symbols: set[str] = field(default_factory=set)
    positions_known: bool = True


def size_plans(plans: list[TradePlan], acct: AccountConfig, ccfg: CostConfig, multiplier: float,
               state: PortfolioState, max_cards: int, min_net_rr: float = 1.5) -> list[TradePlan]:
    """Size plans in rank order. Mutates and returns the plans."""
    capital = acct.capital_inr
    budget = acct.max_open_risk_pct * capital - state.open_risk_inr
    sectors = dict(state.sector_counts)
    sized = 0
    for p in plans:
        if p.status == "SKIPPED":
            continue
        if p.symbol in state.open_symbols:
            p.status, p.skip_reason = "SKIPPED", "Already holding this stock"
            continue
        if sized >= max_cards:
            p.status, p.skip_reason = "SKIPPED", f"Card limit for this zone ({max_cards}) reached"
            continue
        if multiplier <= 0:
            p.status, p.skip_reason = "SKIPPED", "Gate multiplier is 0 (no new entries)"
            continue
        if sectors.get(p.sector, 0) >= acct.max_per_sector:
            p.status, p.skip_reason = "SKIPPED", f"Sector limit ({acct.max_per_sector}) for {p.sector}"
            continue
        risk_target = capital * acct.risk_per_trade_pct * multiplier
        qty = math.floor(risk_target / p.r_per_share) if p.r_per_share > 0 else 0
        caps = []
        max_pos_qty = math.floor(acct.max_position_pct * capital / p.entry)
        if qty > max_pos_qty:
            qty = max_pos_qty
            caps.append("max position %")
        if p.median_turnover and p.median_turnover > 0:
            adtv_qty = math.floor(acct.max_adtv_participation_pct * p.median_turnover / p.entry)
            if qty > adtv_qty:
                qty = adtv_qty
                caps.append("ADTV participation")
        if budget <= 0:
            p.status, p.skip_reason = "SKIPPED", "No open-risk budget left"
            continue
        if qty * p.r_per_share > budget:
            qty = math.floor(budget / p.r_per_share)
            caps.append("open-risk budget")
        if qty < 1:
            p.status, p.skip_reason = "SKIPPED", "Position rounds to < 1 share"
            continue
        p.qty = qty
        p.allocation_inr = round(qty * p.entry, 2)
        p.risk_inr = round(qty * p.r_per_share, 2)
        p.risk_pct_capital = round(p.risk_inr / capital * 100, 3)
        rt = round_trip_costs(p.entry, p.t1, qty, ccfg, p.median_turnover)
        cps = rt.total / qty
        net_rr = (p.t1 - p.entry - cps) / (p.r_per_share + cps)
        if net_rr < min_net_rr:
            p.status = "SKIPPED"
            p.skip_reason = (f"Position too small ({qty} sh): fixed costs cut net R:R to {net_rr:.2f}")
            continue
        p.est_cost_per_share = round(cps, 2)
        p.net_rr_t1 = round(net_rr, 2)
        if caps:
            p.warnings.append("Size capped by: " + ", ".join(caps))
        p.status = "SIZED"
        budget -= p.risk_inr
        sectors[p.sector] = sectors.get(p.sector, 0) + 1
        sized += 1
    return plans
