"""'Now' tab: current hora card, next 3 horas, guidance and harmony."""

from __future__ import annotations

from datetime import datetime

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox, QGridLayout, QHBoxLayout, QLabel, QPushButton, QSizePolicy,
    QVBoxLayout, QWidget,
)

from ..astro.hora import Hora, horas_from
from ..market.harmony import RELATION_COLOR
from .chant import open_chant
from ..data.storage import ProfileStatus
from .state import AppState
from .theme import TONE_COLORS
from .widgets import CountdownRing, FitScrollArea, MiniHoraCard, Panel, fmt_td, hline


def _label(text: str = "", name: str | None = None, wrap: bool = True) -> QLabel:
    lab = QLabel(text)
    lab.setWordWrap(wrap)
    if name:
        lab.setObjectName(name)
    return lab


class NowTab(QWidget):
    def __init__(self, state: AppState) -> None:
        super().__init__()
        self.state = state
        self._shown_lord = None
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        body = QWidget()
        root = QVBoxLayout(body)
        self.scroll = FitScrollArea(body)
        outer.addWidget(self.scroll)
        root.setSpacing(12)

        top = QHBoxLayout()
        root.addLayout(top)

        # --- current hora card
        card = Panel()
        cl = QVBoxLayout(card)
        self.ring = CountdownRing()
        self.lbl_name = _label("", "Title", wrap=False)
        self.lbl_name.setAlignment(Qt.AlignCenter)
        self.lbl_time = _label("", "Muted")
        self.lbl_time.setAlignment(Qt.AlignCenter)
        self.lbl_meta = _label("", "Muted")
        self.lbl_meta.setAlignment(Qt.AlignCenter)
        cl.addWidget(_label("CURRENT HORA", "Muted"))
        cl.addWidget(self.ring, 1)
        cl.addWidget(self.lbl_name)
        cl.addWidget(self.lbl_time)
        cl.addWidget(self.lbl_meta)
        card.setMinimumWidth(320)
        top.addWidget(card, 4)

        # --- guidance card
        gcard = Panel()
        gl = QVBoxLayout(gcard)
        head = QHBoxLayout()
        self.lbl_g_title = _label("", "Title", wrap=False)
        self.lbl_nature = QLabel()
        self.lbl_nature.setObjectName("Pill")
        self.lbl_tone = QLabel()
        self.lbl_tone.setObjectName("Pill")
        for pill in (self.lbl_nature, self.lbl_tone):
            pill.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        head.addWidget(self.lbl_g_title)
        head.addStretch()
        head.addWidget(self.lbl_nature)
        head.addWidget(self.lbl_tone)
        gl.addLayout(head)
        self.lbl_bias = _label()
        gl.addWidget(self.lbl_bias)
        gl.addWidget(hline())
        lists = QHBoxLayout()
        self.lbl_do = _label()
        self.lbl_dont = _label()
        self.lbl_do.setAlignment(Qt.AlignTop)
        self.lbl_dont.setAlignment(Qt.AlignTop)
        lists.addWidget(self.lbl_do, 1)
        lists.addWidget(self.lbl_dont, 1)
        gl.addLayout(lists)
        gl.addWidget(hline())
        self.lbl_sectors = _label()
        gl.addWidget(self.lbl_sectors)
        gl.addWidget(hline())
        self.lbl_mantra = _label()
        self.lbl_mantra.setTextInteractionFlags(Qt.TextSelectableByMouse)
        gl.addWidget(self.lbl_mantra)
        mrow = QHBoxLayout()
        self.chk_gayatri = QCheckBox("Show Gayatri")
        self.chk_gayatri.toggled.connect(lambda _: self._render_guidance(force=True))
        self.btn_chant = QPushButton("🕉 Chant timer")
        self.btn_chant.setObjectName("Primary")
        self.btn_chant.clicked.connect(self._open_chant)
        mrow.addWidget(self.chk_gayatri)
        mrow.addStretch()
        mrow.addWidget(self.btn_chant)
        gl.addLayout(mrow)
        gl.addStretch()
        top.addWidget(gcard, 6)

        # --- next 3
        root.addWidget(_label("NEXT HORAS", "Muted"))
        nrow = QHBoxLayout()
        self.next_cards = [MiniHoraCard() for _ in range(3)]
        for c in self.next_cards:
            nrow.addWidget(c)
        root.addLayout(nrow)

        # --- harmony
        self.harm_panel = Panel()
        hl = QGridLayout(self.harm_panel)
        self.lbl_h_score = _label("", "Big")
        self.lbl_h_band = _label()
        self.lbl_h_rel = _label()
        self.lbl_h_break = _label("", "Muted")
        hl.addWidget(_label("HORA–DASHA HARMONY", "Muted"), 0, 0)
        hl.addWidget(self.lbl_h_score, 1, 0)
        hl.addWidget(self.lbl_h_band, 2, 0)
        hl.addWidget(self.lbl_h_rel, 0, 1, 3, 1)
        hl.addWidget(self.lbl_h_break, 3, 0, 1, 2)
        hl.setColumnStretch(1, 1)
        root.addWidget(self.harm_panel)
        root.addStretch()

        state.guidance_changed.connect(lambda: self._render_guidance(force=True))
        state.profile_changed.connect(lambda: setattr(self, "_harm_key", None))
        self._harm_key = None
        self._hora: Hora | None = None

    def _open_chant(self) -> None:
        if self._hora:
            open_chant(self.state.guidance[self._hora.lord], self)

    def refresh(self, now: datetime) -> None:
        st = self.state
        h = st.hora_now(now)
        self._hora = h
        left = (h.end - now).total_seconds()
        frac = left / h.duration.total_seconds()
        self.ring.set_state(h.lord, frac, fmt_td(left))
        self.lbl_name.setText(f"{h.lord.symbol}  {h.lord.value} Hora  ·  {h.lord.sanskrit}")
        self.lbl_name.setStyleSheet(f"color:{h.lord.color};")
        self.lbl_time.setText(f"{h.start.strftime(st.time_fmt)}  →  {h.end.strftime(st.time_fmt)}")
        self.lbl_meta.setText(f"Hora {h.index} of 24 · {'Day' if h.is_day else 'Night'} · "
                              f"{h.duration.total_seconds() / 60:.1f} min")
        self._render_guidance()
        nxt = horas_from(now, st.location, 4)[1:]
        for card, hh in zip(self.next_cards, nxt):
            g = st.guidance[hh.lord]
            card.set_hora(hh, g.tone.entries.capitalize(), TONE_COLORS[g.tone.entries],
                          st.short_fmt, fmt_td((hh.start - now).total_seconds()))
        self._render_harmony(h, now)
        self.scroll.fit()

    def _render_guidance(self, force: bool = False) -> None:
        h = self._hora
        if not h or (not force and self._shown_lord == h.lord):
            return
        self._shown_lord = h.lord
        g = self.state.guidance[h.lord]
        self.lbl_g_title.setText(f"{h.lord.symbol} {h.lord.value} – guidance")
        nat_col = "#30D158" if g.nature == "benefic" else "#FF453A"
        self.lbl_nature.setText(g.nature.capitalize())
        self.lbl_nature.setStyleSheet(f"background:{nat_col};")
        self.lbl_nature.setToolTip(g.nature_note)
        self.lbl_tone.setText(f"{g.tone.entries.capitalize()} for entries")
        self.lbl_tone.setStyleSheet(f"background:{TONE_COLORS[g.tone.entries]};")
        self.lbl_bias.setText(f"<b>Market bias:</b> {g.tone.bias}<br><i>{g.tone.note}</i>"
                              f"<br><span style='color:#8B93A7'>{g.nature_note} · traditional note only</span>")
        self.lbl_do.setText("<b style='color:#30D158'>✔ Favourable</b><br>" + "<br>".join(f"• {x}" for x in g.do))
        self.lbl_dont.setText("<b style='color:#FF453A'>✘ Avoid</b><br>" + "<br>".join(f"• {x}" for x in g.dont))
        chips = " ".join(
            f"<span style='background:{h.lord.color};color:#000;border-radius:6px'>&nbsp;{s}&nbsp;</span>"
            for s in g.sectors)
        self.lbl_sectors.setText(f"<b>Sector focus:</b>&nbsp; {chips}")
        m = g.mantra
        if self.chk_gayatri.isChecked() and m.gayatri_devanagari:
            dev, tr, kind = m.gayatri_devanagari, m.gayatri_transliteration, "Gayatri"
        else:
            dev, tr, kind = m.devanagari, m.transliteration, m.type
        self.lbl_mantra.setText(
            f"<b>{kind} mantra</b> (suggested {m.count}×; options {', '.join(map(str, m.count_options))})<br>"
            f"<span style='font-size:15pt;color:{h.lord.color}'>{dev}</span><br><i>{tr}</i>")

    def _render_harmony(self, h: Hora, now: datetime) -> None:
        st = self.state
        key = (h.lord, h.start, id(st.chart))
        if key == self._harm_key:
            return
        self._harm_key = key
        harm = st.harmony(h.lord, now)
        if not harm:
            self.lbl_h_score.setText("—")
            self.lbl_h_score.setStyleSheet("")
            if st.profile_status is ProfileStatus.ERROR:
                self.lbl_h_band.setText("Your birth profile could not be computed – check it in the "
                                        "<b>Dasha</b> tab.")
            else:
                self.lbl_h_band.setText("Add your birth details in the <b>Dasha</b> tab to see "
                                        "your personal Hora–Dasha Harmony.")
            self.lbl_h_rel.setText(st.profile_error)
            self.lbl_h_break.setText("")
            return
        col = harm.band.color
        self.lbl_h_score.setText(f"{harm.score}<span style='font-size:12pt'>/100</span>")
        self.lbl_h_score.setStyleSheet(f"color:{col};")
        self.lbl_h_band.setText(str(harm.band))
        rows = "".join(
            f"<tr><td>{r.level}</td><td><b>{r.lord.symbol} {r.lord.value}</b></td>"
            f"<td style='color:{RELATION_COLOR[r.relation]}'><b>{r.relation.value}</b> ({r.note})</td></tr>"
            for r in harm.relations)
        self.lbl_h_rel.setText(f"<table cellpadding='4'>{rows}</table>")
        self.lbl_h_break.setText("<br>".join(
            f"• {c.label}: <b>{c.points:.1f}/{c.max_points}</b> – {c.detail}" for c in harm.components))
