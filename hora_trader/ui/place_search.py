"""Reusable city search widget (offline list first, then OpenStreetMap)."""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QComboBox, QHBoxLayout, QLineEdit, QPushButton, QWidget

from ..location.geo import CityResult, search_cities, search_offline
from .state import run_async


class PlaceSearch(QWidget):
    """Type a city, press Search, choose from the results."""

    picked = Signal(object)  # CityResult

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.edit = QLineEdit()
        self.edit.setPlaceholderText("Search city (e.g. Bhubaneswar, Pune, London)…")
        self.edit.returnPressed.connect(self.search)
        self.btn = QPushButton("Search")
        self.btn.clicked.connect(self.search)
        self.results = QComboBox()
        self.results.setMinimumWidth(260)
        self.results.activated.connect(self._choose)
        lay.addWidget(self.edit, 2)
        lay.addWidget(self.btn)
        lay.addWidget(self.results, 3)
        self._items: list[CityResult] = []

    def search(self) -> None:
        q = self.edit.text().strip()
        if not q:
            return
        self._show(search_offline(q), searching=True)
        self.btn.setEnabled(False)
        run_async(lambda: search_cities(q, online=True), self._done)

    def _done(self, res) -> None:
        self.btn.setEnabled(True)
        if isinstance(res, Exception):
            res = search_offline(self.edit.text())
        self._show(res, searching=False)

    def _show(self, items: list[CityResult], searching: bool) -> None:
        self._items = list(items)
        self.results.clear()
        if not items:
            self.results.addItem("Searching online…" if searching else "No results")
            return
        for c in items:
            self.results.addItem(c.label())
        self.results.showPopup() if not searching else None

    def _choose(self, idx: int) -> None:
        if 0 <= idx < len(self._items):
            self.picked.emit(self._items[idx])
