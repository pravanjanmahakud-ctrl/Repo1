from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from swing.config import GateConfig
from swing.signals.indicators import linear_map
from swing.signals.regime import (assign_zones, breadth, build_gate_result, composite_score,
                                  compute_regime, follow_through, index_trend, load_events, pcr_score,
                                  volatility)

CFG = GateConfig()
IDX = pd.bdate_range("2023-01-02", periods=400)


def test_index_trend_full_score_in_steady_uptrend():
    mkt = pd.Series(np.linspace(100, 200, len(IDX)), index=IDX)
    s = index_trend(mkt, CFG)
    assert s.iloc[-1] == 100
    assert s.iloc[:199].isna().all()


def test_index_trend_zero_in_steady_downtrend():
    mkt = pd.Series(np.linspace(200, 100, len(IDX)), index=IDX)
    assert index_trend(mkt, CFG).iloc[-1] == 0


def test_breadth_mapping_endpoints():
    comp = pd.DataFrame({"pct_above_200": [25.0, 75.0, 50.0], "pct_above_50": [20.0, 80.0, 50.0],
                         "nhnl_10d": [-5.0, 5.0, 0.0]})
    b = breadth(comp, CFG)
    assert b.tolist() == pytest.approx([0.0, 100.0, 50.0])


def test_linear_map_inverted_and_clipped():
    assert linear_map(0.90, 1.15, 0.90) == 100
    assert linear_map(1.20, 1.15, 0.90) == 0
    assert linear_map(1.025, 1.15, 0.90) == pytest.approx(50.0)


def test_volatility_penalizes_high_and_rising_vix():
    calm = pd.Series(np.r_[np.full(300, 15.0), np.linspace(15, 11, 100)], index=IDX)
    panic = pd.Series(np.r_[np.full(300, 15.0), np.linspace(15, 30, 100)], index=IDX)
    v_calm, *_ = volatility(calm, CFG)
    v_panic, *_ = volatility(panic, CFG)
    assert v_calm.iloc[-1] > 70
    assert v_panic.iloc[-1] < 20


def test_follow_through_counts_only_known_outcomes():
    dates = pd.bdate_range("2024-01-01", periods=120)
    close = pd.DataFrame(100.0, index=dates, columns=[f"S{i}" for i in range(30)])
    high = close.copy()
    # Every stock breaks out at row 80 and holds (+1% per day afterwards).
    for k in range(80, 120):
        close.iloc[k] = 100 * (1.01 ** (k - 79))
    high = close * 1.001
    score, rate = follow_through(close, high, CFG)
    # Outcome known only after horizon + 1 sessions.
    assert np.isnan(rate.iloc[80 + CFG.ft_horizon])
    assert rate.iloc[80 + CFG.ft_horizon + 1] == pytest.approx(1.0)
    assert score.iloc[80 + CFG.ft_horizon + 1] == 100


def test_composite_renormalizes_when_signal_missing():
    scores = pd.DataFrame({"index_trend": [80.0], "breadth": [60.0], "breakout_follow_through": [np.nan],
                           "volatility": [40.0], "risk_appetite": [np.nan], "flows_fx": [np.nan]})
    w = CFG.weights
    expect = (80 * w["index_trend"] + 60 * w["breadth"] + 40 * w["volatility"]) / \
             (w["index_trend"] + w["breadth"] + w["volatility"])
    assert composite_score(scores, w).iloc[0] == pytest.approx(expect)


def test_composite_unavailable_if_too_little_weight():
    scores = pd.DataFrame({"index_trend": [np.nan], "breadth": [np.nan], "breakout_follow_through": [np.nan],
                           "volatility": [40.0], "risk_appetite": [np.nan], "flows_fx": [np.nan]})
    assert np.isnan(composite_score(scores, CFG.weights).iloc[0])


def _zones(values, shocks=None):
    s = pd.Series(values, dtype=float)
    sh = pd.Series(shocks or [False] * len(values))
    return assign_zones(s, sh, CFG).tolist()


def test_hysteresis_upgrade_needs_three_closes():
    z = _zones([50, 75, 75, 50, 75, 75, 75])
    assert z == ["REDUCED"] * 6 + ["FULL"]


def test_hysteresis_downgrade_needs_two_closes():
    z = _zones([75, 30, 75, 30, 30])
    assert z == ["FULL", "FULL", "FULL", "FULL", "DEFENSIVE"]


def test_shock_drops_one_zone_immediately():
    z = _zones([75, 75, 75], [False, True, False])
    assert z == ["FULL", "REDUCED", "REDUCED"]


def test_pcr_score_bands():
    assert pcr_score(1.1, CFG) == 100
    assert pcr_score(0.7, CFG) == 0
    assert pcr_score(1.6, CFG) == 0
    assert pcr_score(None, CFG) is None


def test_events_file_is_lenient(tmp_path):
    p = tmp_path / "events.yaml"
    p.write_text("events:\n  - date: 2027-02-01\n    name: Union Budget\n  - nonsense\n  - date: notadate\n")
    ev = load_events(p)
    assert len(ev) == 1 and ev[0]["name"] == "Union Budget"
    p.write_text(":::: not yaml [")
    assert load_events(p) == []


def test_gate_result_on_synthetic_panel(panel, settings):
    rf = compute_regime(panel, settings.gate)
    g = build_gate_result(rf, settings.gate, pcr=1.2, events=["Union Budget on 01-Feb-2027"],
                          governor={"multiplier": 0.5})
    assert g.zone in ("FULL", "REDUCED", "DEFENSIVE")
    assert g.signals["pcr"]["weight"] == 0.0 and g.signals["pcr"]["status"] == "INFO_ONLY"
    assert g.multiplier <= settings.gate.event_multiplier_cap * 0.5 + 1e-9
    assert len(g.contributors_positive) == 2
