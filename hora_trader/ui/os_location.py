"""OS location service via Qt Positioning (Windows Location, CoreLocation, GeoClue)."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QObject, QTimer


def request_os_location(parent: QObject, callback: Callable[[tuple[float, float] | None], None],
                        timeout_ms: int = 15000) -> None:
    """Ask the platform location service for one fix; ``callback(None)`` on failure."""
    try:
        from PySide6.QtPositioning import QGeoPositionInfoSource
    except ImportError:
        callback(None)
        return
    src = QGeoPositionInfoSource.createDefaultSource(parent)
    if src is None:
        callback(None)
        return
    finished = {"done": False}

    def finish(val) -> None:
        if finished["done"]:
            return
        finished["done"] = True
        src.stopUpdates()
        src.deleteLater()
        callback(val)

    def on_update(info) -> None:
        c = info.coordinate()
        finish((c.latitude(), c.longitude()) if c.isValid() else None)

    src.positionUpdated.connect(on_update)
    src.errorOccurred.connect(lambda _err: finish(None))
    QTimer.singleShot(timeout_ms + 500, lambda: finish(None))
    src.requestUpdate(timeout_ms)
