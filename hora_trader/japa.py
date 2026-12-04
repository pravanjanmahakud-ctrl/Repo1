"""Japa (mantra repetition) session as an explicit state machine.

The Qt chant dialog is a thin view over :class:`JapaSession`: the auto-pace
timer runs exactly while the state is ``AUTO``, and button labels come from
the state, so the UI can't drift out of sync with the count.
"""

from __future__ import annotations

from enum import Enum, auto

from .fsm import MachineSpec, StateMachine


class JapaState(Enum):
    READY = auto()      # count == 0
    COUNTING = auto()   # manual counting (also "paused" auto)
    AUTO = auto()       # auto-pace timer running
    COMPLETE = auto()   # count reached the target


class JapaEvent(Enum):
    TAP = auto()          # one repetition (manual press or auto tick)
    START_AUTO = auto()
    STOP_AUTO = auto()
    FINISH = auto()       # internal: target reached
    RESUME = auto()       # internal: target raised above count after completion
    RESET = auto()


JAPA_SESSION = MachineSpec(
    name="JapaSession",
    states=JapaState,
    events=JapaEvent,
    initial=JapaState.READY,
    transitions=(
        (JapaState.READY, JapaEvent.TAP, JapaState.COUNTING),
        (JapaState.COUNTING, JapaEvent.TAP, JapaState.COUNTING),
        (JapaState.AUTO, JapaEvent.TAP, JapaState.AUTO),
        ((JapaState.READY, JapaState.COUNTING), JapaEvent.START_AUTO, JapaState.AUTO),
        (JapaState.AUTO, JapaEvent.STOP_AUTO, JapaState.COUNTING),
        ((JapaState.COUNTING, JapaState.AUTO), JapaEvent.FINISH, JapaState.COMPLETE),
        (JapaState.COMPLETE, JapaEvent.RESUME, JapaState.COUNTING),
        (tuple(JapaState), JapaEvent.RESET, JapaState.READY),
    ),
    doc="Mala counter. TAP counts one repetition; reaching the target finishes the session. "
        "Raising the target after completion resumes counting.",
    final=frozenset({JapaState.COMPLETE}),
)


class JapaSession:
    """Counter + target (extended state) driven by :data:`JAPA_SESSION`."""

    def __init__(self, target: int = 108) -> None:
        self.machine: StateMachine[JapaState, JapaEvent] = JAPA_SESSION.create()
        self.count = 0
        self.target = max(1, int(target))

    @property
    def state(self) -> JapaState:
        return self.machine.state

    @property
    def progress(self) -> float:
        return min(1.0, self.count / self.target)

    def tap(self) -> bool:
        """Count one repetition. Returns False if ignored (e.g. already complete)."""
        if not self.machine.send(JapaEvent.TAP):
            return False
        self.count += 1
        if self.count >= self.target:
            self.machine.send(JapaEvent.FINISH)
        return True

    def start_auto(self) -> bool:
        return self.machine.send(JapaEvent.START_AUTO)

    def stop_auto(self) -> bool:
        return self.machine.send(JapaEvent.STOP_AUTO)

    def reset(self) -> None:
        self.count = 0
        self.machine.send(JapaEvent.RESET)

    def set_target(self, target: int) -> None:
        self.target = max(1, int(target))
        if self.state is JapaState.COMPLETE and self.count < self.target:
            self.machine.send(JapaEvent.RESUME)
        elif self.count >= self.target:
            self.machine.send(JapaEvent.FINISH)
