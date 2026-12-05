"""Daily OHLCV history via yfinance, reconciled against NSE bhavcopy.

`auto_adjust=False` and the `Close` column: split/bonus-adjusted but NOT dividend-adjusted,
so the latest bar equals the real traded price and every level is directly orderable.
"""
from __future__ import annotations

import logging
import time
from datetime import date, timedelta
from typing import Sequence

import pandas as pd

from swing.config import DataConfig
from swing.data.storage import Storage

log = logging.getLogger(__name__)


def to_yf(symbol: str) -> str:
    return symbol if symbol.startswith("^") or "=" in symbol or symbol.endswith(".NS") else f"{symbol}.NS"


def from_yf(ticker: str, index_map: dict[str, str]) -> str:
    rev = {v: k for k, v in index_map.items()}
    if ticker in rev:
        return rev[ticker]
    return ticker[:-3] if ticker.endswith(".NS") else ticker


def _download(tickers: list[str], start: date, end: date, cfg: DataConfig) -> pd.DataFrame:
    import yfinance as yf  # imported lazily: tests never need it

    last: Exception | None = None
    for attempt in range(cfg.max_retries):
        try:
            raw = yf.download(tickers=tickers, start=start.isoformat(),
                              end=(end + timedelta(days=1)).isoformat(), interval="1d",
                              auto_adjust=False, actions=False, group_by="ticker",
                              threads=True, progress=False)
            return raw
        except Exception as exc:  # noqa: BLE001
            last = exc
            time.sleep(cfg.backoff_base_s * 2 ** attempt)
    raise RuntimeError(f"yfinance failed for batch starting {tickers[:3]}: {last}")


def yf_frame_to_long(raw: pd.DataFrame, tickers: list[str], index_map: dict[str, str]) -> pd.DataFrame:
    """Convert a yfinance multi-ticker frame into long rows."""
    out = []
    if raw is None or raw.empty:
        return pd.DataFrame(columns=["symbol", "date", "open", "high", "low", "close", "volume", "source"])
    multi = isinstance(raw.columns, pd.MultiIndex)
    for t in tickers:
        try:
            sub = raw[t] if multi else raw
        except KeyError:
            continue
        sub = sub.rename(columns=str.lower)
        if "close" not in sub:
            continue
        sub = sub.dropna(subset=["close"])
        if sub.empty:
            continue
        df = pd.DataFrame({
            "symbol": from_yf(t, index_map),
            "date": pd.to_datetime(sub.index).tz_localize(None).strftime("%Y-%m-%d"),
            "open": sub["open"].to_numpy(), "high": sub["high"].to_numpy(),
            "low": sub["low"].to_numpy(), "close": sub["close"].to_numpy(),
            "volume": sub.get("volume", pd.Series(0.0, index=sub.index)).fillna(0).to_numpy(),
            "source": "yfinance",
        })
        out.append(df)
    return pd.concat(out, ignore_index=True) if out else pd.DataFrame()


def update_prices(storage: Storage, symbols: Sequence[str], cfg: DataConfig, today: date) -> dict[str, str]:
    """Incrementally fetch missing dates. Returns {symbol: error} for failures."""
    index_map = cfg.yf_index_tickers
    all_syms = list(symbols) + list(index_map.keys())
    last = storage.last_dates()
    full_start = today - timedelta(days=int(365.25 * cfg.history_years))
    errors: dict[str, str] = {}

    # Group by start date so a fresh symbol does not force a 6-year refetch of everything.
    groups: dict[date, list[str]] = {}
    for s in all_syms:
        ld = last.get(s)
        start = full_start if ld is None else pd.Timestamp(ld).date() - timedelta(days=5)
        if start >= today:
            continue
        groups.setdefault(start, []).append(s)

    for start, syms in sorted(groups.items()):
        for i in range(0, len(syms), cfg.yf_batch_size):
            batch = syms[i:i + cfg.yf_batch_size]
            tickers = [index_map.get(s, to_yf(s)) for s in batch]
            try:
                raw = _download(tickers, start, today, cfg)
                long = yf_frame_to_long(raw, tickers, index_map)
                storage.upsert_df("ohlcv", long)
                got = set(long["symbol"]) if not long.empty else set()
                for s in batch:
                    if s not in got:
                        errors[s] = "no data returned"
            except Exception as exc:  # noqa: BLE001
                for s in batch:
                    errors[s] = str(exc)
                log.error("Price batch failed: %s", exc)
    return errors


def reconcile_with_bhavcopy(storage: Storage, d: str, tolerance: float) -> list[str]:
    """Make the latest bar match NSE's official close.

    - yfinance close differs from bhavcopy by > tolerance -> overwrite with bhavcopy OHLCV.
    - yfinance lacks the session -> insert the bhavcopy bar.
    Returns symbols that were corrected (logged).
    """
    bhav = storage.query("SELECT symbol, open, high, low, close, volume FROM bhavcopy "
                         "WHERE date = ? AND series = 'EQ'", (d,))
    if bhav.empty:
        return []
    yf = storage.query("SELECT symbol, close FROM ohlcv WHERE date = ?", (d,))
    merged = bhav.merge(yf, on="symbol", how="left", suffixes=("", "_yf"))
    bad = merged[merged["close_yf"].isna() |
                 ((merged["close_yf"] - merged["close"]).abs() / merged["close"] > tolerance)]
    universe = set(storage.query("SELECT symbol FROM universe")["symbol"])
    bad = bad[bad["symbol"].isin(universe)]
    if bad.empty:
        return []
    fix = bad[["symbol", "open", "high", "low", "close", "volume"]].copy()
    fix.insert(1, "date", d)
    fix["source"] = "bhavcopy"
    storage.upsert_df("ohlcv", fix)
    for s in fix["symbol"]:
        log.info("Reconciled %s on %s with NSE bhavcopy", s, d)
    return list(fix["symbol"])
