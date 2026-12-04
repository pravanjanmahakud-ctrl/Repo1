"""UI state machines. This module must stay Qt-free so docs and tests can import it."""

from __future__ import annotations

from enum import Enum, auto

from ..fsm import MachineSpec


class WindowState(Enum):
    SHOWN = auto()
    IN_TRAY = auto()     # window hidden, app still running (alerts keep working)
    QUITTING = auto()


class WindowEvent(Enum):
    CLOSE_TO_TRAY = auto()
    RESTORE = auto()
    QUIT = auto()


WINDOW_LIFECYCLE = MachineSpec(
    name="WindowLifecycle",
    states=WindowState,
    events=WindowEvent,
    initial=WindowState.SHOWN,
    transitions=(
        (WindowState.SHOWN, WindowEvent.CLOSE_TO_TRAY, WindowState.IN_TRAY),
        ((WindowState.SHOWN, WindowState.IN_TRAY), WindowEvent.RESTORE, WindowState.SHOWN),
        ((WindowState.SHOWN, WindowState.IN_TRAY), WindowEvent.QUIT, WindowState.QUITTING),
    ),
    doc="Closing the window hides it to the tray (if enabled); only QUIT exits the app.",
    final=frozenset({WindowState.QUITTING}),
)


class DateMode(Enum):
    FOLLOW_TODAY = auto()   # rolls over automatically at sunrise
    PINNED = auto()         # user picked another date


class DateEvent(Enum):
    PICK_DATE = auto()
    GO_TODAY = auto()


TODAY_DATE_MODE = MachineSpec(
    name="TodayDateMode",
    states=DateMode,
    events=DateEvent,
    initial=DateMode.FOLLOW_TODAY,
    transitions=(
        (tuple(DateMode), DateEvent.PICK_DATE, DateMode.PINNED),
        (tuple(DateMode), DateEvent.GO_TODAY, DateMode.FOLLOW_TODAY),
    ),
    doc="Today tab: follows the current Vedic day until the user pins a date. "
        "Picking today's date switches back to following.",
)
