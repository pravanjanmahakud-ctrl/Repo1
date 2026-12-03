"""Hora–Dasha relationships and the 0–100 Harmony score.

Score composition (documented in the UI):

* **Dasha relation – up to 60 pts.** How each running dasha lord naturally
  regards the hora lord. Weights: Mahadasha 50 %, Antardasha 30 %,
  Pratyantardasha 20 %. Value: Same lord 1.0, Friend 0.8, Neutral 0.5,
  Enemy 0.15.
* **Hora lord dignity in the natal chart – up to 25 pts.**
  Exalted 25, Moolatrikona 23, Own 21, Friend's sign 16, Neutral 12,
  Enemy's sign 7, Debilitated 3.
* **Hora lord house placement – up to 15 pts.** Kendra (1, 4, 7, 10),
  trikona (5, 9) or 11th (gains) 15; 2nd (wealth) 11; 3rd 8;
  dusthana (6, 8, 12) 3.
"""

from __future__ import annotations

from dataclasses import dataclass

from ..astro.chart import Dignity, NatalChart
from ..astro.dasha import DashaState
from ..astro.planets import Planet, Relation, natural_relation

LEVELS: tuple[tuple[str, float], ...] = (
    ("Mahadasha", 0.5), ("Antardasha", 0.3), ("Pratyantardasha", 0.2),
)
LEVEL_ABBR: dict[str, str] = {"Mahadasha": "MD", "Antardasha": "AD", "Pratyantardasha": "PD"}
RELATION_VALUE: dict[Relation, float] = {
    Relation.SAME: 1.0, Relation.FRIEND: 0.8, Relation.NEUTRAL: 0.5, Relation.ENEMY: 0.15,
}
RELATION_NOTE: dict[Relation, str] = {
    Relation.SAME: "strong emphasis",
    Relation.FRIEND: "supportive",
    Relation.NEUTRAL: "mixed",
    Relation.ENEMY: "caution",
}
RELATION_COLOR: dict[Relation, str] = {
    Relation.SAME: "#BF5AF2", Relation.FRIEND: "#30D158",
    Relation.NEUTRAL: "#FFD60A", Relation.ENEMY: "#FF453A",
}
DIGNITY_POINTS: dict[Dignity, int] = {
    Dignity.EXALTED: 25, Dignity.MOOLATRIKONA: 23, Dignity.OWN: 21, Dignity.FRIEND: 16,
    Dignity.NEUTRAL: 12, Dignity.ENEMY: 7, Dignity.DEBILITATED: 3,
}
REL_MAX, DIG_MAX, HOUSE_MAX = 60, 25, 15


def house_points(house: int) -> tuple[int, str]:
    """Points and description for a whole-sign house number (1–12)."""
    if house in (1, 4, 7, 10):
        return 15, "kendra (angular) – strong"
    if house in (5, 9):
        return 15, "trikona (trine) – fortunate"
    if house == 11:
        return 15, "11th – house of gains"
    if house == 2:
        return 11, "2nd – house of wealth"
    if house == 3:
        return 8, "3rd – effort, upachaya"
    return 3, "dusthana (6/8/12) – difficult"


@dataclass(frozen=True)
class LordRelation:
    level: str
    lord: Planet
    relation: Relation

    @property
    def note(self) -> str:
        return RELATION_NOTE[self.relation]


@dataclass(frozen=True)
class Component:
    label: str
    points: float
    max_points: int
    detail: str


@dataclass(frozen=True)
class Harmony:
    hora_lord: Planet
    score: int
    components: tuple[Component, ...]
    relations: tuple[LordRelation, ...]

    @property
    def band(self) -> str:
        if self.score >= 70:
            return "High harmony"
        if self.score >= 50:
            return "Moderate harmony"
        return "Low harmony – caution"

    def explain(self) -> str:
        lines = [f"Hora–Dasha Harmony for {self.hora_lord.value} hora: {self.score}/100 ({self.band})"]
        for c in self.components:
            lines.append(f"  • {c.label}: {c.points:.1f}/{c.max_points} – {c.detail}")
        return "\n".join(lines)


def relations_to_hora(state: DashaState, hora_lord: Planet) -> tuple[LordRelation, ...]:
    """How each running dasha lord regards the current hora lord."""
    return tuple(
        LordRelation(level, lord, natural_relation(lord, hora_lord))
        for (level, _), lord in zip(LEVELS, state.lords)
    )


def compute_harmony(hora_lord: Planet, state: DashaState, chart: NatalChart) -> Harmony:
    """Hora–Dasha Harmony score (0–100) with an itemised breakdown."""
    rels = relations_to_hora(state, hora_lord)
    rel_pts = 0.0
    parts: list[str] = []
    for (level, w), r in zip(LEVELS, rels):
        rel_pts += REL_MAX * w * RELATION_VALUE[r.relation]
        parts.append(f"{LEVEL_ABBR[level]} {r.lord.value}: {r.relation.value}")
    pl = chart.placements[hora_lord]
    dig_pts = DIGNITY_POINTS[pl.dignity]
    h_pts, h_desc = house_points(pl.house)
    comps = (
        Component("Dasha lords → hora lord", rel_pts, REL_MAX,
                  "; ".join(parts) + " (weights 50/30/20)"),
        Component(f"{hora_lord.value} dignity in natal chart", dig_pts, DIG_MAX,
                  f"{pl.sign_name}: {pl.dignity.value}"),
        Component(f"{hora_lord.value} house placement", h_pts, HOUSE_MAX,
                  f"house {pl.house}, {h_desc}"),
    )
    score = round(max(0.0, min(100.0, rel_pts + dig_pts + h_pts)))
    return Harmony(hora_lord, score, comps, rels)
