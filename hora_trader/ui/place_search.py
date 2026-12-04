"""Reusable city search widget (offline list first, then OpenStreetMap).

A thin view over :class:`~hora_trader.location.search.CitySearchSession`;
results from an older query never overwrite a newer one.
"""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QComboBox, QHBoxLayout, QLineEdit, QPushButton, QWidget

from ..location.geo import CityResult, search_cities, search_offline
from ..location.search import CitySearchSession, SearchState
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
        self.session = CitySearchSession()
        self.session.machine.subscribe(lambda _p, _e, _n: self._render())

    def search(self) -> None:
        q = self.edit.text().strip()
        if not q:
            return
        token = self.session.submit(q, search_offline(q))
        run_async(lambda: search_cities(q, online=True),
                  lambda res: self.session.complete(token, None if isinstance(res, Exception) else res))

    def _render(self) -> None:
        st = self.session.state
        items = self.session.results
        self.btn.setText("Searching…" if st is SearchState.SEARCHING else "Search")
        self.results.clear()
        for c in items:
            self.results.addItem(c.label())
        if st is SearchState.SEARCHING:
            self.results.addItem("Searching online…")
        elif st is SearchState.EMPTY:
            self.results.addItem("No results – try another spelling or enter coordinates")
        elif st is SearchState.RESULTS:
            self.results.showPopup()

    def _choose(self, idx: int) -> None:
        items: list[CityResult] = self.session.results
        if 0 <= idx < len(items):
            self.picked.emit(items[idx])
