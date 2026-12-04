"""City search as an explicit state machine with stale-result protection."""

from __future__ import annotations

from enum import Enum, auto
from itertools import count

from ..fsm import MachineSpec, StateMachine
from .geo import CityResult


class SearchState(Enum):
    IDLE = auto()
    SEARCHING = auto()   # offline matches shown, online lookup in flight
    RESULTS = auto()
    EMPTY = auto()


class SearchEvent(Enum):
    SUBMIT = auto()
    FOUND = auto()
    NOT_FOUND = auto()


CITY_SEARCH = MachineSpec(
    name="CitySearch",
    states=SearchState,
    events=SearchEvent,
    initial=SearchState.IDLE,
    transitions=(
        (tuple(SearchState), SearchEvent.SUBMIT, SearchState.SEARCHING),
        (SearchState.SEARCHING, SearchEvent.FOUND, SearchState.RESULTS),
        (SearchState.SEARCHING, SearchEvent.NOT_FOUND, SearchState.EMPTY),
    ),
    doc="City lookup: offline list immediately, then online results. A new SUBMIT "
        "supersedes the previous query; results for an older query are dropped.",
)

_ids = count(1)


class CitySearchSession:
    """Owns the machine plus extended state (query token and results)."""

    def __init__(self) -> None:
        self.machine: StateMachine[SearchState, SearchEvent] = CITY_SEARCH.create()
        self.results: list[CityResult] = []
        self.query = ""
        self._token = 0

    @property
    def state(self) -> SearchState:
        return self.machine.state

    def submit(self, query: str, offline: list[CityResult]) -> int:
        """Start a search; returns the token the async result must present."""
        self.query = query
        self.results = list(offline)
        self._token = next(_ids)
        self.machine.send(SearchEvent.SUBMIT)
        return self._token

    def complete(self, token: int, results: list[CityResult] | None) -> bool:
        """Deliver an async result. Stale tokens are ignored (returns False)."""
        if token != self._token:
            return False
        if results:
            self.results = list(results)
        ev = SearchEvent.FOUND if self.results else SearchEvent.NOT_FOUND
        return self.machine.send(ev)
