"""IST time helpers and the NSE trading calendar.

Ground truth for "was this a trading session" is data presence (index bars / bhavcopy), not the
weekday: NSE occasionally trades on weekends (e.g. Budget on a Saturday) and holds a one-hour
Diwali Muhurat session.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Iterable
from zoneinfo import ZoneInfo

import pandas as pd

IST = ZoneInfo("Asia/Kolkata")


def now_ist() -> datetime:
    return datetime.now(IST)


def today_ist() -> date:
    return now_ist().date()


def to_date(d: str | date | datetime | pd.Timestamp) -> date:
    if isinstance(d, str):
        return pd.Timestamp(d).date()
    if isinstance(d, (pd.Timestamp, datetime)):
        return d.date()
    return d


def muhurat_mask(index: pd.DatetimeIndex, muhurat_dates: Iterable[str]) -> pd.Series:
    """Boolean Series (by index) marking Muhurat sessions."""
    md = {pd.Timestamp(d) for d in muhurat_dates}
    return pd.Series([d in md for d in index], index=index)


def next_sessions(start: date, n: int, holidays: Iterable[date | str] = ()) -> list[date]:
    """The next `n` expected sessions after `start` (weekdays minus known holidays).

    Weekend special sessions cannot be predicted; this is used only for forward-looking
    windows (results blackout, event overlay), where a conservative estimate is fine.
    """
    hol = {to_date(h) for h in holidays}
    out: list[date] = []
    d = start
    while len(out) < n:
        d += timedelta(days=1)
        if d.weekday() < 5 and d not in hol:
            out.append(d)
    return out


def sessions_between(index: pd.DatetimeIndex, start: pd.Timestamp, end: pd.Timestamp) -> int:
    """Number of observed sessions in (start, end]."""
    return int(((index > start) & (index <= end)).sum())


def expected_latest_session(now: datetime, holidays: Iterable[date | str] = (),
                            publish_hour: int = 18) -> date:
    """The most recent session whose EOD files should exist at `now` (IST)."""
    hol = {to_date(h) for h in holidays}
    d = now.astimezone(IST).date()
    if now.astimezone(IST).hour < publish_hour:
        d -= timedelta(days=1)
    while d.weekday() >= 5 or d in hol:
        d -= timedelta(days=1)
    return d
