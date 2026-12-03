"""'Settings' tab: location, notifications, market hours, guidance file."""

from __future__ import annotations

from datetime import datetime

from PySide6.QtCore import QTime, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDoubleSpinBox, QFormLayout, QGroupBox, QHBoxLayout, QLabel,
    QLineEdit, QMessageBox, QPushButton, QSpinBox, QTimeEdit, QVBoxLayout, QWidget,
)

from .. import APP_NAME, DISCLAIMER, __version__
from ..astro.ephemeris import HAVE_SWE
from ..astro.hora import Location
from ..data import guidance as guidance_mod
from ..data.paths import user_data_dir
from ..location.geo import all_timezones, detect_by_ip, timezone_for, valid_tz
from .os_location import request_os_location
from .place_search import PlaceSearch
from .state import AppState, run_async
from .widgets import FitScrollArea


class SettingsTab(QWidget):
    def __init__(self, state: AppState) -> None:
        super().__init__()
        self.state = state
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        body = QWidget()
        root = QVBoxLayout(body)
        self.scroll = FitScrollArea(body)
        outer.addWidget(self.scroll)

        # ---- location
        g = QGroupBox("Location")
        fl = QFormLayout(g)
        self.lbl_loc = QLabel()
        fl.addRow("Current", self.lbl_loc)
        btns = QHBoxLayout()
        self.btn_ip = QPushButton("Auto-detect (IP)")
        self.btn_ip.clicked.connect(self.detect_ip)
        self.btn_os = QPushButton("Use OS location service")
        self.btn_os.clicked.connect(self.detect_os)
        btns.addWidget(self.btn_ip)
        btns.addWidget(self.btn_os)
        btns.addStretch()
        fl.addRow("Detect", btns)
        self.chk_auto = QCheckBox("Auto-detect on start-up")
        fl.addRow("", self.chk_auto)
        self.search = PlaceSearch()
        self.search.picked.connect(lambda c: self.state.set_location(c.to_location()))
        fl.addRow("City search", self.search)
        man = QHBoxLayout()
        self.m_name = QLineEdit()
        self.m_name.setPlaceholderText("Name")
        self.m_lat = QDoubleSpinBox()
        self.m_lat.setRange(-90, 90)
        self.m_lat.setDecimals(4)
        self.m_lon = QDoubleSpinBox()
        self.m_lon.setRange(-180, 180)
        self.m_lon.setDecimals(4)
        self.m_tz = QComboBox()
        self.m_tz.setEditable(True)
        self.m_tz.addItems(all_timezones())
        guess = QPushButton("Guess TZ")
        guess.clicked.connect(lambda: self.m_tz.setCurrentText(timezone_for(self.m_lat.value(), self.m_lon.value())))
        apply_ = QPushButton("Apply")
        apply_.setObjectName("Primary")
        apply_.clicked.connect(self._apply_manual)
        for w in (self.m_name, QLabel("Lat"), self.m_lat, QLabel("Lon"), self.m_lon,
                  QLabel("TZ"), self.m_tz, guess, apply_):
            man.addWidget(w)
        fl.addRow("Manual", man)
        root.addWidget(g)

        # ---- notifications / display
        g2 = QGroupBox("Notifications && display")
        f2 = QFormLayout(g2)
        self.chk_notify = QCheckBox("System-tray notification before each hora change")
        self.sp_minutes = QSpinBox()
        self.sp_minutes.setRange(1, 30)
        self.sp_minutes.setSuffix(" min before")
        self.chk_market_only = QCheckBox("Only for horas that start during market hours")
        self.chk_24h = QCheckBox("24-hour clock")
        self.chk_tray = QCheckBox("Keep running in the tray when the window is closed")
        f2.addRow(self.chk_notify)
        f2.addRow("Lead time", self.sp_minutes)
        f2.addRow(self.chk_market_only)
        f2.addRow(self.chk_24h)
        f2.addRow(self.chk_tray)
        root.addWidget(g2)

        # ---- market
        g3 = QGroupBox("Market session (NSE/BSE)")
        f3 = QFormLayout(g3)
        self.t_open = QTimeEdit()
        self.t_open.setDisplayFormat("HH:mm")
        self.t_close = QTimeEdit()
        self.t_close.setDisplayFormat("HH:mm")
        self.m_mtz = QComboBox()
        self.m_mtz.setEditable(True)
        self.m_mtz.addItems(all_timezones())
        f3.addRow("Open", self.t_open)
        f3.addRow("Close", self.t_close)
        f3.addRow("Exchange timezone", self.m_mtz)
        root.addWidget(g3)

        save = QPushButton("Save settings")
        save.setObjectName("Primary")
        save.clicked.connect(self._save)
        root.addWidget(save)

        # ---- guidance
        g4 = QGroupBox("Hora guidance data (editable JSON)")
        v4 = QVBoxLayout(g4)
        self.lbl_path = QLabel()
        self.lbl_path.setWordWrap(True)
        v4.addWidget(self.lbl_path)
        r4 = QHBoxLayout()
        for text, fn in (("Open guidance JSON", self._open_json), ("Reload", self._reload),
                         ("Reset to defaults", self._reset), ("Open data folder", self._open_folder)):
            b = QPushButton(text)
            b.clicked.connect(fn)
            r4.addWidget(b)
        r4.addStretch()
        v4.addLayout(r4)
        root.addWidget(g4)

        about = QLabel(
            f"<b>{APP_NAME}</b> v{__version__} · Swiss Ephemeris: {'yes' if HAVE_SWE else 'no (astral fallback)'} · "
            f"Lahiri ayanamsa · Vimshottari dasha · true sunrise (upper limb, refraction)<br>"
            f"<b style='color:#FFB86B'>{DISCLAIMER}</b><br>"
            "<span style='color:#8B93A7'>Exchange holidays are not modelled – check the NSE holiday calendar.</span>")
        about.setWordWrap(True)
        root.addWidget(about)
        root.addStretch()

        state.location_changed.connect(self._load)
        self._load()

    def _load(self) -> None:
        s = self.state.settings
        self.lbl_loc.setText(f"<b>{s.location_name}</b> · {s.lat:.4f}, {s.lon:.4f} · {s.tz}")
        self.m_name.setText(s.location_name)
        self.m_lat.setValue(s.lat)
        self.m_lon.setValue(s.lon)
        self.m_tz.setCurrentText(s.tz)
        self.chk_auto.setChecked(s.auto_detect)
        self.chk_notify.setChecked(s.notify)
        self.sp_minutes.setValue(s.notify_minutes)
        self.chk_market_only.setChecked(s.notify_market_only)
        self.chk_24h.setChecked(s.clock_24h)
        self.chk_tray.setChecked(s.minimize_to_tray)
        self.t_open.setTime(QTime.fromString(s.market_open, "HH:mm"))
        self.t_close.setTime(QTime.fromString(s.market_close, "HH:mm"))
        self.m_mtz.setCurrentText(s.market_tz)
        self.lbl_path.setText(f"User copy: {guidance_mod.user_path()}")

    def _save(self) -> None:
        s = self.state.settings
        if not valid_tz(self.m_mtz.currentText()):
            QMessageBox.warning(self, "Settings", "Unknown exchange timezone.")
            return
        if self.t_open.time() >= self.t_close.time():
            QMessageBox.warning(self, "Settings", "Market open must be before close.")
            return
        s.auto_detect = self.chk_auto.isChecked()
        s.notify = self.chk_notify.isChecked()
        s.notify_minutes = self.sp_minutes.value()
        s.notify_market_only = self.chk_market_only.isChecked()
        s.clock_24h = self.chk_24h.isChecked()
        s.minimize_to_tray = self.chk_tray.isChecked()
        s.market_open = self.t_open.time().toString("HH:mm")
        s.market_close = self.t_close.time().toString("HH:mm")
        s.market_tz = self.m_mtz.currentText()
        self.state.save_settings()
        QMessageBox.information(self, "Settings", "Saved.")

    def _apply_manual(self) -> None:
        tz = self.m_tz.currentText().strip()
        if not valid_tz(tz):
            QMessageBox.warning(self, "Location", f"Unknown timezone: {tz}")
            return
        self.state.set_location(Location(self.m_name.text().strip() or "Custom",
                                         self.m_lat.value(), self.m_lon.value(), tz))

    # ---- detection -------------------------------------------------------------
    def detect_ip(self, silent: bool = False) -> None:
        self.btn_ip.setEnabled(False)

        def done(loc) -> None:
            self.btn_ip.setEnabled(True)
            if isinstance(loc, Location):
                self.state.set_location(loc)
            elif not silent:
                QMessageBox.information(self, "Location", "IP geolocation failed (offline?). "
                                        "Trying the OS location service…")
                self.detect_os()
            else:
                self.detect_os(silent=True)

        run_async(detect_by_ip, done)

    def detect_os(self, silent: bool = False) -> None:
        self.btn_os.setEnabled(False)

        def done(res) -> None:
            self.btn_os.setEnabled(True)
            if res is None:
                if not silent:
                    QMessageBox.information(self, "Location", "OS location service unavailable. "
                                            "Use city search or enter coordinates manually.")
                return
            lat, lon = res
            self.state.set_location(Location("Current position", lat, lon, timezone_for(lat, lon)))

        request_os_location(self, done)

    # ---- guidance file ---------------------------------------------------------------
    def _open_json(self) -> None:
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(guidance_mod.user_path())))

    def _open_folder(self) -> None:
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(user_data_dir())))

    def _reload(self) -> None:
        self.state.reload_guidance()
        QMessageBox.information(self, "Guidance", "Guidance reloaded (invalid files fall back to defaults).")

    def _reset(self) -> None:
        if QMessageBox.question(self, "Guidance", "Replace your guidance file with the defaults?") \
                == QMessageBox.Yes:
            guidance_mod.reset_to_defaults()
            self.state.reload_guidance()

    def refresh(self, _now: datetime) -> None:  # interface parity
        pass
