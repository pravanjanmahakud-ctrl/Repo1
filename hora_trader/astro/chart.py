"""Sidereal (Lahiri) natal chart: signs, whole-sign houses and dignities."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import Enum

from .ephemeris import GeoPos, sidereal_ascendant, sidereal_longitude
from .planets import Planet, Relation, natural_relation

SIGNS: tuple[str, ...] = (
    "Aries", "Taurus", "Gemini", "Cancer", "Leo", "Virgo",
    "Libra", "Scorpio", "Sagittarius", "Capricorn", "Aquarius", "Pisces",
)
SIGN_LORDS: tuple[Planet, ...] = (
    Planet.MARS, Planet.VENUS, Planet.MERCURY, Planet.MOON, Planet.SUN, Planet.MERCURY,
    Planet.VENUS, Planet.MARS, Planet.JUPITER, Planet.SATURN, Planet.SATURN, Planet.JUPITER,
)

#: Exaltation sign index (0 = Aries). Debilitation is the opposite sign.
EXALTATION: dict[Planet, int] = {
    Planet.SUN: 0, Planet.MOON: 1, Planet.MARS: 9, Planet.MERCURY: 5,
    Planet.JUPITER: 3, Planet.VENUS: 11, Planet.SATURN: 6,
    Planet.RAHU: 1, Planet.KETU: 7,
}
MOOLATRIKONA: dict[Planet, int] = {
    Planet.SUN: 4, Planet.MOON: 1, Planet.MARS: 0, Planet.MERCURY: 5,
    Planet.JUPITER: 8, Planet.VENUS: 6, Planet.SATURN: 10,
}
OWN_SIGNS: dict[Planet, tuple[int, ...]] = {
    Planet.SUN: (4,), Planet.MOON: (3,), Planet.MARS: (0, 7), Planet.MERCURY: (2, 5),
    Planet.JUPITER: (8, 11), Planet.VENUS: (1, 6), Planet.SATURN: (9, 10),
}


class Dignity(str, Enum):
    EXALTED = "Exalted"
    MOOLATRIKONA = "Moolatrikona"
    OWN = "Own sign"
    FRIEND = "Friend's sign"
    NEUTRAL = "Neutral sign"
    ENEMY = "Enemy's sign"
    DEBILITATED = "Debilitated"


def dignity(planet: Planet, sign: int) -> Dignity:
    """Dignity of ``planet`` placed in sign index ``sign`` (0 = Aries)."""
    ex = EXALTATION.get(planet)
    if ex is not None and sign == ex:
        return Dignity.EXALTED
    if ex is not None and sign == (ex + 6) % 12:
        return Dignity.DEBILITATED
    if MOOLATRIKONA.get(planet) == sign:
        return Dignity.MOOLATRIKONA
    if sign in OWN_SIGNS.get(planet, ()):
        return Dignity.OWN
    rel = natural_relation(planet, SIGN_LORDS[sign])
    return {Relation.FRIEND: Dignity.FRIEND, Relation.ENEMY: Dignity.ENEMY,
            Relation.SAME: Dignity.OWN}.get(rel, Dignity.NEUTRAL)


@dataclass(frozen=True)
class Placement:
    planet: Planet
    longitude: float
    sign: int
    house: int
    dignity: Dignity
    retrograde: bool

    @property
    def sign_name(self) -> str:
        return SIGNS[self.sign]

    @property
    def degree_in_sign(self) -> float:
        return self.longitude % 30.0

    def describe(self) -> str:
        d = self.degree_in_sign
        r = " (R)" if self.retrograde else ""
        return (f"{self.planet.value}{r}: {self.sign_name} {int(d)}°{int((d % 1) * 60):02d}′, "
                f"house {self.house}, {self.dignity.value}")


@dataclass(frozen=True)
class NatalChart:
    birth_utc: datetime
    ascendant: float
    placements: dict[Planet, Placement]

    @property
    def asc_sign(self) -> int:
        return int(self.ascendant // 30)

    @property
    def moon_longitude(self) -> float:
        return self.placements[Planet.MOON].longitude


def compute_chart(birth: datetime, pos: GeoPos) -> NatalChart:
    """Compute the sidereal natal chart with whole-sign houses from the lagna."""
    asc = sidereal_ascendant(birth, pos)
    asc_sign = int(asc // 30)
    out: dict[Planet, Placement] = {}
    for p in Planet:
        lon, speed = sidereal_longitude(birth, p)
        sign = int(lon // 30) % 12
        house = (sign - asc_sign) % 12 + 1
        retro = speed < 0 if p not in (Planet.RAHU, Planet.KETU) else True
        out[p] = Placement(p, lon, sign, house, dignity(p, sign), retro)
    return NatalChart(birth, asc, out)
