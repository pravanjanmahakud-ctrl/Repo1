"""Vedic Hora engine.

Rules implemented:

* The Vedic day (*vara*) runs from sunrise to the next sunrise. Before
  sunrise, the previous weekday's lord is still in force.
* Day horas = (sunset − sunrise) / 12, night horas = (next sunrise − sunset) / 12.
  They are unequal and change daily – no fixed 60-minute slots.
* Hora 1 belongs to the weekday lord; then the Chaldean order
  Sun → Venus → Mercury → Moon → Saturn → Jupiter → Mars repeats for 24 horas.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta, timezone, tzinfo
from functools import lru_cache
from zoneinfo import ZoneInfo

from .ephemeris import GeoPos, next_sun_event
from .planets import CHALDEAN_ORDER, VARA_NAMES, WEEKDAY_LORDS, Planet


@dataclass(frozen=True)
class Location:
    """A named place with timezone."""

    name: str
    lat: float
    lon: float
    tz: str = "Asia/Kolkata"
    alt: float = 0.0

    @property
    def zone(self) -> tzinfo:
        return ZoneInfo(self.tz)

    @property
    def geo(self) -> GeoPos:
        return GeoPos(self.lat, self.lon, self.alt)


@dataclass(frozen=True)
class Hora:
    """One planetary hour."""

    index: int            # 1..24
    lord: Planet
    start: datetime       # aware, local tz
    end: datetime
    is_day: bool

    @property
    def duration(self) -> timedelta:
        return self.end - self.start

    def contains(self, dt: datetime) -> bool:
        return self.start <= dt < self.end

    def overlap(self, start: datetime, end: datetime) -> timedelta:
        """Length of the overlap with the interval [start, end)."""
        s, e = max(self.start, start), min(self.end, end)
        return max(e - s, timedelta(0))


@dataclass(frozen=True)
class VedicDay:
    """A sunrise-to-sunrise day with its 24 horas."""

    civil_date: date          # calendar date on which this vara's sunrise falls
    sunrise: datetime
    sunset: datetime
    next_sunrise: datetime
    lord: Planet
    horas: tuple[Hora, ...] = field(repr=False)
    approximate: bool = False  # True when polar fallback (06:00/18:00) was used

    @property
    def vara(self) -> str:
        return VARA_NAMES[self.civil_date.weekday()]

    @property
    def day_hora_length(self) -> timedelta:
        return (self.sunset - self.sunrise) / 12

    @property
    def night_hora_length(self) -> timedelta:
        return (self.next_sunrise - self.sunset) / 12

    def hora_at(self, dt: datetime) -> Hora | None:
        for h in self.horas:
            if h.contains(dt):
                return h
        return None


def weekday_lord(d: date) -> Planet:
    """Lord of the weekday for a calendar date (valid from that day's sunrise)."""
    return WEEKDAY_LORDS[d.weekday()]


def hora_sequence(first: Planet, count: int = 24) -> list[Planet]:
    """Chaldean sequence of ``count`` hora lords starting at ``first``."""
    i = CHALDEAN_ORDER.index(first)
    return [CHALDEAN_ORDER[(i + k) % 7] for k in range(count)]


def sunrise_on(d: date, loc: Location) -> tuple[datetime, bool]:
    """True sunrise for the local calendar date ``d`` (aware, local tz).

    Returns ``(sunrise, approximate)``. ``approximate`` is True when the Sun
    does not rise (polar regions) and 06:00 local time is substituted.
    """
    tz = loc.zone
    local_midnight = datetime.combine(d, time(0), tzinfo=tz)
    t = next_sun_event(local_midnight.astimezone(timezone.utc), loc.geo, rising=True)
    if t is None or t.astimezone(tz).date() != d:
        return datetime.combine(d, time(6), tzinfo=tz), True
    return t.astimezone(tz), False


def _sunset_after(sunrise: datetime, loc: Location, d: date) -> tuple[datetime, bool]:
    tz = loc.zone
    t = next_sun_event(sunrise.astimezone(timezone.utc), loc.geo, rising=False)
    if t is None or (t - sunrise) > timedelta(hours=24):
        return datetime.combine(d, time(18), tzinfo=tz), True
    return t.astimezone(tz), False


@lru_cache(maxsize=64)
def vedic_day(d: date, loc: Location) -> VedicDay:
    """Build the full Vedic day whose sunrise falls on calendar date ``d``."""
    sr, a1 = sunrise_on(d, loc)
    ss, a2 = _sunset_after(sr, loc, d)
    nsr, a3 = sunrise_on(d + timedelta(days=1), loc)
    if not (sr < ss < nsr):  # extreme latitudes – fall back to a fixed split
        tz = loc.zone
        sr = datetime.combine(d, time(6), tzinfo=tz)
        ss = datetime.combine(d, time(18), tzinfo=tz)
        nsr = sr + timedelta(days=1)
        a1 = True
    lord = weekday_lord(d)
    lords = hora_sequence(lord)
    tz = loc.zone
    # Do the arithmetic in UTC: aware-datetime arithmetic in a local zone is
    # wall-clock based and would be wrong across a DST change.
    sr_u, ss_u, nsr_u = (x.astimezone(timezone.utc) for x in (sr, ss, nsr))
    day_len = (ss_u - sr_u) / 12
    night_len = (nsr_u - ss_u) / 12
    horas: list[Hora] = []
    for i, p in enumerate(lords):
        if i < 12:
            start, end = sr_u + day_len * i, sr_u + day_len * (i + 1)
            is_day = True
        else:
            start, end = ss_u + night_len * (i - 12), ss_u + night_len * (i - 11)
            is_day = False
        if i == 11:
            end = ss_u
        if i == 23:
            end = nsr_u
        horas.append(Hora(i + 1, p, start.astimezone(tz), end.astimezone(tz), is_day))
    return VedicDay(d, sr, ss, nsr, lord, tuple(horas), a1 or a2 or a3)


def vedic_day_for(dt: datetime, loc: Location) -> VedicDay:
    """Return the Vedic day containing the instant ``dt``.

    If ``dt`` is before that calendar day's sunrise, the previous day's vara
    (and lord) applies.
    """
    local = dt.astimezone(loc.zone)
    day = vedic_day(local.date(), loc)
    if local < day.sunrise:
        return vedic_day(local.date() - timedelta(days=1), loc)
    if local >= day.next_sunrise:  # defensive; should not happen
        return vedic_day(local.date() + timedelta(days=1), loc)
    return day


def current_hora(dt: datetime, loc: Location) -> Hora:
    """Hora in force at instant ``dt``."""
    day = vedic_day_for(dt, loc)
    h = day.hora_at(dt.astimezone(loc.zone))
    assert h is not None
    return h


def horas_from(dt: datetime, loc: Location, count: int) -> list[Hora]:
    """The hora containing ``dt`` followed by the next ``count - 1`` horas."""
    day = vedic_day_for(dt, loc)
    local = dt.astimezone(loc.zone)
    out: list[Hora] = [h for h in day.horas if h.end > local]
    nxt = day.civil_date
    while len(out) < count:
        nxt += timedelta(days=1)
        out.extend(vedic_day(nxt, loc).horas)
    return out[:count]


def horas_between(start: datetime, end: datetime, loc: Location) -> list[Hora]:
    """All horas overlapping the interval [start, end)."""
    day = vedic_day_for(start, loc)
    out: list[Hora] = []
    d = day.civil_date
    while True:
        vd = vedic_day(d, loc)
        out.extend(h for h in vd.horas if h.end > start and h.start < end)
        if vd.next_sunrise >= end:
            break
        d += timedelta(days=1)
    return out
