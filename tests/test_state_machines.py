"""Tests for the explicit state machines and derived-state enums."""

from __future__ import annotations

import os
from datetime import date, datetime, timedelta
from enum import Enum, auto
from zoneinfo import ZoneInfo

import pytest

from hora_trader.astro.hora import Location, vedic_day
from hora_trader.fsm import InvalidTransition, MachineSpec
from hora_trader.japa import JapaSession, JapaState
from hora_trader.location.detection import LOCATION_DETECTION, DetectEvent, DetectState
from hora_trader.location.geo import CityResult
from hora_trader.location.search import CitySearchSession, SearchState
from hora_trader.machines import DOC_PATH, MACHINES, render_markdown
from hora_trader.market.alerts import AlertPolicy, AlertScheduler, AlertState
from hora_trader.market.states import (
    HarmonyBand, MarketPhase, Rating, Tone, market_phase, phase_label, rate,
)

IST = ZoneInfo("Asia/Kolkata")
DELHI = Location("New Delhi", 28.6139, 77.2090, "Asia/Kolkata")


# ---------------------------------------------------------------- core
class S(Enum):
    A = auto()
    B = auto()
    C = auto()


class Ev(Enum):
    GO = auto()
    BACK = auto()


def test_core_send_ignore_strict_and_listeners() -> None:
    spec = MachineSpec("T", S, Ev, S.A, ((S.A, Ev.GO, S.B), (S.B, Ev.GO, S.C), ((S.B, S.C), Ev.BACK, S.A)))
    m = spec.create()
    seen: list[tuple[S, Ev, S]] = []
    m.subscribe(lambda *t: seen.append(t))
    assert not m.send(Ev.BACK) and m.state is S.A          # ignored, not an error
    assert m.send(Ev.GO) and m.send(Ev.GO) and m.state is S.C
    assert seen == [(S.A, Ev.GO, S.B), (S.B, Ev.GO, S.C)]
    assert [e for e in spec.allowed(S.C)] == [Ev.BACK]
    with pytest.raises(InvalidTransition):
        spec.create(strict=True).send(Ev.BACK)
    assert "A --> B: GO" in spec.to_mermaid()


def test_core_rejects_bad_specs() -> None:
    with pytest.raises(ValueError, match="duplicate"):
        MachineSpec("D", S, Ev, S.A, ((S.A, Ev.GO, S.B), (S.A, Ev.GO, S.C), (S.B, Ev.GO, S.C)))
    with pytest.raises(ValueError, match="unreachable"):
        MachineSpec("U", S, Ev, S.A, ((S.A, Ev.GO, S.B),))


@pytest.mark.parametrize("spec", [s for s, _ in MACHINES], ids=lambda s: s.name)
def test_registered_machines_have_no_dead_ends(spec: MachineSpec) -> None:
    for state in spec.states:
        if state not in spec.final:
            assert spec.allowed(state), f"{spec.name}.{state.name} has no way out"


def test_docs_are_up_to_date() -> None:
    assert DOC_PATH.read_text(encoding="utf-8") == render_markdown(), \
        "Run: python -m hora_trader.machines --write"


# ---------------------------------------------------------- location detection
def test_detection_happy_path_and_fallback() -> None:
    m = LOCATION_DETECTION.create(strict=True)
    m.send(DetectEvent.DETECT)
    assert m.state is DetectState.DETECTING_IP
    m.send(DetectEvent.IP_FAILED)
    assert m.state is DetectState.DETECTING_OS
    m.send(DetectEvent.OS_FAILED)
    assert m.state is DetectState.FAILED
    m.send(DetectEvent.DETECT)                      # can retry after failure
    m.send(DetectEvent.IP_FOUND)
    assert m.state is DetectState.RESOLVED


def test_detection_busy_ignores_duplicate_and_cancel_drops_late_result() -> None:
    m = LOCATION_DETECTION.create()
    assert m.send(DetectEvent.DETECT)
    assert not m.send(DetectEvent.DETECT)           # start-up + button click: one run only
    assert m.send(DetectEvent.CANCEL)               # user picked a city
    assert not m.send(DetectEvent.IP_FOUND)         # late result is ignored
    assert m.state is DetectState.IDLE


def test_appstate_manual_choice_wins_over_late_ip_result(tmp_path, monkeypatch) -> None:
    pytest.importorskip("PySide6")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("HORA_TRADER_HOME", str(tmp_path))
    from PySide6.QtCore import QCoreApplication

    import hora_trader.ui.state as ui_state

    _app = QCoreApplication.instance() or QCoreApplication([])
    monkeypatch.setattr(ui_state, "run_async", lambda fn, cb: None)   # no network in tests
    st = ui_state.AppState()
    assert st.detect_location()
    st.set_location(Location("Pune", 18.52, 73.86, "Asia/Kolkata"))
    st._ip_done(Location("Somewhere else", 1.0, 2.0, "UTC"))
    assert st.location.name == "Pune"
    assert st.detection.state is DetectState.IDLE


# ---------------------------------------------------------------- city search
def _city(name: str) -> CityResult:
    return CityResult(name, "IN", 1.0, 2.0, "Asia/Kolkata")


def test_city_search_drops_stale_results() -> None:
    s = CitySearchSession()
    old = s.submit("pun", [_city("Pune")])
    new = s.submit("mum", [_city("Mumbai")])
    assert s.state is SearchState.SEARCHING
    assert not s.complete(old, [_city("Punakha")])   # stale
    assert [c.name for c in s.results] == ["Mumbai"]
    assert s.complete(new, None)                      # online failed → keep offline hits
    assert s.state is SearchState.RESULTS


def test_city_search_empty() -> None:
    s = CitySearchSession()
    t = s.submit("zzzz", [])
    s.complete(t, [])
    assert s.state is SearchState.EMPTY


# ---------------------------------------------------------------- alerts
def _next_hora():
    return vedic_day(date(2026, 12, 3), DELHI).horas[4]


def test_alert_fires_once_in_window() -> None:
    sch, h = AlertScheduler(), _next_hora()
    pol = AlertPolicy(True, timedelta(minutes=5), False)
    assert sch.poll(h.start - timedelta(minutes=10), h, pol, lambda _: True) is None
    assert sch.state_of(h) is AlertState.PENDING
    assert sch.poll(h.start - timedelta(minutes=4), h, pol, lambda _: True) is h
    assert sch.poll(h.start - timedelta(minutes=3), h, pol, lambda _: True) is None
    assert sch.state_of(h) is AlertState.FIRED


def test_alert_suppressed_and_missed() -> None:
    h = _next_hora()
    sch = AlertScheduler()
    pol = AlertPolicy(True, timedelta(minutes=5), True)
    assert sch.poll(h.start - timedelta(minutes=1), h, pol, lambda _: False) is None
    assert sch.state_of(h) is AlertState.SUPPRESSED
    sch.reset()                                       # settings changed → re-armed
    assert sch.poll(h.start + timedelta(seconds=1), h, pol, lambda _: True) is None
    assert sch.state_of(h) is AlertState.MISSED


def test_alert_scheduler_memory_is_bounded() -> None:
    sch = AlertScheduler(keep=3)
    pol = AlertPolicy(True, timedelta(minutes=5), False)
    for h in vedic_day(date(2026, 12, 3), DELHI).horas:
        sch.poll(h.start - timedelta(hours=1), h, pol, lambda _: True)
    assert len(sch._machines) == 3


# ---------------------------------------------------------------- japa
def test_japa_counts_to_completion_and_ignores_extra_taps() -> None:
    j = JapaSession(3)
    assert j.state is JapaState.READY
    j.tap(), j.tap()
    assert j.state is JapaState.COUNTING
    j.tap()
    assert j.state is JapaState.COMPLETE and j.count == 3
    assert not j.tap() and j.count == 3


def test_japa_target_changes_and_auto() -> None:
    j = JapaSession(2)
    assert j.start_auto() and j.state is JapaState.AUTO
    j.tap(), j.tap()
    assert j.state is JapaState.COMPLETE             # auto stops on completion
    j.set_target(5)
    assert j.state is JapaState.COUNTING             # raising the target resumes
    j.set_target(2)
    assert j.state is JapaState.COMPLETE             # lowering below count finishes
    j.reset()
    assert j.state is JapaState.READY and j.count == 0


# ---------------------------------------------------------------- derived states
def test_market_phase() -> None:
    o = datetime(2026, 12, 3, 9, 15, tzinfo=IST)
    c = datetime(2026, 12, 3, 15, 30, tzinfo=IST)
    assert market_phase(o - timedelta(minutes=65), o, c, False) is MarketPhase.PRE_OPEN
    assert phase_label(MarketPhase.PRE_OPEN, o - timedelta(minutes=65), o) == "Opens in 1h 05m"
    assert market_phase(o, o, c, False) is MarketPhase.OPEN
    assert market_phase(c, o, c, False) is MarketPhase.POST_CLOSE
    assert market_phase(o, o, c, True) is MarketPhase.CLOSED_WEEKEND
    assert MarketPhase.OPEN == "Market open"          # back-compat with old string API


def test_rating_tone_band() -> None:
    assert rate(65) is Rating.GREEN and rate(64) is Rating.AMBER and rate(44) is Rating.RED
    assert Rating.GREEN == "green" and {"green": 1}[Rating.GREEN] == 1
    assert Tone.parse(" Supportive ") is Tone.SUPPORTIVE
    assert Tone.parse("bullish") is Tone.NEUTRAL      # typo in user JSON can't break scoring
    assert HarmonyBand.of(70) is HarmonyBand.HIGH and HarmonyBand.of(49) is HarmonyBand.LOW
