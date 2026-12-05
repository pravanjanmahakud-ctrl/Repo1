from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from swing.backtest.trade_sim import Order, PositionSim, simulate_order, try_fill
from swing.config import RiskConfig

R = RiskConfig()


def bars(rows):
    df = pd.DataFrame(rows, columns=["open", "high", "low", "close"])
    df.index = pd.bdate_range("2026-01-05", periods=len(df))
    df["ema10"] = df["close"].rolling(1).mean() - 1
    df["ema20"] = df["close"] - 2
    return df


def order(setup="BREAKOUT", trigger=100.0, stop=95.0, atr=4.0, validity=3):
    return Order("X", pd.Timestamp("2026-01-02"), setup, trigger, stop, atr, validity)


def test_stop_buy_fill_rules():
    o = order()
    assert try_fill(o, 99, 101, 98, 0.5) == ("FILL", 100)
    assert try_fill(o, 101, 103, 100.5, 0.5) == ("FILL", 101)        # gap within 0.5 ATR
    assert try_fill(o, 103, 104, 102, 0.5) == ("CANCEL", None)       # gap > 0.5 ATR: don't chase
    assert try_fill(o, 94, 96, 93, 0.5) == ("CANCEL", None)          # opens below stop
    assert try_fill(o, 97, 99, 96, 0.5) == ("WAIT", None)


def test_limit_zone_fill():
    o = order(setup="BREAKOUT_FRESH", trigger=102.0)
    assert try_fill(o, 105, 106, 101.5, 0.5) == ("FILL", 102.0)
    assert try_fill(o, 101, 103, 100.5, 0.5) == ("FILL", 101)
    assert try_fill(o, 105, 107, 103, 0.5) == ("WAIT", None)


def test_not_triggered_within_validity():
    res = simulate_order(order(validity=2), bars([[97, 99, 96, 98], [98, 99.5, 97, 99], [99, 105, 98, 104]]), R)
    assert res == {"triggered": 0, "exit_reason": "NOT_TRIGGERED"}


def test_stop_on_fill_day_is_conservative():
    res = simulate_order(order(), bars([[99, 101, 94, 96]]), R)
    assert res["triggered"] == 1 and res["exit_reason"] == "STOP_FILL_DAY"
    assert res["outcome_r"] == pytest.approx(-1.0)


def test_t1_then_breakeven_stop():
    b = bars([[99, 101, 98, 100.5],        # fill @100
              [101, 111, 100.5, 108],      # T1 = 110 hit -> half out, stop -> 100
              [107, 107.5, 99, 100]])      # breakeven stop
    res = simulate_order(order(), b, R)
    assert res["exit_reason"] == "BREAKEVEN_STOP"
    assert res["outcome_r"] == pytest.approx(0.5 * 2.0 + 0.5 * 0.0)


def test_gap_through_stop_exits_at_open():
    b = bars([[99, 101, 98, 100.5], [92, 93, 91, 92]])
    res = simulate_order(order(), b, R)
    assert res["exit_reason"] == "GAP_STOP" and res["outcome_r"] == pytest.approx((92 - 100) / 5)


def test_stop_and_target_same_bar_assumes_stop():
    b = bars([[99, 101, 98, 100.5], [100, 111, 94, 105]])
    assert simulate_order(order(), b, R)["exit_reason"] == "STOP"


def test_trail_exit_next_open():
    pos = PositionSim("X", pd.Timestamp("2026-01-05"), 100.0, 95.0, R)
    pos.step(pd.Timestamp("2026-01-06"), 101, 111, 100.5, 109, 105, 104)   # T1
    pos.step(pd.Timestamp("2026-01-07"), 109, 109.5, 103, 103.5, 106, 104)  # close < ema20 -> pending
    assert pos.exit_next_open == "TRAIL_EMA20" and not pos.closed
    pos.step(pd.Timestamp("2026-01-08"), 103, 104, 102, 103, 106, 104)
    assert pos.closed and pos.exits[-1].price == 103 and pos.exits[-1].reason == "TRAIL_EMA20"


def test_time_stop():
    rows = [[99, 101, 98, 100.5]] + [[100.5, 102, 99, 101]] * 16
    res = simulate_order(order(), bars(rows), R)
    assert res["exit_reason"] == "TIME_STOP"


def test_costs_reduce_r():
    b = bars([[99, 101, 98, 100.5], [92, 93, 91, 92]])
    gross = simulate_order(order(), b, R)["outcome_r"]
    net = simulate_order(order(), b, R, cost_per_share=0.5)["outcome_r"]
    assert net == pytest.approx(gross - 0.1)
    assert not np.isnan(net)
