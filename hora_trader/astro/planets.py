"""Planet constants, Chaldean order, weekday lords and natural relationships."""

from __future__ import annotations

from enum import Enum


class Planet(str, Enum):
    """The nine Vedic grahas. Only the first seven rule horas."""

    SUN = "Sun"
    MOON = "Moon"
    MARS = "Mars"
    MERCURY = "Mercury"
    JUPITER = "Jupiter"
    VENUS = "Venus"
    SATURN = "Saturn"
    RAHU = "Rahu"
    KETU = "Ketu"

    @property
    def symbol(self) -> str:
        return SYMBOLS[self]

    @property
    def sanskrit(self) -> str:
        return SANSKRIT[self]

    @property
    def color(self) -> str:
        return COLORS[self]


SYMBOLS: dict[Planet, str] = {
    Planet.SUN: "☉", Planet.MOON: "☽", Planet.MARS: "♂", Planet.MERCURY: "☿",
    Planet.JUPITER: "♃", Planet.VENUS: "♀", Planet.SATURN: "♄",
    Planet.RAHU: "☊", Planet.KETU: "☋",
}

SANSKRIT: dict[Planet, str] = {
    Planet.SUN: "Surya", Planet.MOON: "Chandra", Planet.MARS: "Mangal",
    Planet.MERCURY: "Budha", Planet.JUPITER: "Guru", Planet.VENUS: "Shukra",
    Planet.SATURN: "Shani", Planet.RAHU: "Rahu", Planet.KETU: "Ketu",
}

COLORS: dict[Planet, str] = {
    Planet.SUN: "#F5A623", Planet.MOON: "#C9D6E3", Planet.MARS: "#E5484D",
    Planet.MERCURY: "#30A46C", Planet.JUPITER: "#FFD60A", Planet.VENUS: "#E879F9",
    Planet.SATURN: "#5B8DEF", Planet.RAHU: "#8E8E93", Planet.KETU: "#A1887F",
}

#: Chaldean (hora) order – descending orbital speed as seen from Earth.
CHALDEAN_ORDER: tuple[Planet, ...] = (
    Planet.SUN, Planet.VENUS, Planet.MERCURY, Planet.MOON,
    Planet.SATURN, Planet.JUPITER, Planet.MARS,
)

#: Weekday lords indexed by Python ``date.weekday()`` (Monday = 0).
WEEKDAY_LORDS: tuple[Planet, ...] = (
    Planet.MOON,     # Monday – Somavara
    Planet.MARS,     # Tuesday – Mangalavara
    Planet.MERCURY,  # Wednesday – Budhavara
    Planet.JUPITER,  # Thursday – Guruvara
    Planet.VENUS,    # Friday – Shukravara
    Planet.SATURN,   # Saturday – Shanivara
    Planet.SUN,      # Sunday – Ravivara
)

VARA_NAMES: tuple[str, ...] = (
    "Somavara", "Mangalavara", "Budhavara", "Guruvara",
    "Shukravara", "Shanivara", "Ravivara",
)

HORA_PLANETS: tuple[Planet, ...] = CHALDEAN_ORDER


class Relation(str, Enum):
    """Relationship of one planet towards another."""

    SAME = "Same lord"
    FRIEND = "Friend"
    NEUTRAL = "Neutral"
    ENEMY = "Enemy"


_F, _N, _E = Relation.FRIEND, Relation.NEUTRAL, Relation.ENEMY

#: Parashari natural (naisargika) friendship: NATURAL[a][b] = how *a* regards *b*.
NATURAL: dict[Planet, dict[Planet, Relation]] = {
    Planet.SUN: {Planet.MOON: _F, Planet.MARS: _F, Planet.JUPITER: _F,
                 Planet.MERCURY: _N, Planet.VENUS: _E, Planet.SATURN: _E},
    Planet.MOON: {Planet.SUN: _F, Planet.MERCURY: _F, Planet.MARS: _N,
                  Planet.JUPITER: _N, Planet.VENUS: _N, Planet.SATURN: _N},
    Planet.MARS: {Planet.SUN: _F, Planet.MOON: _F, Planet.JUPITER: _F,
                  Planet.VENUS: _N, Planet.SATURN: _N, Planet.MERCURY: _E},
    Planet.MERCURY: {Planet.SUN: _F, Planet.VENUS: _F, Planet.MARS: _N,
                     Planet.JUPITER: _N, Planet.SATURN: _N, Planet.MOON: _E},
    Planet.JUPITER: {Planet.SUN: _F, Planet.MOON: _F, Planet.MARS: _F,
                     Planet.SATURN: _N, Planet.MERCURY: _E, Planet.VENUS: _E},
    Planet.VENUS: {Planet.MERCURY: _F, Planet.SATURN: _F, Planet.MARS: _N,
                   Planet.JUPITER: _N, Planet.SUN: _E, Planet.MOON: _E},
    Planet.SATURN: {Planet.MERCURY: _F, Planet.VENUS: _F, Planet.JUPITER: _N,
                    Planet.SUN: _E, Planet.MOON: _E, Planet.MARS: _E},
}

#: Nodes follow the classical maxim "Shanivat Rahu, Kujavat Ketu":
#: Rahu behaves like Saturn and Ketu like Mars.
NODE_PROXY: dict[Planet, Planet] = {Planet.RAHU: Planet.SATURN, Planet.KETU: Planet.MARS}


def natural_relation(of: Planet, towards: Planet) -> Relation:
    """Return how planet ``of`` naturally regards planet ``towards``.

    Rahu and Ketu are resolved through :data:`NODE_PROXY` on either side.
    """
    if of == towards:
        return Relation.SAME
    a = NODE_PROXY.get(of, of)
    b = NODE_PROXY.get(towards, towards)
    if a == b:
        # e.g. Rahu (as Saturn) regarding Saturn: kindred, treat as friend.
        return Relation.FRIEND
    return NATURAL[a].get(b, Relation.NEUTRAL)
