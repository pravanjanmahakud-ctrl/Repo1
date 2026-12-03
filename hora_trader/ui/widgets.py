"""Custom-painted widgets: countdown ring, day timeline, market timeline."""

from __future__ import annotations

from datetime import datetime

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QIcon, QMouseEvent, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QFrame, QLabel, QScrollArea, QSizePolicy, QToolTip, QVBoxLayout, QWidget

from ..astro.hora import Hora, VedicDay
from ..astro.planets import Planet
from ..market.planner import RATING_COLORS, MarketPlan
from .theme import BORDER, MUTED, PANEL_2, TEXT, symbol_font


def fmt_td(seconds: float) -> str:
    s = max(0, int(seconds))
    h, rem = divmod(s, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


def planet_icon(planet: Planet, size: int = 64) -> QIcon:
    """Round icon with the planet glyph (used for window/tray icons)."""
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setBrush(QColor("#171A21"))
    p.setPen(QPen(QColor(planet.color), size * 0.07))
    p.drawEllipse(QRectF(size * 0.05, size * 0.05, size * 0.9, size * 0.9))
    f = symbol_font(10)
    f.setPixelSize(int(size * 0.58))
    p.setFont(f)
    p.setPen(QColor(planet.color))
    p.drawText(QRectF(0, 0, size, size), Qt.AlignCenter, planet.symbol)
    p.end()
    return QIcon(pm)


class Panel(QFrame):
    """Rounded card container."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("Panel")


class CountdownRing(QWidget):
    """Large ring showing the remaining fraction of the current hora."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.planet: Planet = Planet.SUN
        self.fraction_left = 1.0
        self.countdown = "--:--"
        self.setMinimumSize(220, 220)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

    def sizeHint(self) -> QSize:
        return QSize(260, 260)

    def set_state(self, planet: Planet, fraction_left: float, countdown: str) -> None:
        self.planet, self.fraction_left, self.countdown = planet, fraction_left, countdown
        self.update()

    def paintEvent(self, _e) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        side = min(self.width(), self.height()) - 20
        r = QRectF((self.width() - side) / 2, (self.height() - side) / 2, side, side)
        w = max(10.0, side * 0.07)
        p.setPen(QPen(QColor(PANEL_2), w, Qt.SolidLine, Qt.RoundCap))
        p.drawArc(r, 0, 360 * 16)
        col = QColor(self.planet.color)
        p.setPen(QPen(col, w, Qt.SolidLine, Qt.RoundCap))
        p.drawArc(r, 90 * 16, int(-360 * 16 * max(0.0, min(1.0, self.fraction_left))))
        f = symbol_font(10)
        f.setPixelSize(int(side * 0.36))
        p.setFont(f)
        p.setPen(col)
        p.drawText(QRectF(r.x(), r.y() + side * 0.10, side, side * 0.5), Qt.AlignCenter, self.planet.symbol)
        f2 = QFont(self.font())
        f2.setPixelSize(int(side * 0.12))
        f2.setBold(True)
        p.setFont(f2)
        p.setPen(QColor(TEXT))
        p.drawText(QRectF(r.x(), r.y() + side * 0.58, side, side * 0.16), Qt.AlignCenter, self.countdown)
        f3 = QFont(self.font())
        f3.setPixelSize(int(side * 0.055))
        p.setFont(f3)
        p.setPen(QColor(MUTED))
        p.drawText(QRectF(r.x(), r.y() + side * 0.73, side, side * 0.1), Qt.AlignCenter, "remaining")
        p.end()


class DayTimeline(QWidget):
    """Sunrise-to-sunrise bar with 24 hora segments, market bracket and now line."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.day: VedicDay | None = None
        self.plan: MarketPlan | None = None
        self.now: datetime | None = None
        self.time_fmt = "%H:%M"
        self.setMinimumHeight(64)
        self.setMouseTracking(True)

    def set_data(self, day: VedicDay, plan: MarketPlan | None, now: datetime, time_fmt: str) -> None:
        self.day, self.plan, self.now, self.time_fmt = day, plan, now, time_fmt
        self.update()

    def _x(self, dt: datetime, x0: float, width: float) -> float:
        assert self.day is not None
        total = (self.day.next_sunrise - self.day.sunrise).total_seconds()
        return x0 + width * (dt - self.day.sunrise).total_seconds() / total

    def paintEvent(self, _e) -> None:  # noqa: N802
        if not self.day:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        x0, w = 8.0, self.width() - 16.0
        top, bar_h = 20.0, self.height() - 38.0
        f = QFont(self.font())
        f.setPixelSize(11)
        for h in self.day.horas:
            a, b = self._x(h.start, x0, w), self._x(h.end, x0, w)
            col = QColor(h.lord.color)
            if not h.is_day:
                col = col.darker(210)
            else:
                col.setAlpha(210)
            p.fillRect(QRectF(a, top, b - a - 1, bar_h), col)
            if b - a > 14:
                sf = symbol_font(10)
                sf.setPixelSize(int(min(bar_h * 0.6, (b - a) * 0.8)))
                p.setFont(sf)
                p.setPen(QColor("#000") if h.is_day else QColor(TEXT))
                p.drawText(QRectF(a, top, b - a, bar_h), Qt.AlignCenter, h.lord.symbol)
        # market bracket
        if self.plan and self.day.sunrise <= self.plan.open < self.day.next_sunrise:
            a, b = self._x(self.plan.open, x0, w), self._x(self.plan.close, x0, w)
            p.setPen(QPen(QColor("#FFFFFF"), 2))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(QRectF(a, top - 4, b - a, bar_h + 8), 4, 4)
            p.setFont(f)
            p.drawText(QRectF(a, 0, b - a, 16), Qt.AlignCenter, "NSE/BSE market hours")
        # labels
        p.setFont(f)
        p.setPen(QColor(MUTED))
        p.drawText(QRectF(x0, top + bar_h + 2, 160, 16), Qt.AlignLeft,
                   f"☀ {self.day.sunrise.strftime(self.time_fmt)}")
        sx = self._x(self.day.sunset, x0, w)
        p.drawText(QRectF(sx - 80, top + bar_h + 2, 160, 16), Qt.AlignCenter,
                   f"☾ {self.day.sunset.strftime(self.time_fmt)}")
        p.drawText(QRectF(x0 + w - 160, top + bar_h + 2, 160, 16), Qt.AlignRight,
                   f"☀ {self.day.next_sunrise.strftime(self.time_fmt)}")
        if self.now and self.day.sunrise <= self.now < self.day.next_sunrise:
            nx = self._x(self.now, x0, w)
            p.setPen(QPen(QColor("#FF453A"), 3))
            p.drawLine(QPointF(nx, top - 6), QPointF(nx, top + bar_h + 6))
            path = QPainterPath()
            path.moveTo(nx - 6, top - 12)
            path.lineTo(nx + 6, top - 12)
            path.lineTo(nx, top - 4)
            path.closeSubpath()
            p.fillPath(path, QColor("#FF453A"))
        p.end()

    def mouseMoveEvent(self, e: QMouseEvent) -> None:  # noqa: N802
        if not self.day:
            return
        x0, w = 8.0, self.width() - 16.0
        for h in self.day.horas:
            if self._x(h.start, x0, w) <= e.position().x() < self._x(h.end, x0, w):
                QToolTip.showText(
                    e.globalPosition().toPoint(),
                    f"Hora {h.index}: {h.lord.symbol} {h.lord.value}\n"
                    f"{h.start.strftime(self.time_fmt)} – {h.end.strftime(self.time_fmt)} "
                    f"({h.duration.total_seconds() / 60:.1f} min, {'day' if h.is_day else 'night'})",
                    self)
                return


class MarketTimeline(QWidget):
    """Colour-coded (green/amber/red) bar for market hours."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.plan: MarketPlan | None = None
        self.now: datetime | None = None
        self.time_fmt = "%H:%M"
        self.setMinimumHeight(78)
        self.setMouseTracking(True)

    def set_data(self, plan: MarketPlan, now: datetime, time_fmt: str) -> None:
        self.plan, self.now, self.time_fmt = plan, now, time_fmt
        self.update()

    def _x(self, dt: datetime, x0: float, w: float) -> float:
        assert self.plan
        tot = (self.plan.close - self.plan.open).total_seconds()
        return x0 + w * (dt - self.plan.open).total_seconds() / tot

    def paintEvent(self, _e) -> None:  # noqa: N802
        if not self.plan or not self.plan.windows:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        x0, w, top, bh = 8.0, self.width() - 16.0, 6.0, self.height() - 30.0
        f = QFont(self.font())
        f.setPixelSize(11)
        for win in self.plan.windows:
            a, b = self._x(win.start, x0, w), self._x(win.end, x0, w)
            col = QColor(RATING_COLORS[win.rating])
            p.setPen(Qt.NoPen)
            p.setBrush(col)
            p.drawRoundedRect(QRectF(a + 1, top, b - a - 2, bh), 5, 5)
            p.setPen(QColor("#000"))
            if b - a > 60:
                sf = QFont(f)
                sf.setBold(True)
                sf.setPixelSize(12)
                p.setFont(sf)
                p.drawText(QRectF(a, top, b - a, bh), Qt.AlignCenter,
                           f"{win.hora.lord.symbol} {win.hora.lord.value}\n{win.score}")
            elif b - a > 18:
                p.setFont(symbol_font(11))
                p.drawText(QRectF(a, top, b - a, bh), Qt.AlignCenter, win.hora.lord.symbol)
            p.setFont(f)
            p.setPen(QColor(MUTED))
            p.drawText(QRectF(a - 30, top + bh + 2, 60, 16), Qt.AlignCenter, win.start.strftime(self.time_fmt))
        p.drawText(QRectF(x0 + w - 60, top + bh + 2, 60, 16), Qt.AlignRight,
                   self.plan.close.strftime(self.time_fmt))
        if self.now and self.plan.open <= self.now < self.plan.close:
            nx = self._x(self.now, x0, w)
            p.setPen(QPen(QColor("#FFFFFF"), 3))
            p.drawLine(QPointF(nx, top - 4), QPointF(nx, top + bh + 4))
        p.end()

    def mouseMoveEvent(self, e: QMouseEvent) -> None:  # noqa: N802
        if not self.plan:
            return
        x0, w = 8.0, self.width() - 16.0
        for win in self.plan.windows:
            if self._x(win.start, x0, w) <= e.position().x() < self._x(win.end, x0, w):
                QToolTip.showText(e.globalPosition().toPoint(),
                                  f"{win.start.strftime(self.time_fmt)}–{win.end.strftime(self.time_fmt)}  "
                                  f"{win.rating.upper()} ({win.score})\n{win.reason}", self)
                return


class MiniHoraCard(Panel):
    """Compact card for an upcoming hora."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 10, 12, 10)
        self.sym = QLabel()
        self.sym.setFont(symbol_font(26))
        self.sym.setAlignment(Qt.AlignCenter)
        self.name = QLabel()
        self.name.setAlignment(Qt.AlignCenter)
        self.name.setStyleSheet("font-weight:700; font-size:11pt;")
        self.time = QLabel()
        self.time.setAlignment(Qt.AlignCenter)
        self.time.setObjectName("Muted")
        self.tone = QLabel()
        self.tone.setAlignment(Qt.AlignCenter)
        for wdg in (self.sym, self.name, self.time, self.tone):
            lay.addWidget(wdg)

    def set_hora(self, h: Hora, tone: str, tone_color: str, fmt: str, starts_in: str) -> None:
        self.sym.setText(h.lord.symbol)
        self.sym.setStyleSheet(f"color:{h.lord.color}; font-size:28pt;")
        self.name.setText(f"{h.lord.value}  ·  #{h.index}")
        self.time.setText(f"{h.start.strftime(fmt)} – {h.end.strftime(fmt)}\nstarts in {starts_in}")
        self.tone.setText(tone)
        self.tone.setStyleSheet(f"color:{tone_color}; font-weight:700;")
        self.setStyleSheet(f"QFrame#Panel {{ border-top: 3px solid {h.lord.color}; }}")


def hline() -> QFrame:
    f = QFrame()
    f.setFrameShape(QFrame.HLine)
    f.setStyleSheet(f"color:{BORDER};")
    return f


class FitScrollArea(QScrollArea):
    """Scroll area that never clips word-wrapped labels.

    ``QScrollArea`` with ``widgetResizable`` sizes its body from minimum size
    hints, which ignore height-for-width; long wrapped text gets clipped. We
    pin every wrapped label's minimum height to the height it needs at its
    current width, so the body grows and the area scrolls instead.
    """

    def __init__(self, body: QWidget) -> None:
        super().__init__()
        self.setWidgetResizable(True)
        self.setWidget(body)

    def fit(self) -> None:
        body = self.widget()
        if body is None:
            return
        for lbl in body.findChildren(QLabel):
            if lbl.wordWrap() and lbl.isVisible() and lbl.width() > 0:
                h = lbl.heightForWidth(lbl.width())
                if h > 0 and lbl.minimumHeight() != h:
                    lbl.setMinimumHeight(h)

    def resizeEvent(self, e) -> None:  # noqa: N802
        super().resizeEvent(e)
        self.fit()
