"""SQLite storage. Long-format tables keyed by (symbol, date); dates stored as ISO strings."""
from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any, Iterator, Sequence

import pandas as pd

from swing.data.calendar import now_ist

SCHEMA: dict[str, str] = {
    "ohlcv": """CREATE TABLE IF NOT EXISTS ohlcv (
        symbol TEXT, date TEXT, open REAL, high REAL, low REAL, close REAL, volume REAL,
        source TEXT, PRIMARY KEY (symbol, date))""",
    "bhavcopy": """CREATE TABLE IF NOT EXISTS bhavcopy (
        symbol TEXT, series TEXT, date TEXT, open REAL, high REAL, low REAL, close REAL,
        prev_close REAL, volume REAL, turnover_inr REAL, PRIMARY KEY (symbol, series, date))""",
    "delivery": """CREATE TABLE IF NOT EXISTS delivery (
        symbol TEXT, date TEXT, traded_qty REAL, deliv_qty REAL, deliv_pct REAL,
        PRIMARY KEY (symbol, date))""",
    "fii_dii": """CREATE TABLE IF NOT EXISTS fii_dii (
        date TEXT PRIMARY KEY, fii_net REAL, dii_net REAL)""",
    "surveillance": """CREATE TABLE IF NOT EXISTS surveillance (
        date TEXT, symbol TEXT, list_name TEXT, PRIMARY KEY (date, symbol, list_name))""",
    "price_bands": """CREATE TABLE IF NOT EXISTS price_bands (
        date TEXT, symbol TEXT, series TEXT, band TEXT, PRIMARY KEY (date, symbol, series))""",
    "corp_actions": """CREATE TABLE IF NOT EXISTS corp_actions (
        symbol TEXT, ex_date TEXT, purpose TEXT, PRIMARY KEY (symbol, ex_date, purpose))""",
    "events": """CREATE TABLE IF NOT EXISTS events (
        symbol TEXT, date TEXT, purpose TEXT, PRIMARY KEY (symbol, date, purpose))""",
    "holidays": """CREATE TABLE IF NOT EXISTS holidays (date TEXT PRIMARY KEY, description TEXT)""",
    "universe": """CREATE TABLE IF NOT EXISTS universe (
        symbol TEXT PRIMARY KEY, company TEXT, industry TEXT, isin TEXT, list_date TEXT)""",
    "fundamentals_cache": """CREATE TABLE IF NOT EXISTS fundamentals_cache (
        symbol TEXT PRIMARY KEY, fetched_at TEXT, source TEXT, payload TEXT)""",
    "claude_cache": """CREATE TABLE IF NOT EXISTS claude_cache (
        key TEXT PRIMARY KEY, symbol TEXT, created_at TEXT, payload TEXT,
        input_tokens INTEGER, output_tokens INTEGER)""",
    "signal_journal": """CREATE TABLE IF NOT EXISTS signal_journal (
        run_date TEXT, symbol TEXT, status TEXT, reason TEXT, score REAL, final_score REAL,
        setup TEXT, grade TEXT, trigger REAL, limit_high REAL, stop REAL, validity INTEGER,
        zone TEXT, sector TEXT, close REAL, atr REAL, triggered INTEGER, fill_date TEXT, fill_price REAL,
        outcome_r REAL, exit_reason TEXT, ret5 REAL, ret10 REAL, ret20 REAL,
        bench5 REAL, bench10 REAL, bench20 REAL, evaluated_at TEXT,
        PRIMARY KEY (run_date, symbol))""",
    "positions": """CREATE TABLE IF NOT EXISTS positions (
        id INTEGER PRIMARY KEY AUTOINCREMENT, symbol TEXT, sector TEXT, entry_date TEXT,
        entry_price REAL, qty INTEGER, initial_stop REAL, stop REAL, exit_date TEXT,
        exit_price REAL, notes TEXT)""",
    "gate_history": """CREATE TABLE IF NOT EXISTS gate_history (
        date TEXT PRIMARY KEY, composite REAL, smoothed REAL, zone TEXT, multiplier REAL,
        payload TEXT)""",
    "run_log": """CREATE TABLE IF NOT EXISTS run_log (
        run_at TEXT, source TEXT, status TEXT, data_as_of TEXT, message TEXT)""",
    "meta": """CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT)""",
}


class Storage:
    """Thin SQLite wrapper with upserts from DataFrames."""

    def __init__(self, path: Path | str):
        self.path = Path(path)
        if str(path) != ":memory:":
            self.path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(path), check_same_thread=False)
        self._conn.execute("PRAGMA journal_mode=WAL") if str(path) != ":memory:" else None
        for ddl in SCHEMA.values():
            self._conn.execute(ddl)
        self._conn.commit()

    @contextmanager
    def tx(self) -> Iterator[sqlite3.Connection]:
        try:
            yield self._conn
            self._conn.commit()
        except Exception:
            self._conn.rollback()
            raise

    def close(self) -> None:
        self._conn.close()

    # ---------------------------------------------------------------- generic
    def upsert_df(self, table: str, df: pd.DataFrame) -> int:
        if df is None or df.empty:
            return 0
        cols = list(df.columns)
        placeholders = ",".join("?" for _ in cols)
        sql = f"INSERT OR REPLACE INTO {table} ({','.join(cols)}) VALUES ({placeholders})"
        rows = [tuple(_py(v) for v in rec) for rec in df.itertuples(index=False, name=None)]
        with self.tx() as c:
            c.executemany(sql, rows)
        return len(rows)

    def execute(self, sql: str, params: Sequence[Any] = ()) -> None:
        with self.tx() as c:
            c.execute(sql, params)

    def query(self, sql: str, params: Sequence[Any] = ()) -> pd.DataFrame:
        return pd.read_sql_query(sql, self._conn, params=list(params))

    def scalar(self, sql: str, params: Sequence[Any] = ()) -> Any:
        row = self._conn.execute(sql, params).fetchone()
        return None if row is None else row[0]

    # ---------------------------------------------------------------- meta / log
    def set_meta(self, key: str, value: Any) -> None:
        self.execute("INSERT OR REPLACE INTO meta (key, value) VALUES (?, ?)",
                     (key, json.dumps(value, default=str)))

    def get_meta(self, key: str, default: Any = None) -> Any:
        raw = self.scalar("SELECT value FROM meta WHERE key = ?", (key,))
        return default if raw is None else json.loads(raw)

    def log_run(self, source: str, status: str, data_as_of: str | None, message: str = "") -> None:
        self.execute("INSERT INTO run_log VALUES (?, ?, ?, ?, ?)",
                     (now_ist().isoformat(timespec="seconds"), source, status, data_as_of, message))

    def freshness(self) -> pd.DataFrame:
        """Latest status per source."""
        return self.query(
            """SELECT r.source, r.status, r.data_as_of, r.run_at, r.message FROM run_log r
               JOIN (SELECT source, MAX(run_at) m FROM run_log GROUP BY source) x
               ON r.source = x.source AND r.run_at = x.m ORDER BY r.source""")

    # ---------------------------------------------------------------- market data
    def last_dates(self, table: str = "ohlcv") -> dict[str, str]:
        df = self.query(f"SELECT symbol, MAX(date) d FROM {table} GROUP BY symbol")
        return dict(zip(df["symbol"], df["d"]))

    def load_ohlcv(self, symbols: Sequence[str] | None = None, start: str | None = None) -> pd.DataFrame:
        sql = "SELECT symbol, date, open, high, low, close, volume FROM ohlcv"
        clauses, params = [], []
        if symbols is not None:
            clauses.append(f"symbol IN ({','.join('?' for _ in symbols)})")
            params.extend(symbols)
        if start:
            clauses.append("date >= ?")
            params.append(start)
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        df = self.query(sql, params)
        df["date"] = pd.to_datetime(df["date"])
        return df

    def load_table(self, table: str) -> pd.DataFrame:
        return self.query(f"SELECT * FROM {table}")


def _py(v: Any) -> Any:
    """Convert numpy/pandas scalars to plain Python for sqlite3."""
    if v is None:
        return None
    if isinstance(v, (pd.Timestamp, datetime)):
        return v.strftime("%Y-%m-%d")
    if hasattr(v, "item"):
        try:
            v = v.item()
        except (ValueError, AttributeError):
            pass
    if isinstance(v, float) and v != v:  # NaN
        return None
    return v
