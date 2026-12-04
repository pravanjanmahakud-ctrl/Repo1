"""A tiny, dependency-free finite-state-machine core.

Every event-driven workflow in the app (location detection, city search,
hora alerts, chant sessions, window lifecycle, …) is declared as a
:class:`MachineSpec`: an ``Enum`` of states, an ``Enum`` of events and a
transition table. Specs are pure data, so they can be validated at import
time, unit-tested without Qt, and rendered to Mermaid diagrams
(``python -m hora_trader.machines``).

Design rules
------------
* **Events not allowed in the current state are ignored** and ``send``
  returns ``False``. This is deliberate: late async results, double clicks
  and stray timer ticks are expected in a GUI, and they must not corrupt state.
  Pass ``strict=True`` to :meth:`MachineSpec.create` to raise instead (useful
  in tests).
* Side effects belong to the *owner* of a machine, which reacts to state
  changes through :meth:`StateMachine.subscribe`. The table itself stays pure.
* Extended state (counters, results, tokens) lives on the owner object, not
  in the machine.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from enum import Enum
from typing import Generic, TypeVar

log = logging.getLogger("hora_trader.fsm")

S = TypeVar("S", bound=Enum)
E = TypeVar("E", bound=Enum)

Listener = Callable[[S, E, S], None]


class InvalidTransition(RuntimeError):
    """Raised by strict machines when an event is not allowed."""


@dataclass(frozen=True)
class Transition(Generic[S, E]):
    source: S
    event: E
    target: S


@dataclass(frozen=True)
class MachineSpec(Generic[S, E]):
    """Declarative description of a state machine.

    ``transitions`` items are ``(source_or_sources, event, target)``. A source
    may be one state or an iterable of states.
    """

    name: str
    states: type[S]
    events: type[E]
    initial: S
    transitions: tuple[tuple[S | Iterable[S], E, S], ...]
    doc: str = ""
    final: frozenset[S] = field(default_factory=frozenset)

    def __post_init__(self) -> None:
        table: dict[tuple[S, E], S] = {}
        for src, ev, dst in self.transitions:
            sources = (src,) if isinstance(src, self.states) else tuple(src)  # type: ignore[arg-type]
            for s in sources:
                if not isinstance(s, self.states) or not isinstance(dst, self.states):
                    raise TypeError(f"{self.name}: bad state in {src!r} --{ev}--> {dst!r}")
                if not isinstance(ev, self.events):
                    raise TypeError(f"{self.name}: bad event {ev!r}")
                if (s, ev) in table:
                    raise ValueError(f"{self.name}: duplicate transition {s.name} --{ev.name}-->")
                table[(s, ev)] = dst
        object.__setattr__(self, "_table", table)
        unreachable = set(self.states) - self.reachable()
        if unreachable:
            names = ", ".join(sorted(s.name for s in unreachable))
            raise ValueError(f"{self.name}: unreachable states: {names}")

    @property
    def table(self) -> dict[tuple[S, E], S]:
        return self._table  # type: ignore[attr-defined]

    def edges(self) -> list[Transition[S, E]]:
        return [Transition(s, e, t) for (s, e), t in self.table.items()]

    def target(self, state: S, event: E) -> S | None:
        return self.table.get((state, event))

    def allowed(self, state: S) -> list[E]:
        return [e for (s, e) in self.table if s == state]

    def reachable(self) -> set[S]:
        seen, stack = {self.initial}, [self.initial]
        while stack:
            cur = stack.pop()
            for (s, _), t in self.table.items():
                if s == cur and t not in seen:
                    seen.add(t)
                    stack.append(t)
        return seen

    def create(self, strict: bool = False) -> "StateMachine[S, E]":
        return StateMachine(self, strict=strict)

    def to_mermaid(self) -> str:
        lines = ["stateDiagram-v2", f"    [*] --> {self.initial.name}"]
        for t in self.edges():
            lines.append(f"    {t.source.name} --> {t.target.name}: {t.event.name}")
        for f in sorted(self.final, key=lambda s: s.name):
            lines.append(f"    {f.name} --> [*]")
        return "\n".join(lines)


class StateMachine(Generic[S, E]):
    """A running instance of a :class:`MachineSpec`."""

    def __init__(self, spec: MachineSpec[S, E], strict: bool = False) -> None:
        self.spec = spec
        self.strict = strict
        self._state: S = spec.initial
        self._listeners: list[Listener] = []
        self.history: list[Transition[S, E]] = []  # last 50 transitions, for debugging

    @property
    def state(self) -> S:
        return self._state

    def is_in(self, *states: S) -> bool:
        return self._state in states

    def can(self, event: E) -> bool:
        return (self._state, event) in self.spec.table

    def send(self, event: E) -> bool:
        """Fire ``event``. Returns True if a transition happened."""
        target = self.spec.target(self._state, event)
        if target is None:
            msg = f"{self.spec.name}: {event.name} ignored in {self._state.name}"
            if self.strict:
                raise InvalidTransition(msg)
            log.debug(msg)
            return False
        prev = self._state
        self._state = target
        self.history.append(Transition(prev, event, target))
        del self.history[:-50]
        log.debug("%s: %s --%s--> %s", self.spec.name, prev.name, event.name, target.name)
        for fn in list(self._listeners):
            fn(prev, event, target)
        return True

    def subscribe(self, fn: Listener) -> Callable[[], None]:
        """Call ``fn(prev, event, new)`` after every transition. Returns an unsubscribe."""
        self._listeners.append(fn)
        return lambda: self._listeners.remove(fn)

    def __repr__(self) -> str:
        return f"<{self.spec.name} {self._state.name}>"
