"""Sizing math, costs, trade-plan rules and the drawdown governor."""
from __future__ import annotations

import math
from dataclasses import replace

import pandas as pd
import pytest

from swing.config import AccountConfig, CostConfig, GateConfig, RiskConfig
from swing.risk.costs import round_trip_costs
from swing.risk.portfolio import drawdown_governor, portfolio_state
from swing.risk.sizing import PortfolioState, plan_trade, size_plans

R, C, A = RiskConfig(), CostConfig(), AccountConfig(capital_inr=1_000_000)


def test_round_trip_cost_components():
    c = round_trip_costs(1000, 1100, 100, C)
    assert c.stt == pytest.approx((100_000 + 110_000) * 0.001)
    assert c.stamp == pytest.approx(100_000 * 0.00015)
    assert c.dp == pytest.approx(15.93 * 1.18)
    assert c.slippage == pytest.approx(210_000 * 0.001)
    assert 0.003 < c.total / 100_000 < 0.006         # ~0.4-0.5% all-in


def test_illiquid_slippage_higher():
    assert round_trip_costs(100, 100, 100, C, 20e7).slippage > round_trip_costs(100, 100, 100, C, 80e7).slippage


def _plan(entry=100.0, stop=95.0, atr_=4.0, **kw):
    return plan_trade("ABC", "BREAKOUT", entry, stop, atr_, 99.0, 3, R, C, **kw)


def test_plan_targets_and_net_rr():
    p = _plan()
    assert p.status == "PLANNED"
    assert p.r_per_share == 5.0 and p.t1 == 110.0 and p.t2 == 115.0
    assert 1.5 < p.net_rr_t1 < 2.0


def test_tight_stop_is_widened_to_one_atr():
    p = _plan(stop=99.0, atr_=4.0)
    assert p.stop == 96.0 and p.r_per_share == 4.0
    assert any("widened" in w for w in p.warnings)


def test_wide_stop_is_skipped():
    assert _plan(stop=85.0, atr_=4.0).status == "SKIPPED"            # 3.75 ATR
    assert _plan(entry=100, stop=91.0, atr_=10.0).status == "SKIPPED"  # 9% > 8%


def test_resistance_within_1r_downgrades():
    p = _plan(resistance=103.0, grade="A")
    assert "RESISTANCE_NEAR" in p.tags and p.grade == "B"


def test_poor_net_rr_rejected():
    r2 = replace(R, t1_r=1.4)
    p = plan_trade("ABC", "PULLBACK", 100, 95, 4, 99, 2, r2, C)
    assert p.status == "SKIPPED" and "Net R:R" in p.skip_reason


def test_sizing_formula_and_rounding():
    p = _plan()
    size_plans([p], A, C, 1.0, PortfolioState(), 10)
    assert p.qty == math.floor(1_000_000 * 0.01 / 5.0) == 2000 or p.qty < 2000
    # 2000 shares * 100 = 2L = 20% > 15% cap -> capped to 1500
    assert p.qty == 1500 and "max position %" in " ".join(p.warnings)
    assert p.risk_inr == 1500 * 5.0


def test_gate_multiplier_scales_risk():
    p = _plan(entry=100, stop=93, atr_=4)
    size_plans([p], A, C, 0.5, PortfolioState(), 10)
    assert p.qty == math.floor(1_000_000 * 0.01 * 0.5 / 7)


def test_zero_multiplier_means_no_trades():
    p = _plan()
    size_plans([p], A, C, 0.0, PortfolioState(), 10)
    assert p.status == "SKIPPED"


def test_open_risk_budget_limits_and_ranks():
    plans = [_plan(entry=100, stop=93, atr_=4) for _ in range(8)]
    for i, p in enumerate(plans):
        p.symbol, p.sector = f"S{i}", f"Sec{i}"
    size_plans(plans, A, C, 1.0, PortfolioState(open_risk_inr=25_000), 10)
    total = sum(p.risk_inr for p in plans if p.status == "SIZED")
    assert total <= 0.06 * 1_000_000 - 25_000 + 1e-6
    assert plans[0].status == "SIZED" and plans[-1].status == "SKIPPED"


def test_sector_cap_includes_open_positions():
    plans = [_plan() for _ in range(3)]
    for i, p in enumerate(plans):
        p.symbol, p.sector = f"S{i}", "IT"
    size_plans(plans, A, C, 1.0, PortfolioState(sector_counts={"IT": 2}), 10)
    assert [p.status for p in plans] == ["SIZED", "SKIPPED", "SKIPPED"]


def test_adtv_participation_cap():
    p = _plan(median_turnover=5e6)   # Rs 50 lakh/day -> 2% = Rs 1 lakh -> 1000 shares
    size_plans([p], A, C, 1.0, PortfolioState(), 10)
    assert p.qty == 1000


def test_card_limit_and_existing_holding():
    plans = [_plan(), _plan(), _plan()]
    for i, p in enumerate(plans):
        p.symbol, p.sector = f"S{i}", f"X{i}"
    size_plans(plans, A, C, 1.0, PortfolioState(open_symbols={"S0"}), 1)
    assert plans[0].skip_reason.startswith("Already") and plans[1].status == "SIZED"
    assert "Card limit" in plans[2].skip_reason


def test_portfolio_open_risk_and_governor():
    pos = pd.DataFrame([
        {"symbol": "A", "sector": "IT", "entry_price": 100, "qty": 100, "stop": 95, "exit_date": None, "exit_price": None},
        {"symbol": "B", "sector": "IT", "entry_price": 100, "qty": 100, "stop": 99, "exit_date": "2026-11-01", "exit_price": 90},
    ])
    st = portfolio_state(pos, pd.Series({"A": 110.0}))
    assert st.open_risk_inr == pytest.approx(1500) and st.sector_counts == {"IT": 1}
    losses = pd.DataFrame([{"symbol": f"L{i}", "entry_price": 100, "qty": 100, "stop": 95,
                            "exit_date": f"2026-11-0{i + 1}", "exit_price": 95} for i in range(4)])
    g = drawdown_governor(losses, A, GateConfig())
    assert g["losing_streak"] == 4 and g["multiplier"] == 0.5
    big = pd.DataFrame([{"symbol": "Z", "entry_price": 100, "qty": 20000, "stop": 90,
                         "exit_date": "2026-11-01", "exit_price": 90}])
    assert drawdown_governor(big, A, GateConfig())["state"] == "STOP_NEW_ENTRIES"


def test_tiny_position_rejected_when_fixed_costs_dominate():
    p = _plan(entry=100, stop=95, atr_=4)
    size_plans([p], A, C, 1.0, PortfolioState(open_risk_inr=0.06 * 1_000_000 - 12), 10)
    assert p.status == "SKIPPED" and "fixed costs" in p.skip_reason
