"""'Sectors' tab: edit the traditional sector focus per planet."""

from __future__ import annotations

from datetime import datetime

from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QHBoxLayout, QHeaderView, QLabel, QMessageBox, QPushButton, QTableWidget,
    QTableWidgetItem, QVBoxLayout, QWidget,
)

from ..astro.planets import HORA_PLANETS, Planet
from ..data.guidance import save_sectors
from .state import AppState
from .widgets import Panel

ROWS: tuple[Planet, ...] = HORA_PLANETS + (Planet.RAHU, Planet.KETU)


class SectorsTab(QWidget):
    def __init__(self, state: AppState) -> None:
        super().__init__()
        self.state = state
        root = QVBoxLayout(self)
        info = QLabel("Double-click a cell to edit the comma-separated sectors, then <b>Save</b>. "
                      "Rahu/Ketu sectors are used only when they run as your Dasha lords. "
                      "Rows are tagged with the current hora lord (⏱) and your Dasha lords (MD/AD/PD).")
        info.setWordWrap(True)
        root.addWidget(info)
        self.focus = QLabel()
        self.focus.setWordWrap(True)
        fp = Panel()
        QVBoxLayout(fp).addWidget(self.focus)
        root.addWidget(fp)
        self.table = QTableWidget(len(ROWS), 4)
        self.table.setHorizontalHeaderLabels(["Planet", "Now", "Sectors (comma-separated)", "Tone"])
        self.table.verticalHeader().setVisible(False)
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(2, QHeaderView.Stretch)
        root.addWidget(self.table, 1)
        row = QHBoxLayout()
        row.addStretch()
        save = QPushButton("Save sectors")
        save.setObjectName("Primary")
        save.clicked.connect(self._save)
        revert = QPushButton("Revert")
        revert.clicked.connect(self._load)
        row.addWidget(revert)
        row.addWidget(save)
        root.addLayout(row)
        self._tag_key = None
        self._load()
        state.guidance_changed.connect(self._load)
        state.profile_changed.connect(lambda: setattr(self, "_tag_key", None))

    def _load(self) -> None:
        self.table.blockSignals(True)
        for r, p in enumerate(ROWS):
            it = QTableWidgetItem(f"{p.symbol} {p.value}")
            it.setForeground(QColor(p.color))
            it.setFlags(it.flags() & ~it.flags().ItemIsEditable)
            self.table.setItem(r, 0, it)
            tag = QTableWidgetItem("")
            tag.setFlags(tag.flags() & ~tag.flags().ItemIsEditable)
            self.table.setItem(r, 1, tag)
            self.table.setItem(r, 2, QTableWidgetItem(", ".join(self.state.sectors_of(p))))
            tone = self.state.guidance[p].tone.entries if p in self.state.guidance else "— (not a hora lord)"
            t = QTableWidgetItem(tone)
            t.setFlags(t.flags() & ~t.flags().ItemIsEditable)
            self.table.setItem(r, 3, t)
        self.table.blockSignals(False)
        self._tag_key = None

    def _save(self) -> None:
        data: dict[Planet, list[str]] = {}
        for r, p in enumerate(ROWS):
            txt = self.table.item(r, 2).text()
            data[p] = [s.strip() for s in txt.split(",") if s.strip()]
        try:
            save_sectors(data)
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, "Sectors", f"Could not save: {exc}")
            return
        self.state.reload_guidance()
        QMessageBox.information(self, "Sectors", "Sector focus saved.")

    def refresh(self, now: datetime) -> None:
        st = self.state
        h = st.hora_now(now)
        ds = st.dasha(now)
        key = (h.lord, ds.lords if ds else None)
        if key == self._tag_key:
            return
        self._tag_key = key
        tags: dict[Planet, list[str]] = {p: [] for p in ROWS}
        tags[h.lord].append("⏱ Hora")
        if ds:
            for lvl, lord in zip(("MD", "AD", "PD"), ds.lords):
                tags[lord].append(lvl)
        for r, p in enumerate(ROWS):
            it = self.table.item(r, 1)
            it.setText(" ".join(tags[p]))
            for c in range(4):
                cell = self.table.item(r, c)
                if cell:
                    cell.setBackground(QColor(60, 50, 20) if tags[p] else QColor(0, 0, 0, 0))
        hs = st.sectors_of(h.lord)
        txt = f"<b>Now ({h.lord.symbol} {h.lord.value} hora):</b> {', '.join(hs)}"
        if ds:
            dsec = {s for lord in ds.lords for s in st.sectors_of(lord)}
            common = [s for s in hs if s in dsec]
            txt += ("<br><b>Dasha-lord sectors:</b> "
                    + " · ".join(f"{l.value}: {', '.join(st.sectors_of(l))}" for l in dict.fromkeys(ds.lords)))
            txt += ("<br><b style='color:#30D158'>Overlap (hora ∩ dasha):</b> " + (", ".join(common) or "none"))
        self.focus.setText(txt)
