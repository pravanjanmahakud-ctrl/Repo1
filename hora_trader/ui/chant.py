"""Chant (japa) counter dialog: a thin view over :class:`~hora_trader.japa.JapaSession`."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtWidgets import (
    QApplication, QComboBox, QDialog, QDoubleSpinBox, QHBoxLayout, QLabel,
    QProgressBar, QPushButton, QVBoxLayout,
)

from ..data.guidance import PlanetGuidance
from ..japa import JapaEvent, JapaSession, JapaState

AUTO_LABEL = {JapaState.AUTO: "Pause auto"}
STATUS = {
    JapaState.READY: "Press Space or “Count +1” for each repetition, or start auto-pace.",
    JapaState.COUNTING: "Counting…",
    JapaState.AUTO: "Auto-pace running.",
    JapaState.COMPLETE: "Complete. 🙏  Raise the target to continue, or reset.",
}


class ChantDialog(QDialog):
    """Mala counter: press Space / click to count, or let the timer pace you."""

    def __init__(self, g: PlanetGuidance, parent=None) -> None:
        super().__init__(parent)
        self.g = g
        self.setWindowTitle(f"{g.planet.value} mantra – chant timer")
        self.setMinimumWidth(460)
        self.session = JapaSession(g.mantra.count)
        lay = QVBoxLayout(self)
        dev = QLabel(g.mantra.devanagari)
        dev.setAlignment(Qt.AlignCenter)
        dev.setWordWrap(True)
        dev.setStyleSheet(f"font-size:18pt; color:{g.planet.color};")
        tr = QLabel(g.mantra.transliteration)
        tr.setAlignment(Qt.AlignCenter)
        tr.setWordWrap(True)
        tr.setObjectName("Muted")
        lay.addWidget(dev)
        lay.addWidget(tr)

        row = QHBoxLayout()
        row.addWidget(QLabel("Target:"))
        self.target = QComboBox()
        opts = sorted(set(g.mantra.count_options) | {g.mantra.count})
        for o in opts:
            self.target.addItem(str(o), o)
        self.target.setCurrentIndex(opts.index(g.mantra.count))
        self.target.currentIndexChanged.connect(
            lambda _i: (self.session.set_target(int(self.target.currentData())), self._render()))
        row.addWidget(self.target)
        row.addSpacing(16)
        row.addWidget(QLabel("Auto pace (s):"))
        self.pace = QDoubleSpinBox()
        self.pace.setRange(1.0, 30.0)
        self.pace.setValue(4.0)
        self.pace.setSingleStep(0.5)
        self.pace.valueChanged.connect(lambda v: self.timer.setInterval(int(v * 1000)))
        row.addWidget(self.pace)
        row.addStretch()
        lay.addLayout(row)

        self.counter = QLabel("0")
        self.counter.setAlignment(Qt.AlignCenter)
        self.counter.setObjectName("Big")
        lay.addWidget(self.counter)
        self.bar = QProgressBar()
        lay.addWidget(self.bar)
        self.status = QLabel()
        self.status.setAlignment(Qt.AlignCenter)
        self.status.setObjectName("Muted")
        lay.addWidget(self.status)

        btns = QHBoxLayout()
        self.btn_count = QPushButton("Count +1  (Space)")
        self.btn_count.setObjectName("Primary")
        self.btn_count.clicked.connect(self.increment)
        self.btn_auto = QPushButton("Start auto")
        self.btn_auto.clicked.connect(self._toggle_auto)
        self.btn_audio = QPushButton("▶ Play audio")
        self.btn_audio.clicked.connect(self._play)
        self.btn_audio.setEnabled(bool(g.mantra.audio_file) and Path(g.mantra.audio_file).exists())
        if not self.btn_audio.isEnabled():
            self.btn_audio.setToolTip("Set \"audio_file\" for this planet in the guidance JSON "
                                      "(Settings ▸ Open guidance JSON) to enable playback.")
        reset = QPushButton("Reset")
        reset.clicked.connect(self.reset)
        for b in (self.btn_count, self.btn_auto, self.btn_audio, reset):
            btns.addWidget(b)
        lay.addLayout(btns)

        self.timer = QTimer(self)
        self.timer.setInterval(int(self.pace.value() * 1000))
        self.timer.timeout.connect(self.increment)
        self._player = None
        self.session.machine.subscribe(self._on_transition)
        self._render()

    # Compatibility: older code/tests read ``dialog.count``.
    @property
    def count(self) -> int:
        return self.session.count

    def keyPressEvent(self, e) -> None:  # noqa: N802
        if e.key() == Qt.Key_Space:
            self.increment()
        else:
            super().keyPressEvent(e)

    def increment(self) -> None:
        self.session.tap()
        self._render()

    def reset(self) -> None:
        self.session.reset()
        self._render()

    def _toggle_auto(self) -> None:
        if self.session.state is JapaState.AUTO:
            self.session.stop_auto()
        else:
            self.session.start_auto()
        self._render()

    def _on_transition(self, _prev: JapaState, event: JapaEvent, new: JapaState) -> None:
        # The timer runs exactly while the machine is in AUTO.
        if new is JapaState.AUTO:
            if not self.timer.isActive():
                self.timer.start()
        else:
            self.timer.stop()
        if event is JapaEvent.FINISH:
            QApplication.beep()

    def _render(self) -> None:
        s = self.session
        st = s.state
        self.counter.setText(f"{s.count} / {s.target}")
        self.counter.setStyleSheet("color:#30D158;" if st is JapaState.COMPLETE else "")
        self.bar.setMaximum(s.target)
        self.bar.setValue(min(s.count, s.target))
        self.status.setText(STATUS[st])
        self.btn_auto.setText(AUTO_LABEL.get(st, "Start auto"))
        self.btn_auto.setEnabled(st is not JapaState.COMPLETE)
        self.btn_count.setEnabled(st is not JapaState.COMPLETE)

    def _play(self) -> None:
        try:
            from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
        except ImportError:
            self.btn_audio.setEnabled(False)
            return
        if self._player is None:
            self._player = QMediaPlayer(self)
            self._audio = QAudioOutput(self)
            self._player.setAudioOutput(self._audio)
        self._player.setSource(QUrl.fromLocalFile(self.g.mantra.audio_file))
        self._player.play()

    def closeEvent(self, e) -> None:  # noqa: N802
        if self.session.state is JapaState.AUTO:
            self.session.stop_auto()
        self.timer.stop()
        if self._player:
            self._player.stop()
        super().closeEvent(e)


def open_chant(g: PlanetGuidance, parent=None) -> None:
    ChantDialog(g, parent).exec()
