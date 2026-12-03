"""Dark theme palette and stylesheet."""

from __future__ import annotations

from PySide6.QtGui import QColor, QFont, QPalette
from PySide6.QtWidgets import QApplication

BG = "#0F1115"
PANEL = "#171A21"
PANEL_2 = "#1E222B"
BORDER = "#2A2F3A"
TEXT = "#E6E8EE"
MUTED = "#8B93A7"
ACCENT = "#F5A623"
TONE_COLORS = {"supportive": "#30D158", "neutral": "#FF9F0A", "cautious": "#FF453A"}

STYLESHEET = f"""
QWidget {{ background: {BG}; color: {TEXT}; font-size: 10pt; }}
QMainWindow, QDialog {{ background: {BG}; }}
QFrame#Panel, QGroupBox {{ background: {PANEL}; border: 1px solid {BORDER}; border-radius: 10px; }}
QGroupBox {{ margin-top: 14px; padding: 10px 8px 8px 8px; font-weight: 600; }}
QGroupBox::title {{ subcontrol-origin: margin; left: 12px; padding: 0 4px; color: {ACCENT}; }}
QFrame#Panel QLabel, QGroupBox QLabel, QFrame#Panel QWidget#Transparent {{ background: transparent; }}
QLabel#Muted {{ color: {MUTED}; }}
QLabel#Title {{ font-size: 15pt; font-weight: 700; }}
QLabel#Big {{ font-size: 26pt; font-weight: 800; }}
QLabel#Disclaimer {{ background: #2A1A12; color: #FFB86B; border: 1px solid #5A3A1E;
                    border-radius: 6px; padding: 6px 10px; font-weight: 600; }}
QLabel#Pill {{ border-radius: 9px; padding: 2px 10px; font-weight: 700; color: #000; }}
QTabWidget::pane {{ border: 1px solid {BORDER}; border-radius: 8px; top: -1px; background: {BG}; }}
QTabBar::tab {{ background: {PANEL}; color: {MUTED}; padding: 8px 20px; border: 1px solid {BORDER};
               border-bottom: none; border-top-left-radius: 8px; border-top-right-radius: 8px; margin-right: 2px; }}
QTabBar::tab:selected {{ background: {PANEL_2}; color: {TEXT}; border-bottom: 2px solid {ACCENT}; }}
QPushButton {{ background: {PANEL_2}; border: 1px solid {BORDER}; border-radius: 6px; padding: 6px 14px; }}
QPushButton:hover {{ border-color: {ACCENT}; }}
QPushButton#Primary {{ background: {ACCENT}; color: #111; font-weight: 700; border: none; }}
QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox, QDateEdit, QTimeEdit, QPlainTextEdit, QTextEdit {{
    background: {PANEL_2}; border: 1px solid {BORDER}; border-radius: 6px; padding: 4px 6px;
    selection-background-color: {ACCENT}; selection-color: #000; }}
QTableWidget, QTreeWidget, QListWidget {{ background: {PANEL}; alternate-background-color: {PANEL_2};
    gridline-color: {BORDER}; border: 1px solid {BORDER}; border-radius: 6px; }}
QHeaderView::section {{ background: {PANEL_2}; color: {MUTED}; border: none; padding: 6px; font-weight: 600; }}
QProgressBar {{ background: {PANEL_2}; border: 1px solid {BORDER}; border-radius: 5px; text-align: center; height: 12px; }}
QProgressBar::chunk {{ background: {ACCENT}; border-radius: 5px; }}
QScrollArea {{ border: none; }}
QToolTip {{ background: {PANEL_2}; color: {TEXT}; border: 1px solid {ACCENT}; padding: 6px; }}
QCheckBox {{ background: transparent; spacing: 8px; }}
QCheckBox::indicator {{ width: 15px; height: 15px; border: 1px solid {MUTED}; border-radius: 4px; background: {PANEL_2}; }}
QCheckBox::indicator:checked {{ background: {ACCENT}; border-color: {ACCENT}; }}
"""


def apply_theme(app: QApplication) -> None:
    """Apply Fusion + dark palette + stylesheet, with Devanagari-capable fonts."""
    app.setStyle("Fusion")
    pal = QPalette()
    for role, col in (
        (QPalette.Window, BG), (QPalette.WindowText, TEXT), (QPalette.Base, PANEL),
        (QPalette.AlternateBase, PANEL_2), (QPalette.Text, TEXT), (QPalette.Button, PANEL_2),
        (QPalette.ButtonText, TEXT), (QPalette.Highlight, ACCENT), (QPalette.HighlightedText, "#000000"),
        (QPalette.ToolTipBase, PANEL_2), (QPalette.ToolTipText, TEXT),
    ):
        pal.setColor(role, QColor(col))
    app.setPalette(pal)
    f = QFont()
    f.setFamilies(["Segoe UI", "Nirmala UI", "Noto Sans", "Noto Sans Devanagari",
                   "Segoe UI Symbol", "DejaVu Sans"])
    f.setPointSize(10)
    app.setFont(f)
    app.setStyleSheet(STYLESHEET)


def symbol_font(size: int) -> QFont:
    f = QFont()
    f.setFamilies(["Segoe UI Symbol", "Noto Sans Symbols", "DejaVu Sans", "Segoe UI"])
    f.setPointSize(size)
    return f
