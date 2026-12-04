# Hora Trader – notes for agents and developers

PySide6 desktop app: Vedic hora timing for NSE/BSE. Python 3.11+.

## Commands
- Run: `python run.py`
- Tests (no display needed): `QT_QPA_PLATFORM=offscreen python -m pytest -q`
- Regenerate state-machine docs after changing any machine: `python -m hora_trader.machines --write`
  (`tests/test_state_machines.py::test_docs_are_up_to_date` fails otherwise)

## Layout
- `astro/` pure astronomy/astrology (no Qt). `market/` scoring, alerts, exports (no Qt).
- `location/` geolocation + search sessions (no Qt). `data/` JSON storage and guidance.
- `ui/` Qt views. `ui/state.py::AppState` is the single shared model; tabs read from it.
- Keep Qt out of everything except `ui/` (and `ui/states.py`, which must stay Qt-free).

## State machines (read `docs/state-machines.md`)
- Event-driven workflows are `MachineSpec` tables in `hora_trader/fsm.py` style, registered in
  `hora_trader/machines.py`. Don't add ad-hoc booleans like `_busy`/`_done` flags; add a state.
- Unknown/late events are ignored by design (`send()` returns False). Use `create(strict=True)` in tests.
- Side effects run in the owner's `subscribe()` listener when a state is entered, not inside the table.
- Async results must be guarded: either via machine state (e.g. `CANCEL` drops late IP results)
  or a token (`CitySearchSession.complete(token, …)`).
- Derived states (clock- or score-based) are `StrEnum`s in `market/states.py` with pure classifiers.
  They compare equal to the legacy strings used in JSON/CSV, so don't change their values.

## Conventions
- User-editable JSON (`hora_guidance.json`) must never crash the app: parse leniently (see `Tone.parse`).
- Disclaimer text lives in `hora_trader/__init__.py::DISCLAIMER`; keep it visible in the UI and exports.
