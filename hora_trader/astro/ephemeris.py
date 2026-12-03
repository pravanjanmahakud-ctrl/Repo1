"""Thin wrapper around the Swiss Ephemeris (pyswisseph).

The built-in Moshier ephemeris (``FLG_MOSEPH``) is used so that no external
ephemeris files are needed – it is accurate to well under an arc-second for the
Sun and Moon, which is far more than needed for sunrise and dasha work. Fully
offline.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

try:
    import swisseph as swe

    HAVE_SWE = True
except ImportError:  # pragma: no cover - exercised only without pyswisseph
    swe = None  # type: ignore[assignment]
    HAVE_SWE = False

from .planets import Planet

_EPOCH_JD = 2440587.5  # JD of 1970-01-01T00:00Z


def to_jd(dt: datetime) -> float:
    """Convert an aware datetime to a Julian Day (UT)."""
    if dt.tzinfo is None:
        raise ValueError("datetime must be timezone-aware")
    return _EPOCH_JD + dt.timestamp() / 86400.0


def from_jd(jd: float) -> datetime:
    """Convert a Julian Day (UT) to an aware UTC datetime."""
    return datetime(1970, 1, 1, tzinfo=timezone.utc) + timedelta(days=jd - _EPOCH_JD)


SWE_IDS: dict[Planet, int] = {}
if HAVE_SWE:
    SWE_IDS = {
        Planet.SUN: swe.SUN, Planet.MOON: swe.MOON, Planet.MARS: swe.MARS,
        Planet.MERCURY: swe.MERCURY, Planet.JUPITER: swe.JUPITER,
        Planet.VENUS: swe.VENUS, Planet.SATURN: swe.SATURN,
        Planet.RAHU: swe.MEAN_NODE,
    }


@dataclass(frozen=True)
class GeoPos:
    """Geographic position."""

    lat: float
    lon: float
    alt: float = 0.0


def next_sun_event(after: datetime, pos: GeoPos, rising: bool) -> datetime | None:
    """Return the next true sunrise/sunset strictly after ``after`` (UTC aware).

    "True" sunrise is the moment the *upper limb* of the Sun touches the
    horizon, including standard atmospheric refraction – the Swiss Ephemeris
    default for ``CALC_RISE``/``CALC_SET``. Returns ``None`` for polar day/night.
    """
    if HAVE_SWE:
        rsmi = swe.CALC_RISE if rising else swe.CALC_SET
        res, tret = swe.rise_trans(
            to_jd(after), swe.SUN, rsmi, (pos.lon, pos.lat, pos.alt),
            1013.25, 15.0, swe.FLG_MOSEPH,
        )
        if res != 0:
            return None
        return from_jd(tret[0])
    return _astral_next_event(after, pos, rising)


def _astral_next_event(after: datetime, pos: GeoPos, rising: bool) -> datetime | None:
    """Fallback using the ``astral`` library (upper limb + refraction, 0.833°)."""
    from astral import Observer
    from astral.sun import sunrise, sunset

    obs = Observer(latitude=pos.lat, longitude=pos.lon, elevation=pos.alt)
    fn = sunrise if rising else sunset
    day = after.astimezone(timezone.utc).date() - timedelta(days=1)
    for i in range(4):
        try:
            t = fn(obs, date=day + timedelta(days=i), tzinfo=timezone.utc)
        except ValueError:
            continue
        if t > after:
            return t
    return None


def sidereal_longitude(dt: datetime, planet: Planet) -> tuple[float, float]:
    """Sidereal (Lahiri) longitude and daily speed of a planet at ``dt``.

    Ketu is computed as Rahu + 180°.
    """
    if not HAVE_SWE:
        raise RuntimeError("pyswisseph is required for chart and dasha calculations")
    swe.set_sid_mode(swe.SIDM_LAHIRI)
    body = Planet.RAHU if planet == Planet.KETU else planet
    flags = swe.FLG_MOSEPH | swe.FLG_SIDEREAL | swe.FLG_SPEED
    xx, _ = swe.calc_ut(to_jd(dt), SWE_IDS[body], flags)
    lon = xx[0] % 360.0
    if planet == Planet.KETU:
        lon = (lon + 180.0) % 360.0
    return lon, xx[3]


def sidereal_ascendant(dt: datetime, pos: GeoPos) -> float:
    """Sidereal (Lahiri) ascendant longitude in degrees."""
    if not HAVE_SWE:
        raise RuntimeError("pyswisseph is required for chart calculations")
    swe.set_sid_mode(swe.SIDM_LAHIRI)
    _, ascmc = swe.houses_ex(to_jd(dt), pos.lat, pos.lon, b"W",
                             swe.FLG_SIDEREAL | swe.FLG_MOSEPH)
    return ascmc[0] % 360.0


def ayanamsa(dt: datetime) -> float:
    """Lahiri ayanamsa in degrees at ``dt``."""
    if not HAVE_SWE:
        raise RuntimeError("pyswisseph is required")
    swe.set_sid_mode(swe.SIDM_LAHIRI)
    return swe.get_ayanamsa_ut(to_jd(dt))
