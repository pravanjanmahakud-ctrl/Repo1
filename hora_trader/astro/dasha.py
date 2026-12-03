"""Vimshottari Dasha (Mahadasha / Antardasha / Pratyantardasha)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from .planets import Planet

#: Vimshottari sequence with period length in years (total 120).
DASHA_ORDER: tuple[tuple[Planet, int], ...] = (
    (Planet.KETU, 7), (Planet.VENUS, 20), (Planet.SUN, 6), (Planet.MOON, 10),
    (Planet.MARS, 7), (Planet.RAHU, 18), (Planet.JUPITER, 16),
    (Planet.SATURN, 19), (Planet.MERCURY, 17),
)
DASHA_YEARS: dict[Planet, int] = dict(DASHA_ORDER)
TOTAL_YEARS = 120
YEAR_DAYS = 365.25  # Julian year – the most common convention in software

NAKSHATRAS: tuple[str, ...] = (
    "Ashwini", "Bharani", "Krittika", "Rohini", "Mrigashira", "Ardra",
    "Punarvasu", "Pushya", "Ashlesha", "Magha", "Purva Phalguni",
    "Uttara Phalguni", "Hasta", "Chitra", "Swati", "Vishakha", "Anuradha",
    "Jyeshtha", "Mula", "Purva Ashadha", "Uttara Ashadha", "Shravana",
    "Dhanishta", "Shatabhisha", "Purva Bhadrapada", "Uttara Bhadrapada", "Revati",
)
NAK_SPAN = 360.0 / 27.0


@dataclass(frozen=True)
class Period:
    """A dasha period at any level (1 = MD, 2 = AD, 3 = PD)."""

    lord: Planet
    start: datetime
    end: datetime
    level: int

    def contains(self, dt: datetime) -> bool:
        return self.start <= dt < self.end

    def sub_periods(self) -> list["Period"]:
        """Split into the 9 sub-periods starting with this period's own lord."""
        total = self.end - self.start  # both UTC (see mahadashas)
        i = [p for p, _ in DASHA_ORDER].index(self.lord)
        out: list[Period] = []
        t = self.start
        for k in range(9):
            lord, yrs = DASHA_ORDER[(i + k) % 9]
            span = total * (yrs / TOTAL_YEARS)
            end = self.end if k == 8 else t + span
            out.append(Period(lord, t, end, self.level + 1))
            t = end
        return out


@dataclass(frozen=True)
class MoonNakshatra:
    index: int        # 0..26
    name: str
    pada: int         # 1..4
    lord: Planet
    fraction_elapsed: float


def moon_nakshatra(moon_lon: float) -> MoonNakshatra:
    """Nakshatra, pada and Vimshottari lord for a sidereal Moon longitude."""
    lon = moon_lon % 360.0
    idx = int(lon // NAK_SPAN)
    within = lon - idx * NAK_SPAN
    frac = within / NAK_SPAN
    pada = int(within // (NAK_SPAN / 4)) + 1
    lord = DASHA_ORDER[idx % 9][0]
    return MoonNakshatra(idx, NAKSHATRAS[idx], pada, lord, frac)


def mahadashas(birth: datetime, moon_lon: float, cycles: int = 1) -> list[Period]:
    """Mahadashas from (the virtual start of) the birth dasha onward.

    The first period starts *before* birth by the elapsed portion so that its
    sub-periods line up correctly; it is the standard approach.
    """
    birth = birth.astimezone(timezone.utc)  # UTC arithmetic avoids DST artefacts
    nak = moon_nakshatra(moon_lon)
    years0 = DASHA_YEARS[nak.lord]
    start = birth - timedelta(days=years0 * YEAR_DAYS * nak.fraction_elapsed)
    i = [p for p, _ in DASHA_ORDER].index(nak.lord)
    out: list[Period] = []
    t = start
    for k in range(9 * cycles + 1):
        lord, yrs = DASHA_ORDER[(i + k) % 9]
        end = t + timedelta(days=yrs * YEAR_DAYS)
        out.append(Period(lord, t, end, 1))
        t = end
    return out


@dataclass(frozen=True)
class DashaState:
    mahadasha: Period
    antardasha: Period
    pratyantardasha: Period

    @property
    def lords(self) -> tuple[Planet, Planet, Planet]:
        return (self.mahadasha.lord, self.antardasha.lord, self.pratyantardasha.lord)


def dasha_at(birth: datetime, moon_lon: float, when: datetime) -> DashaState:
    """Running MD / AD / PD at instant ``when``."""
    for md in mahadashas(birth, moon_lon, cycles=2):
        if md.contains(when):
            ad = next(p for p in md.sub_periods() if p.contains(when))
            pd = next(p for p in ad.sub_periods() if p.contains(when))
            return DashaState(md, ad, pd)
    raise ValueError("date outside computed dasha range")
