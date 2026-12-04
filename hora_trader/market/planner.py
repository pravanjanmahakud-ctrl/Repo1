"""Share-market day planner: colour-coded windows over NSE/BSE hours."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, time
from zoneinfo import ZoneInfo

from ..astro.chart import NatalChart
from ..astro.dasha import DashaState
from ..astro.hora import Hora, Location, horas_between
from ..astro.planets import Planet
from ..data.guidance import PlanetGuidance
from .harmony import Harmony, compute_harmony
from .states import (
    GREEN_MIN, RATING_COLORS, RED_BELOW, TONE_POINTS, MarketPhase, Rating, market_phase,
    phase_label, rate,
)

# Back-compat aliases (StrEnum members compare equal to these strings).
GREEN, AMBER, RED = Rating.GREEN, Rating.AMBER, Rating.RED
NO_PROFILE_BASE = 55
__all__ = ["GREEN_MIN", "RED_BELOW", "RATING_COLORS", "MarketPhase", "Rating", "rate"]


@dataclass(frozen=True)
class MarketWindow:
    start: datetime
    end: datetime
    hora: Hora
    rating: Rating
    score: int
    reason: str
    harmony: Harmony | None = None

    @property
    def minutes(self) -> int:
        return int((self.end - self.start).total_seconds() // 60)


@dataclass
class MarketPlan:
    market_date: date
    open: datetime
    close: datetime
    windows: list[MarketWindow] = field(default_factory=list)
    closed_reason: str | None = None
    dasha_sectors: dict[Planet, tuple[str, ...]] = field(default_factory=dict)

    @property
    def best(self) -> list[MarketWindow]:
        return sorted((w for w in self.windows if w.rating == GREEN),
                      key=lambda w: (-w.score, w.start))

    @property
    def avoid(self) -> list[MarketWindow]:
        return [w for w in self.windows if w.rating == RED]

    def window_at(self, dt: datetime) -> MarketWindow | None:
        return next((w for w in self.windows if w.start <= dt < w.end), None)

    @property
    def weekend(self) -> bool:
        return self.closed_reason is not None

    def phase(self, now: datetime) -> MarketPhase:
        return market_phase(now, self.open, self.close, self.weekend)


def market_session(d: date, open_s: str, close_s: str, market_tz: str,
                   local_tz: ZoneInfo) -> tuple[datetime, datetime]:
    """Market open/close for date ``d`` (in market tz) expressed in local tz."""
    mtz = ZoneInfo(market_tz)
    o = datetime.combine(d, time.fromisoformat(open_s), tzinfo=mtz)
    c = datetime.combine(d, time.fromisoformat(close_s), tzinfo=mtz)
    return o.astimezone(local_tz), c.astimezone(local_tz)


def build_plan(
    d: date,
    loc: Location,
    guidance: dict[Planet, PlanetGuidance],
    node_sectors: dict[Planet, tuple[str, ...]] | None = None,
    state: DashaState | None = None,
    chart: NatalChart | None = None,
    open_s: str = "09:15",
    close_s: str = "15:30",
    market_tz: str = "Asia/Kolkata",
) -> MarketPlan:
    """Build the colour-coded plan for the market session on date ``d``.

    Each window's score is the Hora–Dasha Harmony (or a neutral base of 55
    without a profile) adjusted by the hora's traditional market tone
    (supportive +10, neutral 0, cautious −12). ≥65 = green, <45 = red,
    otherwise amber.
    """
    o, c = market_session(d, open_s, close_s, market_tz, loc.zone)  # type: ignore[arg-type]
    plan = MarketPlan(d, o, c)
    if d.weekday() >= 5:
        plan.closed_reason = "Market closed (weekend). Showing the plan for reference."
    for h in horas_between(o, c, loc):
        g = guidance[h.lord]
        tone = TONE_POINTS[g.tone.entries]
        harm = compute_harmony(h.lord, state, chart) if state and chart else None
        base = harm.score if harm else NO_PROFILE_BASE
        score = max(0, min(100, base + tone))
        reason = f"{h.lord.value} hora – {g.tone.entries} tone, {g.tone.bias}"
        if harm:
            reason += f"; harmony {harm.score}"
        plan.windows.append(MarketWindow(max(h.start, o), min(h.end, c), h,
                                         rate(score), score, reason, harm))
    if state:
        ns = node_sectors or {}
        for lord in dict.fromkeys(state.lords):
            plan.dasha_sectors[lord] = guidance[lord].sectors if lord in guidance else ns.get(lord, ())
    return plan


def fmt_window(w: MarketWindow, fmt: str = "%H:%M") -> str:
    return f"{w.start.strftime(fmt)}–{w.end.strftime(fmt)} {w.hora.lord.symbol} {w.hora.lord.value} ({w.score})"


def market_status(now: datetime, plan: MarketPlan) -> str:
    """Human-readable market phase (kept for compatibility; see :class:`MarketPhase`)."""
    return phase_label(plan.phase(now), now, plan.open)
