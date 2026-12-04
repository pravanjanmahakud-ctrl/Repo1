"""Explicit enums for the app's *derived* states.

These states are computed from the clock or from scores, not driven by
events, so they are plain enums with pure classifier functions rather than
transition tables. They are ``StrEnum`` so they still compare and hash equal
to the strings used in the guidance JSON, the CSV/PDF exports and older code.
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta
from enum import StrEnum

log = logging.getLogger(__name__)


class Tone(StrEnum):
    """Traditional market tone of a hora for fresh entries."""

    SUPPORTIVE = "supportive"
    NEUTRAL = "neutral"
    CAUTIOUS = "cautious"

    @classmethod
    def parse(cls, raw: object) -> "Tone":
        """Lenient parse for user-edited JSON; unknown values become NEUTRAL."""
        text = str(raw).strip().lower()
        try:
            return cls(text)
        except ValueError:
            log.warning("Unknown market tone %r in guidance JSON; using 'neutral'", raw)
            return cls.NEUTRAL


TONE_POINTS: dict[Tone, int] = {Tone.SUPPORTIVE: 10, Tone.NEUTRAL: 0, Tone.CAUTIOUS: -12}
TONE_COLORS: dict[Tone, str] = {
    Tone.SUPPORTIVE: "#30D158", Tone.NEUTRAL: "#FF9F0A", Tone.CAUTIOUS: "#FF453A",
}


class Rating(StrEnum):
    """Colour rating of a market window."""

    GREEN = "green"
    AMBER = "amber"
    RED = "red"


RATING_COLORS: dict[Rating, str] = {Rating.GREEN: "#30D158", Rating.AMBER: "#FF9F0A", Rating.RED: "#FF453A"}
GREEN_MIN, RED_BELOW = 65, 45


def rate(score: int) -> Rating:
    """≥ 65 green, < 45 red, otherwise amber."""
    if score >= GREEN_MIN:
        return Rating.GREEN
    if score < RED_BELOW:
        return Rating.RED
    return Rating.AMBER


class HarmonyBand(StrEnum):
    HIGH = "High harmony"
    MODERATE = "Moderate harmony"
    LOW = "Low harmony – caution"

    @classmethod
    def of(cls, score: int) -> "HarmonyBand":
        if score >= 70:
            return cls.HIGH
        if score >= 50:
            return cls.MODERATE
        return cls.LOW

    @property
    def color(self) -> str:
        return {HarmonyBand.HIGH: "#30D158", HarmonyBand.MODERATE: "#FF9F0A",
                HarmonyBand.LOW: "#FF453A"}[self]


class MarketPhase(StrEnum):
    """Where the trading session is relative to now."""

    CLOSED_WEEKEND = "Closed"
    PRE_OPEN = "Pre-open"
    OPEN = "Market open"
    POST_CLOSE = "Closed for the day"


def market_phase(now: datetime, open_: datetime, close: datetime, weekend: bool) -> MarketPhase:
    if weekend:
        return MarketPhase.CLOSED_WEEKEND
    if now < open_:
        return MarketPhase.PRE_OPEN
    if now >= close:
        return MarketPhase.POST_CLOSE
    return MarketPhase.OPEN


def phase_label(phase: MarketPhase, now: datetime, open_: datetime) -> str:
    """Human label, e.g. 'Opens in 1h 05m' for PRE_OPEN."""
    if phase is MarketPhase.PRE_OPEN:
        mins = int((open_ - now) / timedelta(minutes=1))
        return f"Opens in {mins // 60}h {mins % 60:02d}m"
    return phase.value
