"""No look-ahead: a signal for date T must not change when data after T is removed or altered."""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from swing.signals.regime import compute_regime
from swing.signals.stock_factors import compute_stock_signals


def _cut_dates(panel, n=3, seed=1):
    rng = np.random.default_rng(seed)
    idx = rng.choice(np.arange(420, len(panel.dates) - 30), size=n, replace=False)
    return [panel.dates[i] for i in sorted(idx)]


def _assert_frame_prefix_equal(full: pd.DataFrame | pd.Series, cut: pd.DataFrame | pd.Series, name: str):
    a = full.loc[: cut.index[-1]]
    pd.testing.assert_frame_equal(a.to_frame() if isinstance(a, pd.Series) else a,
                                  cut.to_frame() if isinstance(cut, pd.Series) else cut,
                                  check_dtype=False, obj=name, rtol=1e-9, atol=1e-9)


def test_regime_signals_have_no_lookahead(panel, settings):
    full = compute_regime(panel, settings.gate)
    for t in _cut_dates(panel):
        cut = compute_regime(panel.truncate(t), settings.gate)
        _assert_frame_prefix_equal(full.scores, cut.scores, f"regime scores @ {t:%Y-%m-%d}")
        _assert_frame_prefix_equal(full.composite, cut.composite, "composite")
        assert list(full.zone.loc[:t]) == list(cut.zone), "zones changed when future data removed"


@pytest.mark.parametrize("frame", ["score", "setup", "trigger", "stop", "passed", "extended", "rs_pct"])
def test_stock_signals_have_no_lookahead(panel, settings, frame):
    full = compute_stock_signals(panel, settings.scanner, settings.setups)
    for t in _cut_dates(panel, n=2, seed=3):
        cut = compute_stock_signals(panel.truncate(t), settings.scanner, settings.setups)
        _assert_frame_prefix_equal(getattr(full, frame).astype(float), getattr(cut, frame).astype(float),
                                   f"{frame} @ {t:%Y-%m-%d}")


def test_altering_future_bars_does_not_change_past(panel, settings):
    """Scramble every bar after T; values up to T must be identical."""
    t = panel.dates[500]
    p2 = panel.truncate(panel.dates[-1])
    rng = np.random.default_rng(0)
    for name in ("open", "high", "low", "close", "volume", "volume_avg", "turnover", "deliv_qty"):
        df = getattr(p2, name).copy()
        mask = df.index > t
        df.loc[mask] = df.loc[mask].to_numpy() * rng.uniform(0.5, 1.5, size=df.loc[mask].shape)
        setattr(p2, name, df)
    a = compute_stock_signals(panel, settings.scanner, settings.setups)
    b = compute_stock_signals(p2, settings.scanner, settings.setups)
    pd.testing.assert_frame_equal(a.score.loc[:t], b.score.loc[:t])
    pd.testing.assert_frame_equal(a.setup.loc[:t], b.setup.loc[:t])
    ra = compute_regime(panel, settings.gate)
    rb = compute_regime(p2, settings.gate)
    pd.testing.assert_frame_equal(ra.scores.loc[:t], rb.scores.loc[:t])
