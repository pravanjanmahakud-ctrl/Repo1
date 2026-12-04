"""Main dashboard window with header, day timeline, tabs and tray notifications."""

from __future__ import annotations

from datetime import datetime, timedelta

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QAction, QCloseEvent
from PySide6.QtWidgets import (
    QApplication, QHBoxLayout, QLabel, QMainWindow, QMenu, QSizePolicy, QSystemTrayIcon,
    QTabWidget, QVBoxLayout, QWidget,
)

from .. import APP_NAME, DISCLAIMER
from ..astro.hora import horas_from
from ..astro.planets import Planet
from ..market.alerts import AlertPolicy, AlertScheduler
from ..market.states import RATING_COLORS, MarketPhase, phase_label
from .dasha_tab import DashaTab
from .now_tab import NowTab
from .sectors_tab import SectorsTab
from .settings_tab import SettingsTab
from .state import AppState
from .states import WINDOW_LIFECYCLE, WindowEvent, WindowState
from .today_tab import TodayTab
from .widgets import DayTimeline, Panel, fmt_td, planet_icon


class MainWindow(QMainWindow):
    def __init__(self, state: AppState) -> None:
        super().__init__()
        self.state = state
        self.setWindowTitle(APP_NAME)
        self.setWindowIcon(planet_icon(Planet.SUN, 128))
        self.resize(1280, 860)
        self.alerts = AlertScheduler()
        self._last_lord: Planet | None = None
        self.lifecycle = WINDOW_LIFECYCLE.create()
        self._tray_hint_shown = False

        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(14, 10, 14, 10)

        # ---- header
        header = Panel()
        hl = QHBoxLayout(header)
        self.lbl_clock = QLabel()
        self.lbl_clock.setObjectName("Title")
        self.lbl_info = QLabel()
        self.lbl_info.setObjectName("Muted")
        self.lbl_market = QLabel()
        self.lbl_market.setObjectName("Pill")
        self.lbl_market.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        left = QVBoxLayout()
        left.addWidget(self.lbl_clock)
        left.addWidget(self.lbl_info)
        hl.addLayout(left, 1)
        hl.addWidget(self.lbl_market)
        root.addWidget(header)

        self.timeline = DayTimeline()
        root.addWidget(self.timeline)

        # ---- tabs
        self.tabs = QTabWidget()
        self.now_tab = NowTab(state)
        self.today_tab = TodayTab(state)
        self.dasha_tab = DashaTab(state)
        self.sectors_tab = SectorsTab(state)
        self.settings_tab = SettingsTab(state)
        for w, name in ((self.now_tab, "Now"), (self.today_tab, "Today"), (self.dasha_tab, "Dasha"),
                        (self.sectors_tab, "Sectors"), (self.settings_tab, "Settings")):
            self.tabs.addTab(w, name)
        root.addWidget(self.tabs, 1)

        disc = QLabel(f"⚠ {DISCLAIMER}")
        disc.setObjectName("Disclaimer")
        disc.setAlignment(Qt.AlignCenter)
        root.addWidget(disc)

        self._setup_tray()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(1000)
        state.location_changed.connect(self._reset_notifications)
        state.settings_changed.connect(self._reset_notifications)
        self.tick()
        if state.settings.auto_detect:
            QTimer.singleShot(300, state.detect_location)

    # ---- tray ---------------------------------------------------------------
    def _setup_tray(self) -> None:
        self.tray: QSystemTrayIcon | None = None
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return
        self.tray = QSystemTrayIcon(planet_icon(Planet.SUN), self)
        menu = QMenu()
        show = QAction("Show " + APP_NAME, self)
        show.triggered.connect(self._show)
        quit_ = QAction("Quit", self)
        quit_.triggered.connect(self._quit)
        menu.addAction(show)
        menu.addSeparator()
        menu.addAction(quit_)
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(
            lambda r: self._show() if r in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick) else None)
        self.tray.show()

    # ---- lifecycle (see ui/states.py: WindowLifecycle) -----------------------------
    def _show(self) -> None:
        if self.lifecycle.send(WindowEvent.RESTORE):
            self.showNormal()
            self.raise_()
            self.activateWindow()

    def _quit(self) -> None:
        if self.lifecycle.send(WindowEvent.QUIT):
            QApplication.quit()

    def closeEvent(self, e: QCloseEvent) -> None:  # noqa: N802
        to_tray = self.tray is not None and self.state.settings.minimize_to_tray
        if to_tray and self.lifecycle.send(WindowEvent.CLOSE_TO_TRAY):
            e.ignore()
            self.hide()
            if not self._tray_hint_shown:
                self.tray.showMessage(APP_NAME, "Still running in the tray. Right-click the icon to quit.",
                                      QSystemTrayIcon.Information, 4000)
                self._tray_hint_shown = True
            return
        self.lifecycle.send(WindowEvent.QUIT)
        super().closeEvent(e)
        QApplication.quit()

    def _reset_notifications(self) -> None:
        self.alerts.reset()

    # ---- refresh ------------------------------------------------------------
    def tick(self) -> None:
        st = self.state
        now = st.now()
        try:
            day = st.day_for(now)
            h = day.hora_at(now) or st.hora_now(now)
        except Exception as exc:  # noqa: BLE001 - keep the UI alive
            self.lbl_info.setText(f"Calculation error: {exc}")
            return
        loc = st.location
        self.lbl_clock.setText(f"{now.strftime(st.time_fmt)}  ·  {h.lord.symbol} {h.lord.value} hora  ·  "
                               f"{fmt_td((h.end - now).total_seconds())} left")
        self.lbl_info.setText(
            f"📍 {loc.name} ({loc.lat:.3f}, {loc.lon:.3f}, {loc.tz})  ·  {now:%a %d %b %Y}  ·  "
            f"Vara: {day.vara} ({day.lord.symbol} {day.lord.value})  ·  "
            f"Sunrise {day.sunrise.strftime(st.short_fmt)}  ·  Sunset {day.sunset.strftime(st.short_fmt)}")
        plan = st.plan_for(now.astimezone(st.location.zone).date())
        phase = plan.phase(now)
        status = phase_label(phase, now, plan.open)
        col = "#30D158" if phase is MarketPhase.OPEN else "#8B93A7"
        win = plan.window_at(now) if phase is MarketPhase.OPEN else None
        if win:
            col = RATING_COLORS[win.rating]
            status += f" · {win.rating.upper()}"
        self.lbl_market.setText(status)
        self.lbl_market.setStyleSheet(f"background:{col};")
        self.timeline.set_data(day, plan, now, st.short_fmt)
        if self.tray:
            self.tray.setToolTip(f"{APP_NAME}: {h.lord.value} hora until {h.end.strftime(st.short_fmt)}")
            if h.lord != self._last_lord:
                self.tray.setIcon(planet_icon(h.lord))
                self.setWindowIcon(planet_icon(h.lord, 128))
                self._last_lord = h.lord
        current = self.tabs.currentWidget()
        if self.lifecycle.is_in(WindowState.SHOWN) and self.isVisible() and hasattr(current, "refresh"):
            current.refresh(now)
        self._maybe_notify(now)

    def _maybe_notify(self, now: datetime) -> None:
        """Drive the per-hora alert machines (see market/alerts.py)."""
        if not self.tray:
            return
        s = self.state.settings
        policy = AlertPolicy(s.notify, timedelta(minutes=s.notify_minutes), s.notify_market_only)

        def in_market(h) -> bool:
            plan = self.state.plan_for(h.start.date())
            return plan.phase(h.start) is MarketPhase.OPEN

        upcoming = horas_from(now, self.state.location, 2)[1]
        nxt = self.alerts.poll(now, upcoming, policy, in_market)
        if nxt is None:
            return
        g = self.state.guidance[nxt.lord]
        mins = max(1, round((nxt.start - now).total_seconds() / 60))
        self.tray.showMessage(
            f"{nxt.lord.symbol} {nxt.lord.value} hora in {mins} min",
            f"{nxt.start.strftime(self.state.short_fmt)}–{nxt.end.strftime(self.state.short_fmt)} · "
            f"{g.tone.entries} for entries · {g.tone.bias}\nSectors: {', '.join(g.sectors)}",
            planet_icon(nxt.lord), 10000)
