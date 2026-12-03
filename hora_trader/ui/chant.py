"""Chant (japa) counter with optional auto-pacing and audio playback."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtWidgets import (
    QApplication, QComboBox, QDialog, QDoubleSpinBox, QHBoxLayout, QLabel,
    QProgressBar, QPushButton, QVBoxLayout,
)

from ..data.guidance import PlanetGuidance


class ChantDialog(QDialog):
    """Mala counter: press Space / click to count, or let the timer pace you."""

    def __init__(self, g: PlanetGuidance, parent=None) -> None:
        super().__init__(parent)
        self.g = g
        self.setWindowTitle(f"{g.planet.value} mantra – chant timer")
        self.setMinimumWidth(460)
        self.count = 0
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
        self.target.currentIndexChanged.connect(self._update)
        row.addWidget(self.target)
        row.addSpacing(16)
        row.addWidget(QLabel("Auto pace (s):"))
        self.pace = QDoubleSpinBox()
        self.pace.setRange(1.0, 30.0)
        self.pace.setValue(4.0)
        self.pace.setSingleStep(0.5)
        row.addWidget(self.pace)
        row.addStretch()
        lay.addLayout(row)

        self.counter = QLabel("0")
        self.counter.setAlignment(Qt.AlignCenter)
        self.counter.setObjectName("Big")
        lay.addWidget(self.counter)
        self.bar = QProgressBar()
        lay.addWidget(self.bar)

        btns = QHBoxLayout()
        self.btn_count = QPushButton("Count +1  (Space)")
        self.btn_count.setObjectName("Primary")
        self.btn_count.clicked.connect(self.increment)
        self.btn_auto = QPushButton("Start auto")
        self.btn_auto.setCheckable(True)
        self.btn_auto.toggled.connect(self._toggle_auto)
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
        self.timer.timeout.connect(self.increment)
        self._player = None
        self._update()

    def keyPressEvent(self, e) -> None:  # noqa: N802
        if e.key() == Qt.Key_Space:
            self.increment()
        else:
            super().keyPressEvent(e)

    def increment(self) -> None:
        tgt = int(self.target.currentData())
        if self.count >= tgt:
            return
        self.count += 1
        if self.count >= tgt:
            self.timer.stop()
            self.btn_auto.setChecked(False)
            QApplication.beep()
            self.counter.setStyleSheet("color:#30D158;")
        self._update()

    def reset(self) -> None:
        self.count = 0
        self.counter.setStyleSheet("")
        self._update()

    def _update(self) -> None:
        tgt = int(self.target.currentData())
        self.counter.setText(f"{self.count} / {tgt}")
        self.bar.setMaximum(tgt)
        self.bar.setValue(min(self.count, tgt))

    def _toggle_auto(self, on: bool) -> None:
        if on:
            self.timer.start(int(self.pace.value() * 1000))
            self.btn_auto.setText("Pause auto")
        else:
            self.timer.stop()
            self.btn_auto.setText("Start auto")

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
        self.timer.stop()
        if self._player:
            self._player.stop()
        super().closeEvent(e)


def open_chant(g: PlanetGuidance, parent=None) -> None:
    ChantDialog(g, parent).exec()


