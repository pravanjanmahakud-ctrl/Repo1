"""Shared application state (settings, guidance, profile, caches)."""

from __future__ import annotations

from datetime import date, datetime

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal

from ..astro.chart import NatalChart, compute_chart
from ..astro.dasha import DashaState, MoonNakshatra, dasha_at, moon_nakshatra
from ..astro.ephemeris import GeoPos
from ..astro.hora import Hora, Location, VedicDay, current_hora, vedic_day_for
from ..astro.planets import Planet
from ..data.guidance import PlanetGuidance, load_guidance, node_sectors
from ..data.storage import BirthProfile, ProfileStatus, Settings
from ..location.detection import LOCATION_DETECTION, DetectEvent, DetectState
from ..location.geo import detect_by_ip, timezone_for
from ..market.harmony import Harmony, compute_harmony
from ..market.planner import MarketPlan, build_plan
from ..market.planner import market_session as _market_session


class AppState(QObject):
    """Central model; tabs read from it and listen to its signals."""

    location_changed = Signal()
    profile_changed = Signal()
    guidance_changed = Signal()
    settings_changed = Signal()
    detection_changed = Signal(object)  # DetectState

    def __init__(self) -> None:
        super().__init__()
        self.settings = Settings.load()
        self.guidance: dict[Planet, PlanetGuidance] = load_guidance()
        self.nodes: dict[Planet, tuple[str, ...]] = node_sectors()
        self.profile: BirthProfile | None = BirthProfile.load()
        self.chart: NatalChart | None = None
        self.nakshatra: MoonNakshatra | None = None
        self.profile_error: str = ""
        self.profile_status = ProfileStatus.MISSING
        self._plan_cache: dict[tuple, MarketPlan] = {}
        self._recompute_chart()
        self.detection = LOCATION_DETECTION.create()
        self.detection.subscribe(self._on_detection)

    # ----- location / settings -------------------------------------------------
    @property
    def location(self) -> Location:
        return self.settings.location

    @property
    def time_fmt(self) -> str:
        return "%H:%M:%S" if self.settings.clock_24h else "%I:%M:%S %p"

    @property
    def short_fmt(self) -> str:
        return "%H:%M" if self.settings.clock_24h else "%I:%M %p"

    def set_location(self, loc: Location) -> None:
        """Manual location choice; cancels any running auto-detection."""
        self.detection.send(DetectEvent.CANCEL)
        self._apply_location(loc)

    def _apply_location(self, loc: Location) -> None:
        self.settings.set_location(loc)
        self.settings.save()
        self._plan_cache.clear()
        self.location_changed.emit()

    # ----- location detection (see location/detection.py) --------------------------
    def detect_location(self, os_only: bool = False) -> bool:
        """Start auto-detection. Ignored (returns False) if one is already running."""
        return self.detection.send(DetectEvent.DETECT_OS if os_only else DetectEvent.DETECT)

    def _on_detection(self, _prev: DetectState, _ev: DetectEvent, new: DetectState) -> None:
        if new is DetectState.DETECTING_IP:
            run_async(detect_by_ip, self._ip_done)
        elif new is DetectState.DETECTING_OS:
            from .os_location import request_os_location

            request_os_location(self, self._os_done)
        self.detection_changed.emit(new)

    def _ip_done(self, res: object) -> None:
        if isinstance(res, Location):
            if self.detection.send(DetectEvent.IP_FOUND):
                self._apply_location(res)
        else:
            self.detection.send(DetectEvent.IP_FAILED)

    def _os_done(self, res: tuple[float, float] | None) -> None:
        if res is None:
            self.detection.send(DetectEvent.OS_FAILED)
            return
        if self.detection.send(DetectEvent.OS_FOUND):
            lat, lon = res
            self._apply_location(Location("Current position", lat, lon, timezone_for(lat, lon)))

    def save_settings(self) -> None:
        self.settings.save()
        self._plan_cache.clear()
        self.settings_changed.emit()

    def now(self) -> datetime:
        return datetime.now(self.location.zone)

    # ----- guidance ---------------------------------------------------------------
    def reload_guidance(self) -> None:
        self.guidance = load_guidance()
        self.nodes = node_sectors()
        self._plan_cache.clear()
        self.guidance_changed.emit()

    def sectors_of(self, p: Planet) -> tuple[str, ...]:
        return self.guidance[p].sectors if p in self.guidance else self.nodes.get(p, ())

    # ----- profile / dasha ---------------------------------------------------------
    def set_profile(self, profile: BirthProfile) -> None:
        profile.save()
        self.profile = profile
        self._recompute_chart()
        self._plan_cache.clear()
        self.profile_changed.emit()

    def _recompute_chart(self) -> None:
        self.chart, self.nakshatra, self.profile_error = None, None, ""
        self.profile_status = ProfileStatus.MISSING
        if not self.profile or not self.profile.is_complete:
            return
        try:
            birth = self.profile.birth_datetime()
            self.chart = compute_chart(birth, GeoPos(self.profile.lat, self.profile.lon))
            self.nakshatra = moon_nakshatra(self.chart.moon_longitude)
            self.profile_status = ProfileStatus.READY
        except Exception as exc:  # noqa: BLE001 - surface to the user
            self.profile_error = str(exc)
            self.profile_status = ProfileStatus.ERROR

    def dasha(self, when: datetime) -> DashaState | None:
        if not self.chart or not self.profile:
            return None
        try:
            return dasha_at(self.profile.birth_datetime(), self.chart.moon_longitude, when)
        except ValueError:
            return None

    def harmony(self, hora_lord: Planet, when: datetime) -> Harmony | None:
        st = self.dasha(when)
        if not st or not self.chart:
            return None
        return compute_harmony(hora_lord, st, self.chart)

    # ----- hora / plan ---------------------------------------------------------------
    def hora_now(self, when: datetime) -> Hora:
        return current_hora(when, self.location)

    def day_for(self, when: datetime) -> VedicDay:
        return vedic_day_for(when, self.location)

    def market_session(self, d: date) -> tuple[datetime, datetime]:
        s = self.settings
        return _market_session(d, s.market_open, s.market_close, s.market_tz, self.location.zone)  # type: ignore[arg-type]

    def plan_for(self, d: date) -> MarketPlan:
        """Market plan for calendar date ``d`` (dasha evaluated at market open)."""
        key = (d, self.location, self.settings.market_open, self.settings.market_close,
               self.settings.market_tz)
        if key not in self._plan_cache:
            o, _ = self.market_session(d)
            st = self.dasha(o)
            self._plan_cache[key] = build_plan(
                d, self.location, self.guidance, self.nodes, st, self.chart if st else None,
                self.settings.market_open, self.settings.market_close, self.settings.market_tz)
        return self._plan_cache[key]


class _Signals(QObject):
    done = Signal(object)


class _Task(QRunnable):
    def __init__(self, fn, sig: _Signals) -> None:
        super().__init__()
        self.fn, self.sig = fn, sig

    def run(self) -> None:
        try:
            res = self.fn()
        except Exception as exc:  # noqa: BLE001
            res = exc
        try:
            self.sig.done.emit(res)
        except RuntimeError:  # receiver already destroyed (app quitting) – drop the result
            pass


_keep: list[_Signals] = []


def run_async(fn, callback) -> None:
    """Run ``fn`` on the thread pool; call ``callback(result)`` on the GUI thread."""
    sig = _Signals()
    _keep.append(sig)

    def _finish(res) -> None:
        callback(res)
        _keep.remove(sig)

    sig.done.connect(_finish)
    QThreadPool.globalInstance().start(_Task(fn, sig))
