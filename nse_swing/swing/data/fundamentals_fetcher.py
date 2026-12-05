"""Fundamentals from Screener.in company pages (cached per symbol), yfinance fallback.

Screener is fetched politely (>= 2 s between requests) and only when the cache is older than
`fundamentals_max_age_days` or results were declared after the last fetch. Respect
Screener.in's terms of use; this is for personal research.
"""
from __future__ import annotations

import json
import logging
import re
from datetime import datetime
from typing import Any

import pandas as pd
from bs4 import BeautifulSoup

from swing.config import DataConfig
from swing.data.calendar import now_ist
from swing.data.http import FetchError, RateLimitedSession
from swing.data.storage import Storage

log = logging.getLogger(__name__)

SECTIONS = {"quarters": "quarters", "profit-loss": "profit_loss", "balance-sheet": "balance_sheet",
            "cash-flow": "cash_flow", "ratios": "ratios", "shareholding": "shareholding"}


def _clean_label(s: str) -> str:
    s = s.replace("\xa0", " ").replace("+", "").strip()
    return re.sub(r"\s+", " ", s)


def _to_float(s: str) -> float | None:
    s = (s or "").replace(",", "").replace("%", "").replace("₹", "").replace("Cr.", "").strip()
    if s in ("", "-", "—"):
        return None
    try:
        return float(s)
    except ValueError:
        return None


def parse_screener(html: str) -> dict[str, Any]:
    """Parse Screener company HTML into {section: {"periods": [...], "rows": {label: [values]}}}."""
    soup = BeautifulSoup(html, "lxml")
    out: dict[str, Any] = {}
    for sec_id, key in SECTIONS.items():
        sec = soup.find("section", id=sec_id)
        table = sec.find("table") if sec else None
        if table is None:
            continue
        head = table.find("thead")
        periods = [_clean_label(th.get_text()) for th in head.find_all("th")][1:] if head else []
        rows: dict[str, list[float | None]] = {}
        body = table.find("tbody") or table
        for tr in body.find_all("tr"):
            tds = tr.find_all("td")
            if len(tds) < 2:
                continue
            label = _clean_label(tds[0].get_text())
            if label and label not in rows:
                rows[label] = [_to_float(td.get_text()) for td in tds[1:]]
        out[key] = {"periods": periods, "rows": rows}
    top: dict[str, float | None] = {}
    ul = soup.find(id="top-ratios")
    if ul:
        for li in ul.find_all("li"):
            name = li.find(class_="name")
            num = li.find(class_="number")
            if name and num:
                top[_clean_label(name.get_text())] = _to_float(num.get_text())
    out["top_ratios"] = top
    return out


def yfinance_fundamentals(symbol: str) -> dict[str, Any]:
    """Minimal fallback in the same structure (quarterly sales / net profit / operating profit)."""
    import yfinance as yf

    t = yf.Ticker(f"{symbol}.NS")
    q = t.quarterly_income_stmt
    if q is None or q.empty:
        raise FetchError(f"yfinance fundamentals empty for {symbol}")
    q = q.iloc[:, ::-1]  # oldest -> newest like Screener
    periods = [f"{c:%b %Y}" for c in q.columns]

    def row(name: str) -> list[float | None]:
        if name not in q.index:
            return [None] * len(periods)
        return [None if pd.isna(v) else float(v) / 1e7 for v in q.loc[name]]

    return {"quarters": {"periods": periods, "rows": {
        "Sales": row("Total Revenue"), "Net Profit": row("Net Income"),
        "Operating Profit": row("Operating Income"), "Profit before tax": row("Pretax Income")}},
        "top_ratios": {}, "source_note": "yfinance fallback: limited metrics"}


class FundamentalsFetcher:
    def __init__(self, cfg: DataConfig, storage: Storage):
        self.cfg = cfg
        self.storage = storage
        self.http = RateLimitedSession(cfg.screener_min_interval_s, cfg.request_timeout_s,
                                       cfg.max_retries, cfg.backoff_base_s)

    def _cached(self, symbol: str) -> tuple[dict[str, Any] | None, datetime | None, str]:
        df = self.storage.query("SELECT fetched_at, source, payload FROM fundamentals_cache WHERE symbol = ?",
                                (symbol,))
        if df.empty:
            return None, None, ""
        return json.loads(df["payload"].iloc[0]), pd.Timestamp(df["fetched_at"].iloc[0]).to_pydatetime(), \
            df["source"].iloc[0]

    def get(self, symbol: str, last_results_date: str | None = None) -> tuple[dict[str, Any] | None, str]:
        payload, fetched, source = self._cached(symbol)
        fresh = fetched is not None and (now_ist().replace(tzinfo=None) - fetched.replace(tzinfo=None)).days \
            < self.cfg.fundamentals_max_age_days
        if fresh and last_results_date and fetched is not None:
            fresh = pd.Timestamp(last_results_date) < pd.Timestamp(fetched.replace(tzinfo=None))
        if payload is not None and fresh:
            return payload, source
        for variant in ("consolidated/", ""):
            try:
                html = self.http.get(self.cfg.urls.screener_company.format(symbol=symbol, variant=variant)).text
                parsed = parse_screener(html)
                if parsed.get("quarters", {}).get("rows"):
                    self._store(symbol, parsed, f"screener:{variant or 'standalone'}")
                    return parsed, f"screener:{variant or 'standalone'}"
            except Exception as exc:  # noqa: BLE001
                log.warning("Screener %s (%s) failed: %s", symbol, variant or "standalone", exc)
        try:
            parsed = yfinance_fundamentals(symbol)
            self._store(symbol, parsed, "yfinance")
            return parsed, "yfinance"
        except Exception as exc:  # noqa: BLE001
            log.warning("yfinance fundamentals %s failed: %s", symbol, exc)
        if payload is not None:
            return payload, source + " (stale cache)"
        return None, "unavailable"

    def _store(self, symbol: str, payload: dict[str, Any], source: str) -> None:
        self.storage.upsert_df("fundamentals_cache", pd.DataFrame([{
            "symbol": symbol, "fetched_at": now_ist().isoformat(timespec="seconds"),
            "source": source, "payload": json.dumps(payload)}]))
