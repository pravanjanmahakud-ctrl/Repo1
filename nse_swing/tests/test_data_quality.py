from __future__ import annotations

from datetime import date, datetime

import numpy as np
import pandas as pd

from swing.data.calendar import IST, expected_latest_session, next_sessions
from swing.data.panel import build_panel
from swing.data.quality import unexplained_jumps, validate_history
from swing.data.storage import Storage
from swing.signals.circuit import infer_band, locked_days

D = pd.bdate_range("2025-01-01", periods=40)


def _ohlcv(closes, highs=None, lows=None, vols=None):
    c = pd.DataFrame({"X": closes}, index=D[: len(closes)])
    h = pd.DataFrame({"X": highs if highs is not None else np.array(closes) * 1.01}, index=c.index)
    lo = pd.DataFrame({"X": lows if lows is not None else np.array(closes) * 0.99}, index=c.index)
    v = pd.DataFrame({"X": vols if vols is not None else np.full(len(closes), 1e6)}, index=c.index)
    return h, lo, c, v


def test_locked_upper_circuit_detected():
    closes = [100.0] * 30 + [105.0]
    vols = [1e6] * 30 + [1e5]
    h, lo, c, v = _ohlcv(closes, highs=[101] * 30 + [105.0], lows=[99] * 30 + [104.9], vols=vols)
    lk = locked_days(h, lo, c, v, 5.0)
    assert bool(lk["X"].iloc[-1]) and lk["X"].iloc[:-1].sum() == 0


def test_high_equals_low_alone_is_not_a_lock():
    closes = [100.0] * 30 + [100.5]
    h, lo, c, v = _ohlcv(closes, highs=[101] * 30 + [100.5], lows=[99] * 30 + [100.5], vols=[1e6] * 31)
    assert not locked_days(h, lo, c, v, 5.0)["X"].any()


def test_full_volume_band_move_is_not_locked():
    closes = [100.0] * 30 + [105.0]
    h, lo, c, v = _ohlcv(closes, highs=[101] * 30 + [105.0], lows=[99] * 30 + [104.9], vols=[1e6] * 31)
    assert not locked_days(h, lo, c, v, 5.0)["X"].iloc[-1]


def test_no_band_never_locks():
    closes = [100.0] * 30 + [120.0]
    h, lo, c, v = _ohlcv(closes, highs=[101] * 30 + [120.0], lows=[99] * 30 + [119.95], vols=[1e6] * 30 + [1e4])
    assert not locked_days(h, lo, c, v, pd.Series({"X": np.nan}))["X"].any()


def test_infer_band():
    assert infer_band(pd.Series([100, 104.9, 100.0, 104.0])) == 5.0
    assert infer_band(pd.Series([100, 130.0])) is None


def test_validate_history_flags_missing_and_stale():
    idx = pd.bdate_range("2025-01-01", periods=300)
    close = pd.DataFrame({"OK": 100.0, "GAPPY": 100.0, "STALE": 100.0}, index=idx)
    close.loc[idx[::10], "GAPPY"] = np.nan
    close.loc[idx[-3:], "STALE"] = np.nan
    res = {r.symbol: r for r in validate_history(close, 260, 0.05)}
    assert res["OK"].ok and not res["GAPPY"].ok and not res["STALE"].ok
    assert "stale" in res["STALE"].reason


def test_unexplained_jump_window():
    c = pd.DataFrame({"X": [100.0] * 10 + [50.0] + [50.0] * 70}, index=pd.bdate_range("2025-01-01", periods=81))
    j = unexplained_jumps(c, 0.25, 60)
    assert j["X"].iloc[10] and j["X"].iloc[69] and not j["X"].iloc[71]


def test_muhurat_masked_from_averages(market, settings):
    m = market
    d = m["ohlcv"]["date"].iloc[300]
    from dataclasses import replace
    cfg = replace(settings.data, muhurat_dates=(d,))
    p = build_panel(m["ohlcv"], m["universe"], cfg, m["bhav"], m["delivery"], m["fii"])
    assert p.volume_avg.loc[d].isna().all() and p.volume.loc[d].notna().all()
    assert p.turnover.loc[d].isna().all()


def test_calendar_helpers():
    assert next_sessions(date(2026, 12, 4), 2, ["2026-12-07"]) == [date(2026, 12, 8), date(2026, 12, 9)]
    sat = datetime(2026, 12, 5, 10, 0, tzinfo=IST)
    assert expected_latest_session(sat) == date(2026, 12, 4)
    fri_morning = datetime(2026, 12, 4, 9, 0, tzinfo=IST)
    assert expected_latest_session(fri_morning) == date(2026, 12, 3)


def test_storage_roundtrip(tmp_path):
    st = Storage(tmp_path / "x.db")
    st.upsert_df("ohlcv", pd.DataFrame([{"symbol": "A", "date": "2026-12-04", "open": 1.0, "high": 2.0,
                                         "low": 0.5, "close": np.float64(1.5), "volume": np.nan,
                                         "source": "t"}]))
    df = st.load_ohlcv(["A"])
    assert df.iloc[0]["close"] == 1.5 and pd.isna(df.iloc[0]["volume"])
    st.set_meta("k", {"a": 1})
    assert st.get_meta("k") == {"a": 1}
    st.log_run("prices", "OK", "2026-12-04")
    assert st.freshness().iloc[0]["status"] == "OK"
