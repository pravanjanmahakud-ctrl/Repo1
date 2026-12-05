from __future__ import annotations

import json

import numpy as np
import pandas as pd
import pytest

from swing.backtest.gate_backtest import run_gate_backtest, simulate_exposure
from swing.backtest.metrics import cagr, max_drawdown, trade_stats
from swing.backtest.strategy_backtest import random_benchmark, run_strategy_backtest
from swing.config import BacktestConfig, GateConfig
from swing.data.storage import Storage
from swing.pipeline import load_latest_report, run_daily, seed_demo
from swing.scanner.scanner import LiveInputs, run_scan
from swing.signals.regime import compute_regime
from swing.signals.stock_factors import compute_stock_signals


def test_metrics_basics():
    eq = pd.Series([100, 120, 90, 130.0])
    assert max_drawdown(eq) == pytest.approx(0.25)
    assert cagr(pd.Series([100.0] + [0] * 251 + [110.0]).replace(0, np.nan).ffill()) == pytest.approx(0.10, rel=1e-6)
    st = trade_stats(pd.Series([2.0, -1.0, -1.0, 3.0]))
    assert st["expectancy_r"] == 0.75 and st["win_rate"] == 0.5 and st["profit_factor"] == 2.5


def test_gate_exposure_timing():
    idx = pd.bdate_range("2026-01-01", periods=5)
    o = pd.Series([100, 100, 110, 121, 121.0], index=idx)
    c = pd.Series([100, 110, 121, 121, 121.0], index=idx)
    zones = pd.Series(["DEFENSIVE", "FULL", "FULL", "FULL", "FULL"], index=idx)
    bc = BacktestConfig(cash_yield_annual=0.0, gate_switch_cost_pct=0.0)
    d = simulate_exposure(o, c, zones, GateConfig(), bc)
    # FULL decided at close of day 1 -> no exposure to day-1 return; on day 2 (change day) old
    # exposure 0 earns the overnight gap, new exposure 1 earns open->close only.
    assert d["strategy_ret"].iloc[1] == pytest.approx(0.0)
    assert d["strategy_ret"].iloc[2] == pytest.approx(121 / 110 - 1)
    assert d["strategy_ret"].iloc[3] == pytest.approx(0.0)


def test_gate_backtest_runs_with_warnings(panel, settings):
    rf = compute_regime(panel, settings.gate)
    nb = panel.indices["NIFTYBEES"]
    bt = run_gate_backtest(rf.scores, rf.shock, nb["open"], nb["close"], settings.gate, settings.backtest)
    assert set(bt.per_zone["zone"]) == {"FULL", "REDUCED", "DEFENSIVE"}
    assert any("Survivorship" in w for w in bt.warnings)
    assert len(bt.sensitivity) == 3 + 2 * 6


def test_strategy_backtest_deterministic_and_sane(panel, settings):
    rf = compute_regime(panel, settings.gate)
    ss = compute_stock_signals(panel, settings.scanner, settings.setups)
    a = run_strategy_backtest(panel, ss, rf.zone, settings)
    b = run_strategy_backtest(panel, ss, rf.zone, settings)
    assert a.summary == b.summary
    assert a.summary["trades"] > 0 and (a.equity > 0).all()
    tr = a.trades
    assert (pd.to_datetime(tr["entry_date"]) > pd.to_datetime(tr["signal_date"])).all()
    # No trade risks more than ~1% of equity (+ costs/gap slippage)
    assert tr["net_r"].min() > -3
    rnd = random_benchmark(panel, ss, rf.zone, settings, seeds=2)
    assert len(rnd) == 2


def test_scan_defensive_has_no_plans_but_leaders(panel, settings):
    ss = compute_stock_signals(panel, settings.scanner, settings.setups)
    r = run_scan(panel, ss, "DEFENSIVE", settings, LiveInputs())
    assert r.plans == [] and len(r.rs_leaders) > 0
    assert any("Surveillance" in w for w in r.warnings)


def test_scan_live_filters(panel, settings):
    ss = compute_stock_signals(panel, settings.scanner, settings.setups)
    sym = panel.symbols[0]
    last = panel.dates[-1]
    li = LiveInputs(surveillance=pd.DataFrame({"symbol": [sym], "list_name": ["ASM"]}),
                    bands=pd.Series({panel.symbols[1]: "5"}),
                    board_meetings=pd.DataFrame({"symbol": [panel.symbols[2]],
                                                 "date": [(last + pd.offsets.BDay(2)).strftime("%Y-%m-%d")],
                                                 "purpose": ["Financial Results"]}),
                    series=pd.Series({panel.symbols[3]: "BE"}))
    r = run_scan(panel, ss, "FULL", settings, li)
    reasons = r.rejected.set_index("symbol")["reason"]
    assert "surveillance" in reasons[sym].lower()
    assert "5% price band" in reasons[panel.symbols[1]] or panel.symbols[1] in reasons.index
    assert panel.symbols[3] in reasons.index


def test_pipeline_end_to_end_demo(tmp_settings):
    s = tmp_settings
    st = Storage(s.db_path)
    seed_demo(s, st)
    rep = run_daily(s, st, skip_ai=True)
    assert rep.demo and rep.gate["zone"] in ("FULL", "REDUCED", "DEFENSIVE")
    loaded = load_latest_report(s)
    assert loaded["as_of"] == rep.as_of and "Not investment advice" in loaded["disclaimer"]
    json.dumps(loaded)
    sized = [p for p in rep.plans if p["status"] == "SIZED"]
    assert sum(p["risk_inr"] for p in sized) <= s.account.max_open_risk_pct * s.account.capital_inr + 1
    if rep.gate["zone"] == "DEFENSIVE":
        assert not sized
    j = st.load_table("signal_journal")
    assert len(j) == len(rep.plans)
    assert (s.paths.outputs / "demo" / rep.as_of / "report.json").exists()
