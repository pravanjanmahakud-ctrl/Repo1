"""'Today' tab: 24-hora table, colour-coded market plan and exports."""

from __future__ import annotations

from datetime import date, datetime
from pathlib import Path

from PySide6.QtCore import QDate, Qt
from PySide6.QtGui import QColor, QFont, QPageSize, QPdfWriter, QTextDocument
from PySide6.QtWidgets import (
    QAbstractItemView, QDateEdit, QFileDialog, QHBoxLayout, QHeaderView, QLabel,
    QMessageBox, QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from ..astro.hora import VedicDay, vedic_day
from ..market.export import export_csv, plan_html
from ..market.planner import RATING_COLORS, MarketPlan
from ..market.states import Rating
from ..data.storage import ProfileStatus
from .state import AppState
from .states import TODAY_DATE_MODE, DateEvent, DateMode
from .theme import TONE_COLORS
from .widgets import MarketTimeline, Panel

COLS = ["#", "Lord", "Start", "End", "Min", "Day/Night", "Tone", "Bias", "Market overlap", "Sectors"]


class TodayTab(QWidget):
    def __init__(self, state: AppState) -> None:
        super().__init__()
        self.state = state
        self._day: VedicDay | None = None
        self._plan: MarketPlan | None = None
        self.mode = TODAY_DATE_MODE.create()
        self._pinned: date | None = None  # only meaningful in DateMode.PINNED
        root = QVBoxLayout(self)

        bar = QHBoxLayout()
        bar.addWidget(QLabel("Date:"))
        self.date = QDateEdit()
        self.date.setCalendarPopup(True)
        self.date.setDisplayFormat("ddd, dd MMM yyyy")
        self.date.dateChanged.connect(self._date_changed)
        bar.addWidget(self.date)
        today = QPushButton("Today")
        today.clicked.connect(self._go_today)
        bar.addWidget(today)
        bar.addStretch()
        self.btn_csv = QPushButton("Export CSV")
        self.btn_csv.clicked.connect(self._export_csv)
        self.btn_pdf = QPushButton("Export PDF")
        self.btn_pdf.setObjectName("Primary")
        self.btn_pdf.clicked.connect(self._export_pdf)
        bar.addWidget(self.btn_csv)
        bar.addWidget(self.btn_pdf)
        root.addLayout(bar)

        mp = Panel()
        ml = QVBoxLayout(mp)
        self.lbl_market_title = QLabel()
        self.lbl_market_title.setStyleSheet("font-weight:700; font-size:11pt;")
        ml.addWidget(self.lbl_market_title)
        self.timeline = MarketTimeline()
        ml.addWidget(self.timeline)
        self.lbl_summary = QLabel()
        self.lbl_summary.setWordWrap(True)
        self.lbl_summary.setTextFormat(Qt.RichText)
        ml.addWidget(self.lbl_summary)
        root.addWidget(mp)

        self.lbl_day = QLabel()
        self.lbl_day.setObjectName("Muted")
        root.addWidget(self.lbl_day)
        self.table = QTableWidget(24, len(COLS))
        self.table.setHorizontalHeaderLabels(COLS)
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setStretchLastSection(True)
        root.addWidget(self.table, 1)

        for sig in (state.location_changed, state.profile_changed, state.guidance_changed,
                    state.settings_changed):
            sig.connect(self._invalidate)
        self._go_today()

    # ---- data ---------------------------------------------------------------
    def _invalidate(self) -> None:
        self._day = None
        self.refresh(self.state.now())

    def _go_today(self) -> None:
        self.mode.send(DateEvent.GO_TODAY)
        self._pinned = None
        self.date.blockSignals(True)
        now = self.state.now()
        vd = self.state.day_for(now)
        self.date.setDate(QDate(vd.civil_date.year, vd.civil_date.month, vd.civil_date.day))
        self.date.blockSignals(False)
        self._invalidate()

    def _date_changed(self, qd: QDate) -> None:
        picked = date(qd.year(), qd.month(), qd.day())
        if picked == self.state.day_for(self.state.now()).civil_date:
            self.mode.send(DateEvent.GO_TODAY)  # back to auto-advancing at sunrise
            self._pinned = None
        else:
            self.mode.send(DateEvent.PICK_DATE)
            self._pinned = picked
        self._invalidate()

    def _selected(self, now: datetime) -> date:
        if self.mode.is_in(DateMode.PINNED) and self._pinned:
            return self._pinned
        today = self.state.day_for(now).civil_date
        if self.date.date().toPython() != today:  # keep the picker in sync after sunrise
            self.date.blockSignals(True)
            self.date.setDate(QDate(today.year, today.month, today.day))
            self.date.blockSignals(False)
        return today

    def refresh(self, now: datetime) -> None:
        d = self._selected(now)
        if self._day is None or self._day.civil_date != d:
            self._day = vedic_day(d, self.state.location)
            self._plan = self.state.plan_for(d)
            self._fill()
        assert self._plan
        self.timeline.set_data(self._plan, now, self.state.short_fmt)
        self._highlight_current(now)

    def _fill(self) -> None:
        st, day, plan = self.state, self._day, self._plan
        assert day and plan
        self.lbl_day.setText(
            f"{day.vara} · day lord {day.lord.symbol} {day.lord.value} · sunrise {day.sunrise.strftime(st.time_fmt)} · "
            f"sunset {day.sunset.strftime(st.time_fmt)} · next sunrise {day.next_sunrise.strftime(st.time_fmt)} · "
            f"day hora {day.day_hora_length.total_seconds() / 60:.1f} min · night hora "
            f"{day.night_hora_length.total_seconds() / 60:.1f} min"
            + (" · ⚠ polar fallback" if day.approximate else ""))
        for r, h in enumerate(day.horas):
            g = st.guidance[h.lord]
            ov = min(h.end, plan.close) - max(h.start, plan.open)
            ov_min = int(ov.total_seconds() // 60) if ov.total_seconds() > 0 else 0
            vals = [str(h.index), f"{h.lord.symbol} {h.lord.value}", h.start.strftime(st.time_fmt),
                    h.end.strftime(st.time_fmt), f"{h.duration.total_seconds() / 60:.1f}",
                    "Day" if h.is_day else "Night", g.tone.entries.capitalize(), g.tone.bias,
                    f"{ov_min} min" if ov_min else "", ", ".join(g.sectors)]
            win = next((w for w in plan.windows if w.hora == h), None)
            for c, v in enumerate(vals):
                it = QTableWidgetItem(v)
                if c == 1:
                    it.setForeground(QColor(h.lord.color))
                    f = QFont(it.font())
                    f.setBold(True)
                    it.setFont(f)
                if c == 6:
                    it.setForeground(QColor(TONE_COLORS[g.tone.entries]))
                if ov_min:
                    bg = QColor(RATING_COLORS[win.rating]) if win else QColor("#3A3320")
                    bg.setAlpha(55)
                    it.setBackground(bg)
                if c == 8 and win:
                    it.setText(f"{ov_min} min · {win.rating.upper()} ({win.score})")
                    it.setForeground(QColor(RATING_COLORS[win.rating]))
                self.table.setItem(r, c, it)
        self._fill_summary()

    def _fill_summary(self) -> None:
        st, plan = self.state, self._plan
        assert plan
        fmt = st.short_fmt
        title = f"Share-market plan · {plan.market_date:%a %d %b %Y} · {plan.open.strftime(fmt)}–{plan.close.strftime(fmt)}"
        if st.location.tz != st.settings.market_tz:
            title += f" (local time; market {st.settings.market_open}–{st.settings.market_close} IST)"
        self.lbl_market_title.setText(title)

        def wl(ws) -> str:
            if not ws:
                return "<i>none</i>"
            return ", ".join(
                f"<span style='color:{RATING_COLORS[w.rating]}'><b>{w.start.strftime(fmt)}–{w.end.strftime(fmt)}</b></span>"
                f" {w.hora.lord.symbol} {w.hora.lord.value} ({w.score})" for w in ws)

        parts = []
        if plan.closed_reason:
            parts.append(f"<b style='color:#FF9F0A'>{plan.closed_reason}</b>")
        parts.append(f"<b>Best windows for entries:</b> {wl(plan.best)}")
        parts.append(f"<b>Windows to avoid:</b> {wl(plan.avoid)}")
        amber = [w for w in plan.windows if w.rating is Rating.AMBER]
        parts.append(f"<b>Neutral / selective:</b> {wl(amber)}")
        if plan.dasha_sectors:
            sec = " · ".join(f"<b>{l.symbol} {l.value}</b>: {', '.join(s)}" for l, s in plan.dasha_sectors.items())
            parts.append(f"<b>Sectors favoured by your Dasha lords:</b> {sec}")
        else:
            parts.append("<span style='color:#8B93A7'>Scores use hora tone only (base 55). "
                         "Add birth details in the Dasha tab for personal scores.</span>")
        parts.append("<span style='color:#8B93A7'>Score = harmony (or 55) + tone (supportive +10, neutral 0, "
                     "cautious −12). Green ≥ 65, amber 45–64, red &lt; 45. Traditional notes only.</span>")
        self.lbl_summary.setText("<br>".join(parts))

    def _highlight_current(self, now: datetime) -> None:
        if not self._day:
            return
        for r, h in enumerate(self._day.horas):
            if h.contains(now):
                if self.table.currentRow() != r:
                    self.table.selectRow(r)
                return

    # ---- export ---------------------------------------------------------------
    def _default_name(self, ext: str) -> str:
        assert self._day
        return str(Path.home() / f"hora_plan_{self._day.civil_date.isoformat()}.{ext}")

    def _export_csv(self) -> None:
        if not self._day or not self._plan:
            return
        path, _ = QFileDialog.getSaveFileName(self, "Export CSV", self._default_name("csv"), "CSV (*.csv)")
        if not path:
            return
        try:
            export_csv(Path(path), self._day, self._plan, self.state.guidance)
            QMessageBox.information(self, "Export", f"Saved {path}")
        except OSError as exc:
            QMessageBox.warning(self, "Export failed", str(exc))

    def harmony_text(self) -> str:
        st = self.state
        if not self._plan or st.profile_status is not ProfileStatus.READY:
            return ""
        o = self._plan.open
        state = st.dasha(o)
        if not state:
            return ""
        lines = [f"Dasha at market open: MD {state.mahadasha.lord.value} / AD {state.antardasha.lord.value}"
                 f" / PD {state.pratyantardasha.lord.value}"]
        seen = set()
        for w in self._plan.windows:
            if w.harmony and w.hora.lord not in seen:
                seen.add(w.hora.lord)
                lines.append(w.harmony.explain())
        return "\n".join(lines)

    def _export_pdf(self) -> None:
        if not self._day or not self._plan:
            return
        path, _ = QFileDialog.getSaveFileName(self, "Export PDF", self._default_name("pdf"), "PDF (*.pdf)")
        if not path:
            return
        doc = QTextDocument()
        doc.setHtml(plan_html(self._day, self._plan, self.state.guidance,
                              self.state.location.name, self.harmony_text()))
        writer = QPdfWriter(path)
        writer.setPageSize(QPageSize(QPageSize.A4))
        writer.setResolution(110)
        doc.setPageSize(writer.pageLayout().paintRectPixels(writer.resolution()).size().toSizeF())
        doc.print_(writer)
        QMessageBox.information(self, "Export", f"Saved {path}")


