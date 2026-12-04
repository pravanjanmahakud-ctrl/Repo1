"""Hora-change alerts as an explicit per-hora state machine.

Each upcoming hora gets a tiny machine::

    PENDING --ENTER_WINDOW--> FIRED       (lead window reached, alert allowed)
    PENDING --FILTER--------> SUPPRESSED  (alerts off, or outside market hours)
    PENDING --PASS----------> MISSED      (app was asleep through the window)

Terminal states never fire again, so an alert is shown at most once per hora.
Old entries are pruned, so memory stays bounded however long the app runs.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum, auto

from ..astro.hora import Hora
from ..fsm import MachineSpec, StateMachine


class AlertState(Enum):
    PENDING = auto()
    FIRED = auto()
    SUPPRESSED = auto()
    MISSED = auto()


class AlertEvent(Enum):
    ENTER_WINDOW = auto()
    FILTER = auto()
    PASS = auto()


HORA_ALERT = MachineSpec(
    name="HoraAlert",
    states=AlertState,
    events=AlertEvent,
    initial=AlertState.PENDING,
    transitions=(
        (AlertState.PENDING, AlertEvent.ENTER_WINDOW, AlertState.FIRED),
        (AlertState.PENDING, AlertEvent.FILTER, AlertState.SUPPRESSED),
        (AlertState.PENDING, AlertEvent.PASS, AlertState.MISSED),
    ),
    doc="One instance per upcoming hora. Fires at most once, N minutes before the hora starts.",
    final=frozenset({AlertState.FIRED, AlertState.SUPPRESSED, AlertState.MISSED}),
)


@dataclass(frozen=True)
class AlertPolicy:
    enabled: bool
    lead: timedelta
    market_only: bool


class AlertScheduler:
    """Decides, once per tick, whether to show an alert for the next hora."""

    def __init__(self, keep: int = 8) -> None:
        self._machines: dict[datetime, StateMachine[AlertState, AlertEvent]] = {}
        self._keep = keep

    def reset(self) -> None:
        """Re-arm everything (call after location or settings change)."""
        self._machines.clear()

    def state_of(self, hora: Hora) -> AlertState:
        m = self._machines.get(hora.start)
        return m.state if m else AlertState.PENDING

    def poll(self, now: datetime, upcoming: Hora, policy: AlertPolicy,
             in_market: Callable[[Hora], bool]) -> Hora | None:
        """Advance the machine for ``upcoming``; return it if an alert should be shown now."""
        m = self._machines.get(upcoming.start)
        if m is None:
            m = self._machines[upcoming.start] = HORA_ALERT.create()
            self._prune()
        if not m.is_in(AlertState.PENDING):
            return None
        if now >= upcoming.start:
            m.send(AlertEvent.PASS)
            return None
        if now < upcoming.start - policy.lead:
            return None  # stay PENDING
        if not policy.enabled or (policy.market_only and not in_market(upcoming)):
            m.send(AlertEvent.FILTER)
            return None
        m.send(AlertEvent.ENTER_WINDOW)
        return upcoming

    def _prune(self) -> None:
        for key in sorted(self._machines)[:-self._keep]:
            del self._machines[key]
