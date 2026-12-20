"""Custom-painted studio widgets: LED VU meters, faders, channel strips, waveform."""
from __future__ import annotations

import math

import numpy as np
from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QSlider,
                               QStyle, QVBoxLayout, QWidget)

import config

ACCENT = "#3ad1ff"
VOCAL_COLOR = "#ff6fb1"
INST_COLOR = "#5fe0a3"
MASTER_COLOR = "#ffc857"

DARK_QSS = f"""
* {{
    font-family: "Segoe UI", "SF Pro Text", "Inter", "Helvetica Neue", "Noto Sans", sans-serif;
    font-size: 13px;
    color: #d9dde6;
}}
QMainWindow, #root {{ background: #111318; }}
QToolTip {{ background: #1f232c; color: #e6e9ef; border: 1px solid #343a46; padding: 4px; }}

#panel {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #1b1e25, stop:1 #16181e);
    border: 1px solid #262a33; border-radius: 12px;
}}
#panel[dropActive="true"] {{ border: 2px dashed {ACCENT}; }}

QLineEdit {{
    background: #0c0e12; border: 1px solid #2c313c; border-radius: 8px;
    padding: 7px 10px; selection-background-color: {ACCENT}; selection-color: #0b0d10;
}}
QLineEdit:focus {{ border-color: {ACCENT}; }}

QPushButton {{
    background: #232731; border: 1px solid #313744; border-radius: 8px;
    padding: 7px 14px; font-weight: 600;
}}
QPushButton:hover {{ background: #2b303c; border-color: #3d4554; }}
QPushButton:pressed {{ background: #1a1d24; }}
QPushButton:disabled {{ color: #5c6270; background: #1a1d23; border-color: #242830; }}
QPushButton#primary {{ background: {ACCENT}; color: #071018; border: none; }}
QPushButton#primary:hover {{ background: #63dcff; }}
QPushButton#primary:disabled {{ background: #23424d; color: #5e7d88; }}
QPushButton#danger:hover {{ border-color: #ff5d6c; color: #ff8d97; }}
QPushButton#preset {{ padding: 9px 12px; text-align: left; }}
QPushButton#preset:checked {{ border-color: {ACCENT}; color: {ACCENT}; background: #172630; }}
QPushButton#keyStep {{ min-width: 34px; max-width: 34px; min-height: 32px; padding: 0; font-size: 17px; }}
QPushButton#keyReadout {{
    min-height: 32px; padding: 0 6px; background: #0c0e12; border-color: #2c313c;
    font-family: "Consolas", "SF Mono", "Menlo", "DejaVu Sans Mono", monospace; font-size: 15px;
}}
QPushButton#keyReadout[shifted="true"] {{ color: {ACCENT}; border-color: {ACCENT}; }}
#keyStatus {{ color: {ACCENT}; font-size: 11px; }}
QPushButton#transport {{ min-width: 44px; min-height: 36px; font-size: 15px; padding: 4px 12px; }}
QPushButton#play {{
    min-width: 58px; min-height: 42px; font-size: 18px; border-radius: 21px;
    background: {ACCENT}; color: #071018; border: none;
}}
QPushButton#play:hover {{ background: #63dcff; }}
QPushButton#play:disabled {{ background: #23424d; color: #5e7d88; }}

QPushButton#mute, QPushButton#solo {{
    min-width: 34px; max-width: 34px; min-height: 26px; padding: 0; border-radius: 6px; font-weight: 800;
}}
QPushButton#mute:checked {{ background: #ff4d5e; color: #1a0508; border-color: #ff4d5e; }}
QPushButton#solo:checked {{ background: #ffd23f; color: #1d1600; border-color: #ffd23f; }}

QComboBox {{
    background: #0c0e12; border: 1px solid #2c313c; border-radius: 8px; padding: 6px 10px; min-width: 220px;
}}
QComboBox:hover {{ border-color: #3d4554; }}
QComboBox QAbstractItemView {{
    background: #171a20; border: 1px solid #2c313c; selection-background-color: #24404c; outline: none;
}}

QProgressBar {{
    background: #0c0e12; border: 1px solid #262a33; border-radius: 4px; max-height: 8px; min-height: 8px;
}}
QProgressBar::chunk {{ background: {ACCENT}; border-radius: 3px; }}

QSlider#fader::groove:vertical {{
    background: #07080b; width: 6px; border-radius: 3px; border: 1px solid #262a33;
}}
QSlider#fader::sub-page:vertical {{ background: #07080b; border-radius: 3px; }}
QSlider#fader::add-page:vertical {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #4a5263, stop:1 #2a2f3a); border-radius: 3px;
}}
QSlider#fader::handle:vertical {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 #e8ebf0, stop:0.45 #b9bfca, stop:0.5 #2b2f38, stop:0.55 #b9bfca, stop:1 #8d94a1);
    border: 1px solid #0b0c0f; height: 28px; width: 40px; margin: 0 -18px; border-radius: 4px;
}}
QSlider#fader::handle:vertical:hover {{ background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 #ffffff, stop:0.45 #cdd3dd, stop:0.5 #2b2f38, stop:0.55 #cdd3dd, stop:1 #a0a7b4); }}

#stripTitle {{ font-size: 12px; font-weight: 800; letter-spacing: 2px; }}
#readout {{ font-family: "Consolas", "SF Mono", "Menlo", "DejaVu Sans Mono", monospace; font-size: 12px; color: #aeb5c2; }}
#songTitle {{ font-size: 17px; font-weight: 700; color: #f2f4f8; }}
#status {{ color: #8f97a6; }}
#status[error="true"] {{ color: #ff7a86; }}
#time {{ font-family: "Consolas", "SF Mono", "Menlo", "DejaVu Sans Mono", monospace; color: #aeb5c2; }}
#hint {{ color: #5f6675; font-size: 12px; }}
#banner {{ background: #10303a; border: 1px solid #1f5566; border-radius: 8px; }}
#banner QLabel {{ color: #bfefff; }}
"""

FADER_HANDLE_LEN = 28


def gain_to_db(gain: float) -> float:
    return 20.0 * math.log10(gain) if gain > 1e-6 else -math.inf


def format_gain(percent: int) -> str:
    db = gain_to_db(percent / 100.0)
    db_txt = "-∞ dB" if math.isinf(db) else f"{db:+.1f} dB"
    return f"{percent:3d}%  {db_txt}"


# ----------------------------------------------------------------------- meter
class VUMeter(QWidget):
    """Stereo LED-segment meter with fast attack, smooth release and peak hold."""

    MIN_DB, MAX_DB = -54.0, 6.0
    RELEASE_DB_PER_S = 30.0
    PEAK_HOLD_S = 1.2
    PEAK_FALL_DB_PER_S = 18.0

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(24, 160)
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Expanding)
        self.setFixedWidth(26)
        self._level = [self.MIN_DB, self.MIN_DB]
        self._peak = [self.MIN_DB, self.MIN_DB]
        self._hold = [0.0, 0.0]

    def sizeHint(self) -> QSize:
        return QSize(26, 260)

    def _to_db(self, value: float) -> float:
        return max(self.MIN_DB, 20.0 * math.log10(value)) if value > 1e-7 else self.MIN_DB

    def update_levels(self, rms, peaks, dt: float) -> None:
        changed = False
        for ch in range(2):
            # Blend RMS and peak so the bar feels lively but readable
            target = self._to_db(max(float(rms[ch]) * 1.41, float(peaks[ch]) * 0.75))
            level = max(target, self._level[ch] - self.RELEASE_DB_PER_S * dt)
            peak_db = self._to_db(float(peaks[ch]))
            if peak_db >= self._peak[ch]:
                self._peak[ch] = peak_db
                self._hold[ch] = self.PEAK_HOLD_S
            elif self._hold[ch] > 0:
                self._hold[ch] -= dt
            else:
                self._peak[ch] = max(self.MIN_DB, self._peak[ch] - self.PEAK_FALL_DB_PER_S * dt)
            if abs(level - self._level[ch]) > 0.05:
                changed = True
            self._level[ch] = level
        if changed or any(h > 0 for h in self._hold) or any(p > self.MIN_DB for p in self._peak):
            self.update()

    def _frac(self, db: float) -> float:
        return (db - self.MIN_DB) / (self.MAX_DB - self.MIN_DB)

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, False)
        rect = self.rect().adjusted(0, 0, -1, -1)
        p.setPen(QColor("#262a33"))
        p.setBrush(QColor("#07080b"))
        p.drawRoundedRect(rect, 4, 4)

        inner = rect.adjusted(3, 4, -2, -4)
        bar_w = (inner.width() - 2) // 2
        seg_h, gap = 3, 1
        n_seg = max(1, (inner.height() + gap) // (seg_h + gap))
        zero_frac = self._frac(0.0)
        warn_frac = self._frac(-9.0)
        for ch in range(2):
            x = inner.left() + ch * (bar_w + 2)
            lit = self._frac(self._level[ch])
            peak = self._frac(self._peak[ch])
            peak_seg = int(peak * n_seg)
            for s in range(n_seg):
                frac = (s + 0.5) / n_seg
                if frac >= zero_frac:
                    on, off = QColor("#ff3b4f"), QColor("#3a1418")
                elif frac >= warn_frac:
                    on, off = QColor("#ffd23f"), QColor("#332a0c")
                else:
                    on, off = QColor("#3ee38a"), QColor("#0f2a1b")
                y = inner.bottom() - (s + 1) * (seg_h + gap) + gap + 1
                color = on if frac <= lit or (s == peak_seg and self._peak[ch] > self.MIN_DB + 0.5) else off
                p.fillRect(x, y, bar_w, seg_h, color)
        p.end()


# ----------------------------------------------------------------------- fader
class Fader(QSlider):
    """Vertical 0..150 % fader. Double-click resets to 100 %."""

    def __init__(self, parent=None):
        super().__init__(Qt.Vertical, parent)
        self.setObjectName("fader")
        self.setRange(0, int(config.MAX_GAIN * 100))
        self.setValue(100)
        self.setPageStep(5)
        self.setFocusPolicy(Qt.NoFocus)
        self.setMinimumHeight(180)
        self.setFixedWidth(46)

    def mouseDoubleClickEvent(self, event) -> None:
        self.setValue(100)
        event.accept()

    def wheelEvent(self, event) -> None:
        steps = event.angleDelta().y() / 120
        self.setValue(self.value() + int(round(steps * 2)))
        event.accept()


class FaderScale(QWidget):
    """dB / % tick marks drawn to line up with a Fader beside it."""

    MARKS = (150, 125, 100, 75, 50, 25, 0)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedWidth(30)

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        font = QFont(self.font())
        font.setPointSizeF(max(6.5, font.pointSizeF() * 0.72))
        p.setFont(font)
        span = self.height() - FADER_HANDLE_LEN
        top = FADER_HANDLE_LEN / 2
        for m in self.MARKS:
            pos = QStyle.sliderPositionFromValue(0, 150, m, span, upsideDown=True)
            y = top + pos
            color = QColor("#e6e9ef") if m == 100 else QColor("#6b7282")
            p.setPen(QPen(color, 1))
            p.drawLine(QPointF(self.width() - 7, y), QPointF(self.width() - 1, y))
            p.drawText(QRectF(0, y - 7, self.width() - 9, 14), Qt.AlignRight | Qt.AlignVCenter, str(m))
        p.end()


# --------------------------------------------------------------- channel strip
class ChannelStrip(QFrame):
    gainChanged = Signal(float)
    muteToggled = Signal(bool)
    soloToggled = Signal(bool)

    def __init__(self, title: str, color: str, with_buttons: bool = True, parent=None):
        super().__init__(parent)
        self.setObjectName("panel")
        self.color = color
        self.setMinimumWidth(150)

        title_lbl = QLabel(title.upper())
        title_lbl.setObjectName("stripTitle")
        title_lbl.setAlignment(Qt.AlignCenter)
        title_lbl.setStyleSheet(f"color: {color};")

        self.meter = VUMeter()
        self.scale = FaderScale()
        self.fader = Fader()
        self.fader.valueChanged.connect(self._on_value)

        center = QHBoxLayout()
        center.setSpacing(6)
        center.addStretch(1)
        center.addWidget(self.meter)
        center.addSpacing(6)
        center.addWidget(self.scale)
        center.addWidget(self.fader)
        center.addStretch(1)

        self.readout = QLabel(format_gain(100))
        self.readout.setObjectName("readout")
        self.readout.setAlignment(Qt.AlignCenter)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 12, 12, 12)
        lay.setSpacing(10)
        lay.addWidget(title_lbl)
        lay.addLayout(center, 1)
        lay.addWidget(self.readout)

        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        buttons.addStretch(1)
        self.mute_btn = self.solo_btn = None
        if with_buttons:
            self.mute_btn = self._toggle("M", "mute", "Mute")
            self.solo_btn = self._toggle("S", "solo", "Solo")
            self.mute_btn.toggled.connect(self.muteToggled)
            self.solo_btn.toggled.connect(self.soloToggled)
            buttons.addWidget(self.mute_btn)
            buttons.addWidget(self.solo_btn)
        else:
            spacer = QWidget()
            spacer.setFixedHeight(26)
            buttons.addWidget(spacer)
        buttons.addStretch(1)
        lay.addLayout(buttons)

    def _toggle(self, text: str, name: str, tip: str) -> QPushButton:
        btn = QPushButton(text)
        btn.setObjectName(name)
        btn.setCheckable(True)
        btn.setToolTip(tip)
        btn.setFocusPolicy(Qt.NoFocus)
        btn.setCursor(Qt.PointingHandCursor)
        return btn

    def _on_value(self, value: int) -> None:
        self.readout.setText(format_gain(value))
        self.gainChanged.emit(value / 100.0)

    def set_percent(self, value: int) -> None:
        self.fader.setValue(value)

    def set_muted(self, on: bool) -> None:
        if self.mute_btn:
            self.mute_btn.setChecked(on)

    def set_solo(self, on: bool) -> None:
        if self.solo_btn:
            self.solo_btn.setChecked(on)

    def is_muted(self) -> bool:
        return bool(self.mute_btn and self.mute_btn.isChecked())


# -------------------------------------------------------------------- waveform
def compute_envelope(data: np.ndarray, buckets: int = 1600) -> np.ndarray:
    """Peak envelope (0..1) of a (frames, channels) array in `buckets` columns."""
    if data is None or len(data) == 0:
        return np.zeros(buckets, dtype=np.float32)
    mono = np.abs(data).max(axis=1) if data.ndim == 2 else np.abs(data)
    n = len(mono) // buckets
    if n == 0:
        return np.interp(np.linspace(0, len(mono) - 1, buckets), np.arange(len(mono)), mono).astype(np.float32)
    env = mono[: n * buckets].reshape(buckets, n).max(axis=1)
    return np.clip(env, 0.0, 1.0).astype(np.float32)


class WaveformView(QWidget):
    """Seekable waveform: instrumental + vocal envelopes, played part highlighted."""

    seekRequested = Signal(float)    # fraction 0..1

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumHeight(78)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setFixedHeight(84)
        self.setCursor(Qt.PointingHandCursor)
        self.setMouseTracking(True)
        self._vocals = None
        self._inst = None
        self._fraction = 0.0
        self._hover: float | None = None
        self._dragging = False
        self._cache: tuple[QPixmap, QPixmap] | None = None
        self.duration = 0.0

    def set_envelopes(self, vocals: np.ndarray | None, inst: np.ndarray | None, duration: float) -> None:
        self._vocals, self._inst, self.duration = vocals, inst, duration
        self._cache = None
        self.update()

    def set_fraction(self, fraction: float) -> None:
        fraction = min(1.0, max(0.0, fraction))
        if abs(fraction - self._fraction) * self.width() >= 0.5:
            self._fraction = fraction
            self.update()

    def resizeEvent(self, event) -> None:
        self._cache = None
        super().resizeEvent(event)

    def _render(self, bright: bool) -> QPixmap:
        dpr = self.devicePixelRatioF()
        pm = QPixmap(int(self.width() * dpr), int(self.height() * dpr))
        pm.setDevicePixelRatio(dpr)
        pm.fill(Qt.transparent)
        if self._inst is None:
            return pm
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing, True)
        w, h = self.width(), self.height()
        mid = h / 2
        for env, color, alpha in ((self._inst, INST_COLOR, 230 if bright else 70),
                                  (self._vocals, VOCAL_COLOR, 235 if bright else 80)):
            if env is None:
                continue
            xs = np.linspace(0, len(env) - 1, max(2, int(w)))
            vals = np.interp(xs, np.arange(len(env)), env) * (mid - 6)
            path = QPainterPath()
            path.moveTo(0, mid)
            for x, v in enumerate(vals):
                path.lineTo(x, mid - v)
            for x in range(len(vals) - 1, -1, -1):
                path.lineTo(x, mid + vals[x])
            path.closeSubpath()
            c = QColor(color)
            c.setAlpha(alpha)
            p.fillPath(path, c)
        p.end()
        return pm

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        grad = QLinearGradient(0, 0, 0, self.height())
        grad.setColorAt(0, QColor("#0d0f13"))
        grad.setColorAt(1, QColor("#090a0d"))
        p.setPen(QPen(QColor("#262a33"), 1))
        p.setBrush(grad)
        p.drawRoundedRect(rect, 8, 8)

        if self._inst is None:
            p.setPen(QColor("#4c5260"))
            p.drawText(self.rect(), Qt.AlignCenter, "Waveform appears here once a song is loaded")
            p.end()
            return

        if self._cache is None:
            self._cache = (self._render(False), self._render(True))
        dim, bright = self._cache
        x = self._fraction * self.width()
        p.drawPixmap(0, 0, dim)
        p.save()
        p.setClipRect(QRectF(0, 0, x, self.height()))
        p.drawPixmap(0, 0, bright)
        p.restore()

        p.setPen(QPen(QColor("#ffffff"), 2))
        p.drawLine(QPointF(x, 3), QPointF(x, self.height() - 3))

        if self._hover is not None and self.duration > 0:
            hx = self._hover * self.width()
            p.setPen(QPen(QColor(255, 255, 255, 70), 1))
            p.drawLine(QPointF(hx, 3), QPointF(hx, self.height() - 3))
            label = format_time(self._hover * self.duration)
            p.setPen(QColor("#e6e9ef"))
            tx = min(max(hx + 6, 4), self.width() - 46)
            p.drawText(QRectF(tx, 4, 44, 16), Qt.AlignLeft | Qt.AlignVCenter, label)
        p.end()

    def _frac_at(self, x: float) -> float:
        return min(1.0, max(0.0, x / max(1, self.width())))

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.LeftButton and self._inst is not None:
            self._dragging = True
            f = self._frac_at(event.position().x())
            self._fraction = f
            self.seekRequested.emit(f)
            self.update()

    def mouseMoveEvent(self, event) -> None:
        if self._inst is None:
            return
        f = self._frac_at(event.position().x())
        self._hover = f
        if self._dragging:
            self._fraction = f
            self.seekRequested.emit(f)
        self.update()

    def mouseReleaseEvent(self, event) -> None:
        self._dragging = False

    def leaveEvent(self, event) -> None:
        self._hover = None
        self.update()


def format_time(seconds: float) -> str:
    seconds = max(0, int(seconds))
    m, s = divmod(seconds, 60)
    h, m = divmod(m, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"
