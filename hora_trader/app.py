"""Application entry point."""

from __future__ import annotations

import sys


def main() -> int:
    """Start the Hora Trader desktop app."""
    from PySide6.QtWidgets import QApplication

    from . import APP_NAME
    from .ui.main_window import MainWindow
    from .ui.state import AppState
    from .ui.theme import apply_theme

    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setOrganizationName("HoraTrader")
    app.setQuitOnLastWindowClosed(False)
    apply_theme(app)
    win = MainWindow(AppState())
    win.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
