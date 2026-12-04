"""'Dasha' tab: birth profile, natal chart, Vimshottari periods, harmony."""

from __future__ import annotations

from datetime import datetime

from PySide6.QtCore import QDate, Qt, QTime
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView, QComboBox, QDateEdit, QDoubleSpinBox, QFormLayout, QGridLayout,
    QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMessageBox, QPushButton,
    QTableWidget, QTableWidgetItem, QTimeEdit, QVBoxLayout, QWidget,
)

from ..astro.chart import SIGNS, Dignity
from ..astro.dasha import mahadashas
from ..astro.planets import Planet
from ..data.storage import BirthProfile, ProfileStatus
from ..location.geo import all_timezones
from ..market.harmony import RELATION_COLOR, relations_to_hora
from .place_search import PlaceSearch
from .state import AppState
from .widgets import FitScrollArea, Panel

DIGNITY_COLOR = {
    Dignity.EXALTED: "#30D158", Dignity.MOOLATRIKONA: "#30D158", Dignity.OWN: "#64D2FF",
    Dignity.FRIEND: "#A5D6A7", Dignity.NEUTRAL: "#E6E8EE", Dignity.ENEMY: "#FF9F0A",
    Dignity.DEBILITATED: "#FF453A",
}
DF = "%d %b %Y"


class DashaTab(QWidget):
    def __init__(self, state: AppState) -> None:
        super().__init__()
        self.state = state
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        body = QWidget()
        root = QVBoxLayout(body)
        self.scroll = FitScrollArea(body)
        outer.addWidget(self.scroll)

        # ---- profile form
        form_panel = Panel()
        fl = QFormLayout(form_panel)
        self.name = QLineEdit()
        self.bdate = QDateEdit()
        self.bdate.setCalendarPopup(True)
        self.bdate.setDisplayFormat("dd MMM yyyy")
        self.bdate.setDateRange(QDate(1900, 1, 1), QDate(2100, 12, 31))
        self.btime = QTimeEdit()
        self.btime.setDisplayFormat("HH:mm")
        self.place = QLineEdit()
        self.search = PlaceSearch()
        self.search.picked.connect(self._place_picked)
        self.lat = QDoubleSpinBox()
        self.lat.setRange(-90, 90)
        self.lat.setDecimals(4)
        self.lon = QDoubleSpinBox()
        self.lon.setRange(-180, 180)
        self.lon.setDecimals(4)
        self.tz = QComboBox()
        self.tz.setEditable(True)
        self.tz.addItems(all_timezones())
        save = QPushButton("Save profile && compute")
        save.setObjectName("Primary")
        save.clicked.connect(self._save)
        fl.addRow(QLabel("<b>Birth profile</b> (saved locally)"))
        fl.addRow("Name", self.name)
        fl.addRow("Birth date", self.bdate)
        fl.addRow("Birth time (local, 24h)", self.btime)
        fl.addRow("Find birth place", self.search)
        fl.addRow("Place name", self.place)
        ll = QHBoxLayout()
        ll.addWidget(QLabel("Lat"))
        ll.addWidget(self.lat)
        ll.addWidget(QLabel("Lon"))
        ll.addWidget(self.lon)
        ll.addWidget(QLabel("Timezone"))
        ll.addWidget(self.tz, 1)
        fl.addRow("Coordinates", ll)
        fl.addRow("", save)
        root.addWidget(form_panel)

        # ---- results
        self.summary = QLabel()
        self.summary.setWordWrap(True)
        self.summary.setTextFormat(Qt.RichText)
        sp = Panel()
        sl = QVBoxLayout(sp)
        sl.addWidget(self.summary)
        root.addWidget(sp)

        grid = QGridLayout()
        self.rel_label = QLabel()
        self.rel_label.setWordWrap(True)
        self.rel_label.setTextFormat(Qt.RichText)
        rp = Panel()
        QVBoxLayout(rp).addWidget(self.rel_label)
        grid.addWidget(rp, 0, 0)
        self.chart_table = QTableWidget(9, 5)
        self.chart_table.setHorizontalHeaderLabels(["Planet", "Sign", "Degree", "House", "Dignity"])
        self.chart_table.verticalHeader().setVisible(False)
        self.chart_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.chart_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.chart_table.setMinimumHeight(310)
        grid.addWidget(self.chart_table, 0, 1)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)
        root.addLayout(grid)

        root.addWidget(QLabel("<b>Mahadasha sequence</b> (current antardashas expanded)"))
        self.md_table = QTableWidget(0, 4)
        self.md_table.setHorizontalHeaderLabels(["Period", "Lord", "Start", "End"])
        self.md_table.verticalHeader().setVisible(False)
        self.md_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.md_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.md_table.setMinimumHeight(360)
        root.addWidget(self.md_table)

        self._load_profile()
        state.profile_changed.connect(self._render_static)
        self._rel_key = None
        self._render_static()

    # ---- profile ---------------------------------------------------------------
    def _load_profile(self) -> None:
        p = self.state.profile
        if not p:
            self.tz.setCurrentText("Asia/Kolkata")
            self.bdate.setDate(QDate(1990, 1, 1))
            self.btime.setTime(QTime(12, 0))
            return
        self.name.setText(p.name)
        if p.birth_date:
            self.bdate.setDate(QDate.fromString(p.birth_date, "yyyy-MM-dd"))
        if p.birth_time:
            self.btime.setTime(QTime.fromString(p.birth_time, "HH:mm"))
        self.place.setText(p.place)
        self.lat.setValue(p.lat)
        self.lon.setValue(p.lon)
        self.tz.setCurrentText(p.tz)

    def _place_picked(self, c) -> None:
        self.place.setText(f"{c.name}, {c.country}")
        self.lat.setValue(c.lat)
        self.lon.setValue(c.lon)
        self.tz.setCurrentText(c.tz)

    def _save(self) -> None:
        from ..location.geo import valid_tz

        tz = self.tz.currentText().strip()
        if not valid_tz(tz):
            QMessageBox.warning(self, "Profile", f"Unknown timezone: {tz}")
            return
        if self.lat.value() == 0 and self.lon.value() == 0:
            QMessageBox.warning(self, "Profile", "Please choose the birth place (latitude/longitude).")
            return
        prof = BirthProfile(
            name=self.name.text().strip(),
            birth_date=self.bdate.date().toString("yyyy-MM-dd"),
            birth_time=self.btime.time().toString("HH:mm"),
            place=self.place.text().strip(), lat=self.lat.value(), lon=self.lon.value(), tz=tz)
        self.state.set_profile(prof)
        if self.state.profile_status is ProfileStatus.ERROR:
            QMessageBox.warning(self, "Profile", self.state.profile_error)

    # ---- rendering ---------------------------------------------------------------
    def _render_static(self) -> None:
        st = self.state
        self._rel_key = None
        if st.profile_status is not ProfileStatus.READY or not st.profile or not st.chart or not st.nakshatra:
            self.summary.setText("Enter your birth date, time and place, then press <b>Save profile &amp; compute</b>."
                                 + (f"<br><span style='color:#FF453A'>{st.profile_error}</span>" if st.profile_error else ""))
            self.chart_table.setRowCount(0)
            self.md_table.setRowCount(0)
            self.rel_label.setText("")
            return
        ch, nk = st.chart, st.nakshatra
        now = st.now()
        ds = st.dasha(now)
        asc = ch.ascendant
        txt = (f"<b>{st.profile.name or 'Profile'}</b> · born {st.profile.birth_date} {st.profile.birth_time} "
               f"({st.profile.tz}) at {st.profile.place}<br>"
               f"Lagna (Lahiri, whole-sign houses): <b>{SIGNS[int(asc // 30)]} {asc % 30:.2f}°</b> · "
               f"Moon nakshatra: <b>{nk.name}</b> pada {nk.pada} (lord {nk.lord.value}, "
               f"{nk.fraction_elapsed * 100:.1f}% elapsed)")
        if ds:
            def per(label: str, p, colour: str) -> str:
                span = (p.end - p.start).total_seconds()
                pct = 100 * (now - p.start).total_seconds() / span
                return (f"<tr><td>{label}</td><td style='color:{colour}'><b>{p.lord.symbol} {p.lord.value}</b></td>"
                        f"<td>{p.start.astimezone(now.tzinfo):{DF}}</td><td>→ {p.end.astimezone(now.tzinfo):{DF}}</td>"
                        f"<td style='color:#8B93A7'>{pct:.0f}% done</td></tr>")
            txt += ("<table cellpadding='5' style='margin-top:8px'>"
                    + per("Mahadasha", ds.mahadasha, ds.mahadasha.lord.color)
                    + per("Antardasha", ds.antardasha, ds.antardasha.lord.color)
                    + per("Pratyantardasha", ds.pratyantardasha, ds.pratyantardasha.lord.color)
                    + "</table>")
        self.summary.setText(txt)

        for r, p in enumerate(Planet):
            pl = ch.placements[p]
            vals = [f"{p.symbol} {p.value}" + (" (R)" if pl.retrograde and p not in (Planet.RAHU, Planet.KETU) else ""),
                    pl.sign_name, f"{int(pl.degree_in_sign)}°{int((pl.degree_in_sign % 1) * 60):02d}′",
                    str(pl.house), pl.dignity.value]
            for c, v in enumerate(vals):
                it = QTableWidgetItem(v)
                if c == 0:
                    it.setForeground(QColor(p.color))
                if c == 4:
                    it.setForeground(QColor(DIGNITY_COLOR[pl.dignity]))
                self.chart_table.setItem(r, c, it)

        rows: list[tuple[str, Planet, datetime, datetime, bool]] = []
        for md in mahadashas(st.profile.birth_datetime(), ch.moon_longitude):
            cur = md.contains(now)
            rows.append(("Mahadasha", md.lord, md.start, md.end, cur))
            if cur:
                for ad in md.sub_periods():
                    rows.append(("   Antardasha", ad.lord, ad.start, ad.end, ad.contains(now)))
        self.md_table.setRowCount(len(rows))
        for r, (lvl, lord, s, e, cur) in enumerate(rows):
            for c, v in enumerate([lvl, f"{lord.symbol} {lord.value}",
                                   s.astimezone(now.tzinfo).strftime(DF), e.astimezone(now.tzinfo).strftime(DF)]):
                it = QTableWidgetItem(v)
                if cur:
                    it.setBackground(QColor(60, 50, 20))
                if c == 1:
                    it.setForeground(QColor(lord.color))
                self.md_table.setItem(r, c, it)
        self.scroll.fit()

    def refresh(self, now: datetime) -> None:
        st = self.state
        if st.profile_status is not ProfileStatus.READY or not st.chart:
            return
        h = st.hora_now(now)
        key = (h.lord, h.start)
        if key == self._rel_key:
            return
        self._rel_key = key
        ds = st.dasha(now)
        harm = st.harmony(h.lord, now)
        if not ds or not harm:
            return
        rows = []
        for r in relations_to_hora(ds, h.lord):
            pl = st.chart.placements[r.lord]
            rows.append(
                f"<tr><td>{r.level}</td><td style='color:{r.lord.color}'><b>{r.lord.symbol} {r.lord.value}</b></td>"
                f"<td style='color:{RELATION_COLOR[r.relation]}'><b>{r.relation.value}</b><br>"
                f"<small>{r.note}</small></td>"
                f"<td>house {pl.house}, {pl.sign_name}<br><small style='color:{DIGNITY_COLOR[pl.dignity]}'>"
                f"{pl.dignity.value}</small></td></tr>")
        hp = st.chart.placements[h.lord]
        col = harm.band.color
        comps = "".join(f"<li>{c.label}: <b>{c.points:.1f}/{c.max_points}</b><br><small>{c.detail}</small></li>"
                        for c in harm.components)
        self.rel_label.setText(
            f"<b>Current hora lord:</b> <span style='color:{h.lord.color}'><b>{h.lord.symbol} {h.lord.value}</b></span>"
            f" — natal house {hp.house}, {hp.sign_name}, "
            f"<span style='color:{DIGNITY_COLOR[hp.dignity]}'>{hp.dignity.value}</span>"
            f"<table cellpadding='5' style='margin-top:6px'><tr><th align='left'>Level</th><th align='left'>Lord</th>"
            f"<th align='left'>Relation to hora lord</th><th align='left'>Natal placement</th></tr>{''.join(rows)}</table>"
            f"<p style='font-size:20pt;color:{col};margin:6px 0'><b>{harm.score}/100</b> "
            f"<span style='font-size:11pt'>Hora–Dasha Harmony · {harm.band}</span></p>"
            f"<ul style='margin-left:-20px'>{comps}</ul>"
            f"<small style='color:#8B93A7'>Relation = how each dasha lord naturally regards the hora lord "
            f"(Parashari table; Rahu ≈ Saturn, Ketu ≈ Mars). Values: Same 1.0, Friend 0.8, Neutral 0.5, Enemy 0.15; "
            f"weights MD 50% / AD 30% / PD 20% of 60 pts. Dignity up to 25, house up to 15.</small>")
        self.scroll.fit()
