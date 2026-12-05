"""Wide (dates x symbols) market panel shared by the gate, scanner and backtests.

One code path computes every signal for every date, so the backtest and the live scan
cannot drift apart.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from swing.config import DataConfig
from swing.data.calendar import muhurat_mask
from swing.data.storage import Storage

INDEX_KEYS = ("NIFTY50", "NIFTY500", "INDIAVIX", "USDINR", "NIFTYBEES")


@dataclass
class Panel:
    open: pd.DataFrame
    high: pd.DataFrame
    low: pd.DataFrame
    close: pd.DataFrame
    volume: pd.DataFrame          # raw volume
    volume_avg: pd.DataFrame      # Muhurat sessions masked to NaN, for averages
    turnover: pd.DataFrame        # INR; bhavcopy when present else close*volume
    deliv_qty: pd.DataFrame       # NaN where unavailable
    deliv_pct: pd.DataFrame
    indices: dict[str, pd.DataFrame] = field(default_factory=dict)   # key -> OHLCV frame
    fii: pd.Series = field(default_factory=lambda: pd.Series(dtype=float))
    industry: pd.Series = field(default_factory=lambda: pd.Series(dtype=object))
    series: pd.Series = field(default_factory=lambda: pd.Series(dtype=object))
    turnover_is_estimate: bool = True

    @property
    def dates(self) -> pd.DatetimeIndex:
        return self.close.index

    @property
    def symbols(self) -> list[str]:
        return list(self.close.columns)

    def has_delivery(self) -> bool:
        return bool(self.deliv_qty.notna().any().any())

    def truncate(self, end: pd.Timestamp) -> "Panel":
        """Copy of the panel with all data after `end` removed (look-ahead tests, backtests)."""
        def cut(df: pd.DataFrame) -> pd.DataFrame:
            return df.loc[:end]
        return Panel(
            open=cut(self.open), high=cut(self.high), low=cut(self.low), close=cut(self.close),
            volume=cut(self.volume), volume_avg=cut(self.volume_avg), turnover=cut(self.turnover),
            deliv_qty=cut(self.deliv_qty), deliv_pct=cut(self.deliv_pct),
            indices={k: cut(v) for k, v in self.indices.items()},
            fii=self.fii.loc[:end], industry=self.industry, series=self.series,
            turnover_is_estimate=self.turnover_is_estimate)

    def index_close(self, key: str) -> pd.Series:
        df = self.indices.get(key)
        if df is None or df.empty:
            return pd.Series(np.nan, index=self.dates)
        return df["close"].reindex(self.dates)


def build_panel(long: pd.DataFrame, universe: pd.DataFrame, cfg: DataConfig,
                bhav: pd.DataFrame | None = None, delivery: pd.DataFrame | None = None,
                fii: pd.DataFrame | None = None, min_coverage: float = 0.5) -> Panel:
    """Build a Panel from long OHLCV rows (+ optional bhavcopy turnover and delivery)."""
    long = long.copy()
    long["date"] = pd.to_datetime(long["date"])
    idx_rows = long[long["symbol"].isin(INDEX_KEYS)]
    stk = long[long["symbol"].isin(set(universe["symbol"]))]

    def wide(col: str) -> pd.DataFrame:
        return stk.pivot_table(index="date", columns="symbol", values=col, aggfunc="last").sort_index()

    close = wide("close")
    # Calendar = sessions where at least `min_coverage` of symbols traded (data presence).
    coverage = close.notna().sum(axis=1) / max(close.shape[1], 1)
    sessions = close.index[coverage >= min_coverage]
    close = close.reindex(sessions)
    frames = {c: wide(c).reindex(index=sessions, columns=close.columns)
              for c in ("open", "high", "low", "volume")}

    mm = muhurat_mask(sessions, cfg.muhurat_dates)
    vol_avg = frames["volume"].copy()
    vol_avg.loc[mm.to_numpy()] = np.nan

    turnover = close * frames["volume"]
    estimate = True
    if bhav is not None and not bhav.empty:
        b = bhav[bhav["series"] == "EQ"].copy()
        b["date"] = pd.to_datetime(b["date"])
        bt = b.pivot_table(index="date", columns="symbol", values="turnover_inr", aggfunc="last")
        bt = bt.reindex(index=sessions, columns=close.columns)
        turnover = bt.combine_first(turnover)
        estimate = bool(bt.isna().all().all())
    turnover.loc[mm.to_numpy()] = np.nan

    dq = pd.DataFrame(np.nan, index=sessions, columns=close.columns)
    dp = dq.copy()
    if delivery is not None and not delivery.empty:
        d = delivery.copy()
        d["date"] = pd.to_datetime(d["date"])
        dq = d.pivot_table(index="date", columns="symbol", values="deliv_qty", aggfunc="last") \
            .reindex(index=sessions, columns=close.columns)
        dp = d.pivot_table(index="date", columns="symbol", values="deliv_pct", aggfunc="last") \
            .reindex(index=sessions, columns=close.columns)
        dq.loc[mm.to_numpy()] = np.nan
        dp.loc[mm.to_numpy()] = np.nan

    indices = {}
    for key in INDEX_KEYS:
        sub = idx_rows[idx_rows["symbol"] == key].set_index("date").sort_index()
        if not sub.empty:
            indices[key] = sub[["open", "high", "low", "close", "volume"]].reindex(sessions)

    fii_s = pd.Series(dtype=float)
    if fii is not None and not fii.empty:
        f = fii.dropna(subset=["fii_net"]).copy()
        f["date"] = pd.to_datetime(f["date"])
        fii_s = f.set_index("date")["fii_net"].sort_index()

    uni = universe.set_index("symbol")
    industry = uni["industry"].reindex(close.columns).fillna("Unknown")
    series = pd.Series("EQ", index=close.columns)
    return Panel(open=frames["open"], high=frames["high"], low=frames["low"], close=close,
                 volume=frames["volume"], volume_avg=vol_avg, turnover=turnover,
                 deliv_qty=dq, deliv_pct=dp, indices=indices, fii=fii_s,
                 industry=industry, series=series, turnover_is_estimate=estimate)


def load_panel(storage: Storage, cfg: DataConfig, start: str | None = None) -> Panel:
    universe = storage.load_table("universe")
    if universe.empty:
        raise RuntimeError("Universe is empty: run the data refresh first.")
    syms = list(universe["symbol"]) + list(INDEX_KEYS)
    long = storage.load_ohlcv(syms, start)
    if long.empty:
        raise RuntimeError("No price history in the cache: run the data refresh first.")
    bhav = storage.query("SELECT symbol, series, date, turnover_inr FROM bhavcopy" +
                         (" WHERE date >= ?" if start else ""), [start] if start else [])
    deliv = storage.query("SELECT symbol, date, deliv_qty, deliv_pct FROM delivery" +
                          (" WHERE date >= ?" if start else ""), [start] if start else [])
    fii = storage.load_table("fii_dii")
    return build_panel(long, universe, cfg, bhav, deliv, fii)
