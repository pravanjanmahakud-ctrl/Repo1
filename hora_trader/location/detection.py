"""Location auto-detection as an explicit state machine.

Flow: IP geolocation first, then the OS location service, then give up and
ask the user to search. Picking a location manually while detection is
running sends ``CANCEL``, so a late result is ignored instead of overwriting
the user's choice.
"""

from __future__ import annotations

from enum import Enum, auto

from ..fsm import MachineSpec


class DetectState(Enum):
    IDLE = auto()
    DETECTING_IP = auto()
    DETECTING_OS = auto()
    RESOLVED = auto()
    FAILED = auto()


class DetectEvent(Enum):
    DETECT = auto()        # start the full chain (IP, then OS)
    DETECT_OS = auto()     # user asked for the OS service only
    IP_FOUND = auto()
    IP_FAILED = auto()
    OS_FOUND = auto()
    OS_FAILED = auto()
    CANCEL = auto()        # user chose a location manually


_REST = (DetectState.IDLE, DetectState.RESOLVED, DetectState.FAILED)
_BUSY = (DetectState.DETECTING_IP, DetectState.DETECTING_OS)

LOCATION_DETECTION = MachineSpec(
    name="LocationDetection",
    states=DetectState,
    events=DetectEvent,
    initial=DetectState.IDLE,
    transitions=(
        (_REST, DetectEvent.DETECT, DetectState.DETECTING_IP),
        (_REST, DetectEvent.DETECT_OS, DetectState.DETECTING_OS),
        (DetectState.DETECTING_IP, DetectEvent.IP_FOUND, DetectState.RESOLVED),
        (DetectState.DETECTING_IP, DetectEvent.IP_FAILED, DetectState.DETECTING_OS),
        (DetectState.DETECTING_OS, DetectEvent.OS_FOUND, DetectState.RESOLVED),
        (DetectState.DETECTING_OS, DetectEvent.OS_FAILED, DetectState.FAILED),
        (_BUSY, DetectEvent.CANCEL, DetectState.IDLE),
    ),
    doc="Auto-detects the user's location: IP geolocation, then OS location service. "
        "Busy states ignore new DETECT requests; CANCEL drops late results.",
)

STATUS_TEXT: dict[DetectState, str] = {
    DetectState.IDLE: "",
    DetectState.DETECTING_IP: "Detecting location from your internet connection…",
    DetectState.DETECTING_OS: "Asking the operating system for your location…",
    DetectState.RESOLVED: "Location detected.",
    DetectState.FAILED: "Couldn't detect your location. Use city search or enter coordinates.",
}
