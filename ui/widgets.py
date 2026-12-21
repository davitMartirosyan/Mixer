"""Custom-painted controls for the 2026 dark UI: faders, slim meters, mute
icons, segmented toggle, waveform scrubber and a small icon set."""
from __future__ import annotations

import math

import numpy as np
from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import (QColor, QFont, QIcon, QLinearGradient, QPainter, QPainterPath, QPen,
                           QPixmap)
from PySide6.QtWidgets import (QAbstractButton, QApplication, QFrame, QHBoxLayout, QLabel,
                               QSizePolicy, QVBoxLayout, QWidget)

import config
from i18n import tr

# ------------------------------------------------------------------- palette
BG = "#0A0C10"
CARD = "#12151C"
HOVER = "#181C26"
BORDER = "rgba(255, 255, 255, 0.07)"
BORDER_Q = QColor(255, 255, 255, 18)
TEXT = "#E6E8EE"
TEXT_DIM = "#8B93A7"
TEXT_FAINT = "#5B6275"
ACCENT = "#4F8CFF"
DANGER = "#EF4444"

VOCAL_COLOR = "#A78BFA"
DRUMS_COLOR = "#F59E0B"
BASS_COLOR = "#38BDF8"
OTHER_COLOR = "#34D399"
INST_COLOR = "#4F8CFF"
MASTER_COLOR = "#E5E7EB"

FONT_FAMILIES = ["Inter", "Inter Variable", "Segoe UI Variable Text", "Segoe UI Variable", "SF Pro Display",
                 "SF Pro Text", ".AppleSystemUIFont", "Helvetica Neue", "Segoe UI", "Noto Sans",
                 "Cantarell", "Ubuntu", "Noto Sans Armenian", "DejaVu Sans", "sans-serif"]

QSS = f"""
* {{ color: {TEXT}; font-size: 13px; }}
QMainWindow, #root {{ background: {BG}; }}
QToolTip {{
    background: #1A1F2B; color: {TEXT}; border: 1px solid rgba(255,255,255,0.10);
    border-radius: 8px; padding: 8px 10px;
}}
#card {{ background: {CARD}; border: 1px solid {BORDER}; border-radius: 14px; }}
#card[dropActive="true"] {{ border: 1px solid {ACCENT}; background: #121a2a; }}
#strip {{ background: transparent; border-radius: 12px; }}
#strip:hover {{ background: {HOVER}; }}
#divider {{ background: rgba(255,255,255,0.06); }}

#urlPill {{ background: #0E1117; border: 1px solid {BORDER}; border-radius: 12px; }}
#urlPill[focus="true"] {{ border: 1px solid rgba(79,140,255,0.65); }}
#urlPill QLineEdit {{
    background: transparent; border: none; padding: 9px 4px; font-size: 13px;
    selection-background-color: {ACCENT}; selection-color: white;
}}

QPushButton, QToolButton {{
    background: transparent; border: 1px solid transparent; border-radius: 10px;
    padding: 8px 12px; color: {TEXT_DIM}; font-weight: 500;
}}
QPushButton:hover, QToolButton:hover {{ background: {HOVER}; color: {TEXT}; }}
QPushButton:pressed, QToolButton:pressed {{ background: #1E2330; }}
QPushButton:disabled, QToolButton:disabled {{ color: #3E4455; }}
QToolButton::menu-indicator {{ image: none; width: 0; }}

QPushButton#primary {{
    background: {ACCENT}; color: white; font-weight: 600; padding: 9px 18px; border-radius: 12px;
}}
QPushButton#primary:hover {{ background: #6A9DFF; }}
QPushButton#primary:disabled {{ background: #1E2B45; color: #5D6B88; }}
QPushButton#ghost, QToolButton#ghost {{ border: 1px solid {BORDER}; background: {CARD}; color: {TEXT}; }}
QPushButton#ghost:hover, QToolButton#ghost:hover {{ background: {HOVER}; }}
QPushButton#round {{ border: 1px solid {BORDER}; border-radius: 17px; min-width: 34px; max-width: 34px;
    min-height: 34px; max-height: 34px; padding: 0; font-weight: 600; }}
QPushButton#danger {{ color: {TEXT_DIM}; border: 1px solid {BORDER}; }}
QPushButton#danger:hover {{ color: #FCA5A5; border-color: rgba(239,68,68,0.45); background: rgba(239,68,68,0.08); }}

QPushButton#play {{
    background: {ACCENT}; border: none; border-radius: 24px;
    min-width: 48px; max-width: 48px; min-height: 48px; max-height: 48px; padding: 0;
}}
QPushButton#play:hover {{ background: #6A9DFF; }}
QPushButton#play:disabled {{ background: #1E2B45; }}
QPushButton#icon {{ border-radius: 18px; min-width: 36px; max-width: 36px; min-height: 36px; max-height: 36px; padding: 0; }}

QPushButton#preset {{
    text-align: left; padding: 10px 14px; border: 1px solid {BORDER}; border-radius: 11px;
    background: #0E1117; color: {TEXT};
}}
QPushButton#preset:hover {{ background: {HOVER}; }}
QPushButton#preset:checked {{ border-color: rgba(79,140,255,0.55); background: rgba(79,140,255,0.10); color: #CFE0FF; }}

#stepper {{ background: #0E1117; border: 1px solid {BORDER}; border-radius: 12px; }}
#stepper QPushButton {{ border-radius: 9px; min-width: 34px; max-width: 34px; min-height: 30px; padding: 0;
    font-size: 17px; color: {TEXT}; }}
#stepper QPushButton#keyReadout {{ min-width: 0; max-width: 1000px; font-size: 15px; font-weight: 600; }}
#stepper QPushButton:disabled {{ color: #3E4455; }}
#stepper QPushButton#keyReadout[shifted="true"] {{ color: #9DBDFF; }}

QMenu {{ background: #151922; border: 1px solid rgba(255,255,255,0.09); border-radius: 10px; padding: 6px; }}
QMenu::item {{ padding: 7px 18px 7px 12px; border-radius: 7px; color: {TEXT}; }}
QMenu::item:selected {{ background: {HOVER}; }}
QMenu::item:disabled {{ color: {TEXT_FAINT}; }}
QMenu::separator {{ height: 1px; background: rgba(255,255,255,0.07); margin: 5px 8px; }}

QProgressBar {{ background: rgba(255,255,255,0.06); border: none; border-radius: 2px;
    max-height: 4px; min-height: 4px; }}
QProgressBar::chunk {{ background: {ACCENT}; border-radius: 2px; }}

#h1 {{ font-size: 17px; font-weight: 600; color: #F3F4F8; }}
#section {{ font-size: 11px; font-weight: 600; color: {TEXT_FAINT}; letter-spacing: 1px; }}
#status {{ color: {TEXT_DIM}; }}
#status[error="true"] {{ color: #FCA5A5; }}
#muted {{ color: {TEXT_FAINT}; font-size: 12px; }}
#keyStatus {{ color: #9DBDFF; font-size: 11px; }}
#time {{ color: {TEXT_DIM}; font-size: 12px; }}
QDialog#exportDialog {{ background: {CARD}; }}
QLineEdit#field {{ background: #0E1117; border: 1px solid {BORDER}; border-radius: 10px; padding: 8px 10px;
    selection-background-color: {ACCENT}; selection-color: white; }}
QLineEdit#field:focus {{ border: 1px solid rgba(79,140,255,0.65); }}
#summary {{ background: #0E1117; border: 1px solid {BORDER}; border-radius: 12px; }}
QMessageBox {{ background: {CARD}; }}
#banner {{ background: rgba(79,140,255,0.10); border: 1px solid rgba(79,140,255,0.35); border-radius: 12px; }}
#banner QLabel {{ color: #CFE0FF; }}
"""


def ui_font(size: float | None = None, weight: QFont.Weight | None = None, tabular: bool = False) -> QFont:
    font = QFont(QApplication.font())
    font.setFamilies(FONT_FAMILIES)
    if size:
        font.setPointSizeF(size)
    if weight is not None:
        font.setWeight(weight)
    if tabular:
        try:  # Qt 6.7+: OpenType tabular figures so numbers don't jitter
            font.setFeature(QFont.Tag("tnum"), 1)
        except Exception:
            pass
    return font


def load_bundled_fonts() -> None:
    """Register the bundled Noto Sans Armenian so Armenian renders on every OS."""
    from PySide6.QtGui import QFontDatabase

    folder = config.resource_path("assets", "fonts")
    if folder.is_dir():
        for path in folder.glob("*.ttf"):
            QFontDatabase.addApplicationFont(str(path))


def apply_app_font(app: QApplication) -> None:
    load_bundled_fonts()
    font = QFont(app.font())
    font.setFamilies(FONT_FAMILIES)
    font.setHintingPreference(QFont.PreferNoHinting)
    app.setFont(font)


def gain_to_db(gain: float) -> float:
    return 20.0 * math.log10(gain) if gain > 1e-6 else -math.inf


def format_db(percent: int) -> str:
    db = gain_to_db(percent / 100.0)
    return "−∞ dB" if math.isinf(db) else f"{db:+.1f} dB".replace("-", "−")


def format_time(seconds: float) -> str:
    seconds = max(0, int(seconds))
    m, s = divmod(seconds, 60)
    h, m = divmod(m, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def with_alpha(color: str | QColor, alpha: int) -> QColor:
    c = QColor(color)
    c.setAlpha(alpha)
    return c


# --------------------------------------------------------------------- icons
def _speaker_path(r: QRectF) -> QPainterPath:
    w, h = r.width(), r.height()
    p = QPainterPath()
    p.moveTo(r.left() + w * 0.08, r.top() + h * 0.38)
    p.lineTo(r.left() + w * 0.28, r.top() + h * 0.38)
    p.lineTo(r.left() + w * 0.52, r.top() + h * 0.16)
    p.lineTo(r.left() + w * 0.52, r.top() + h * 0.84)
    p.lineTo(r.left() + w * 0.28, r.top() + h * 0.62)
    p.lineTo(r.left() + w * 0.08, r.top() + h * 0.62)
    p.closeSubpath()
    return p


def paint_icon(p: QPainter, kind: str, r: QRectF, color: QColor) -> None:
    """Draw a line icon into rect r (antialiased, rounded strokes)."""
    p.save()
    p.setRenderHint(QPainter.Antialiasing, True)
    pen = QPen(color, max(1.4, r.width() * 0.085), Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    w, h = r.width(), r.height()
    x0, y0 = r.left(), r.top()
    if kind == "play":
        path = QPainterPath()
        path.moveTo(x0 + w * 0.32, y0 + h * 0.2)
        path.lineTo(x0 + w * 0.32, y0 + h * 0.8)
        path.lineTo(x0 + w * 0.82, y0 + h * 0.5)
        path.closeSubpath()
        p.setPen(QPen(color, 1.2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(color)
        p.drawPath(path)
    elif kind == "pause":
        p.setPen(Qt.NoPen)
        p.setBrush(color)
        bw = w * 0.17
        p.drawRoundedRect(QRectF(x0 + w * 0.27, y0 + h * 0.2, bw, h * 0.6), bw / 2.5, bw / 2.5)
        p.drawRoundedRect(QRectF(x0 + w * 0.56, y0 + h * 0.2, bw, h * 0.6), bw / 2.5, bw / 2.5)
    elif kind == "stop":
        p.setPen(Qt.NoPen)
        p.setBrush(color)
        p.drawRoundedRect(QRectF(x0 + w * 0.26, y0 + h * 0.26, w * 0.48, h * 0.48), w * 0.08, w * 0.08)
    elif kind in ("back5", "fwd5"):
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        arc = QRectF(x0 + w * 0.14, y0 + h * 0.14, w * 0.72, h * 0.72)
        if kind == "back5":
            p.drawArc(arc, 100 * 16, 290 * 16)
            ax, sign = x0 + w * 0.40, 1
        else:
            p.drawArc(arc, 80 * 16, -290 * 16)
            ax, sign = x0 + w * 0.60, -1
        ay = arc.top()
        d = w * 0.13
        p.drawLine(QPointF(ax, ay), QPointF(ax + sign * d, ay - d))
        p.drawLine(QPointF(ax, ay), QPointF(ax + sign * d, ay + d))
        p.setFont(ui_font(max(6.0, h * 0.26), QFont.DemiBold))
        p.drawText(arc, Qt.AlignCenter, "5")
    elif kind in ("speaker", "speaker_muted"):
        p.setPen(QPen(color, max(1.3, w * 0.075), Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(Qt.NoBrush)
        p.drawPath(_speaker_path(r))
        if kind == "speaker":
            for rad in (0.16, 0.30):
                rr = QRectF(x0 + w * (0.52 - rad), y0 + h * (0.5 - rad), w * rad * 2, h * rad * 2)
                p.drawArc(rr, -50 * 16, 100 * 16)
        else:
            p.drawLine(QPointF(x0 + w * 0.66, y0 + h * 0.36), QPointF(x0 + w * 0.92, y0 + h * 0.64))
            p.drawLine(QPointF(x0 + w * 0.92, y0 + h * 0.36), QPointF(x0 + w * 0.66, y0 + h * 0.64))
    elif kind == "folder":
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        path = QPainterPath()
        path.moveTo(x0 + w * 0.12, y0 + h * 0.28)
        path.lineTo(x0 + w * 0.40, y0 + h * 0.28)
        path.lineTo(x0 + w * 0.48, y0 + h * 0.36)
        path.lineTo(x0 + w * 0.88, y0 + h * 0.36)
        path.lineTo(x0 + w * 0.88, y0 + h * 0.76)
        path.lineTo(x0 + w * 0.12, y0 + h * 0.76)
        path.closeSubpath()
        p.drawPath(path)
    elif kind == "link":
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        p.translate(r.center())
        p.rotate(-45)
        lw, lh = w * 0.42, h * 0.26
        p.drawRoundedRect(QRectF(-lw + w * 0.04, -lh / 2, lw, lh), lh / 2, lh / 2)
        p.drawRoundedRect(QRectF(-w * 0.04, -lh / 2, lw, lh), lh / 2, lh / 2)
    elif kind == "chevron":
        p.setPen(pen)
        p.drawLine(QPointF(x0 + w * 0.3, y0 + h * 0.42), QPointF(x0 + w * 0.5, y0 + h * 0.6))
        p.drawLine(QPointF(x0 + w * 0.5, y0 + h * 0.6), QPointF(x0 + w * 0.7, y0 + h * 0.42))
    elif kind == "export":
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        cx = x0 + w * 0.5
        p.drawLine(QPointF(cx, y0 + h * 0.14), QPointF(cx, y0 + h * 0.60))
        p.drawLine(QPointF(cx, y0 + h * 0.60), QPointF(cx - w * 0.17, y0 + h * 0.43))
        p.drawLine(QPointF(cx, y0 + h * 0.60), QPointF(cx + w * 0.17, y0 + h * 0.43))
        path = QPainterPath()
        path.moveTo(x0 + w * 0.16, y0 + h * 0.62)
        path.lineTo(x0 + w * 0.16, y0 + h * 0.84)
        path.lineTo(x0 + w * 0.84, y0 + h * 0.84)
        path.lineTo(x0 + w * 0.84, y0 + h * 0.62)
        p.drawPath(path)
    elif kind == "clock":
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(QRectF(x0 + w * 0.16, y0 + h * 0.16, w * 0.68, h * 0.68))
        p.drawLine(r.center(), QPointF(r.center().x(), y0 + h * 0.32))
        p.drawLine(r.center(), QPointF(x0 + w * 0.64, r.center().y()))
    p.restore()


def make_icon(kind: str, color: str = TEXT, size: int = 20) -> QIcon:
    icon = QIcon()
    for scale in (1, 2):
        pm = QPixmap(size * scale, size * scale)
        pm.setDevicePixelRatio(scale)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        paint_icon(p, kind, QRectF(0, 0, size, size), QColor(color))
        p.end()
        icon.addPixmap(pm)
    return icon


# ---------------------------------------------------------------------- meter
class SlimMeter(QWidget):
    """5 px smooth-gradient level meter with a peak-hold tick."""

    MIN_DB, MAX_DB = -54.0, 6.0
    RELEASE_DB_PER_S = 28.0
    PEAK_HOLD_S = 1.2
    PEAK_FALL_DB_PER_S = 16.0

    def __init__(self, color: str, parent=None):
        super().__init__(parent)
        self.color = QColor(color)
        self.setFixedWidth(5)
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Expanding)
        self._level = self.MIN_DB
        self._peak = self.MIN_DB
        self._hold = 0.0
        self.top_margin = self.bottom_margin = 10

    def _to_db(self, value: float) -> float:
        return max(self.MIN_DB, 20.0 * math.log10(value)) if value > 1e-7 else self.MIN_DB

    def update_levels(self, rms, peaks, dt: float) -> None:
        rms_v = float(max(rms[0], rms[1]))
        peak_v = float(max(peaks[0], peaks[1]))
        target = self._to_db(max(rms_v * 1.41, peak_v * 0.8))
        level = max(target, self._level - self.RELEASE_DB_PER_S * dt)
        peak_db = self._to_db(peak_v)
        if peak_db >= self._peak:
            self._peak, self._hold = peak_db, self.PEAK_HOLD_S
        elif self._hold > 0:
            self._hold -= dt
        else:
            self._peak = max(self.MIN_DB, self._peak - self.PEAK_FALL_DB_PER_S * dt)
        changed = abs(level - self._level) > 0.05 or self._peak > self.MIN_DB
        self._level = level
        if changed:
            self.update()

    def _frac(self, db: float) -> float:
        return (db - self.MIN_DB) / (self.MAX_DB - self.MIN_DB)

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        top, bottom = self.top_margin, self.height() - self.bottom_margin
        track = QRectF(0, top, self.width(), bottom - top)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 255, 14))
        p.drawRoundedRect(track, 2.5, 2.5)

        frac = max(0.0, min(1.0, self._frac(self._level)))
        if frac > 0.002:
            h = track.height() * frac
            bar = QRectF(track.left(), track.bottom() - h, track.width(), h)
            grad = QLinearGradient(0, track.bottom(), 0, track.top())
            grad.setColorAt(0.0, with_alpha(self.color, 110))
            grad.setColorAt(self._frac(-12.0), with_alpha(self.color, 255))
            grad.setColorAt(self._frac(-3.0), QColor("#FBBF24"))
            grad.setColorAt(1.0, QColor(DANGER))
            p.setBrush(grad)
            p.drawRoundedRect(bar, 2.5, 2.5)

        if self._peak > self.MIN_DB + 0.5:
            pf = max(0.0, min(1.0, self._frac(self._peak)))
            y = track.bottom() - track.height() * pf
            col = QColor(DANGER) if self._peak > -0.5 else QColor(255, 255, 255, 200)
            p.setBrush(col)
            p.drawRoundedRect(QRectF(track.left() - 0.5, y - 1, track.width() + 1, 2), 1, 1)
        p.end()


# ---------------------------------------------------------------------- fader
class ModernFader(QWidget):
    """Custom vertical fader 0..150 %: slim track, coloured fill, pill handle."""

    valueChanged = Signal(int)

    HANDLE_W, HANDLE_H = 30, 16
    MARGIN = 10

    def __init__(self, color: str, parent=None):
        super().__init__(parent)
        self.color = QColor(color)
        self._value = 100
        self._max = int(config.MAX_GAIN * 100)
        self._drag_offset: float | None = None
        self._hover = False
        self.dimmed = False
        self.setMinimumHeight(150)
        self.setFixedWidth(36)
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Expanding)
        self.setCursor(Qt.PointingHandCursor)
        self.setMouseTracking(True)
        self.retranslate()

    def retranslate(self) -> None:
        self.setToolTip(tr("fader_tip"))

    def value(self) -> int:
        return self._value

    def setValue(self, value: int) -> None:
        value = max(0, min(self._max, int(round(value))))
        if value != self._value:
            self._value = value
            self.update()
            self.valueChanged.emit(value)

    def set_dimmed(self, dimmed: bool) -> None:
        self.dimmed = dimmed
        self.update()

    def _span(self) -> tuple[float, float]:
        return self.MARGIN, self.height() - self.MARGIN

    def _y_for(self, value: float) -> float:
        top, bottom = self._span()
        return bottom - (bottom - top) * value / self._max

    def _value_for(self, y: float) -> int:
        top, bottom = self._span()
        return int(round((bottom - y) / max(1.0, bottom - top) * self._max))

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        cx = self.width() / 2
        top, bottom = self._span()
        track = QRectF(cx - 3, top, 6, bottom - top)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 255, 16))
        p.drawRoundedRect(track, 3, 3)

        y = self._y_for(self._value)
        color = with_alpha(QColor("#6B7280"), 120) if self.dimmed else QColor(self.color)
        fill = QRectF(track.left(), y, track.width(), bottom - y)
        if fill.height() > 0.5:
            grad = QLinearGradient(0, bottom, 0, y)
            grad.setColorAt(0, with_alpha(color, 90))
            grad.setColorAt(1, color)
            p.setBrush(grad)
            p.drawRoundedRect(fill, 3, 3)

        uy = self._y_for(100)  # unity (100 %) ticks
        p.setPen(QPen(QColor(255, 255, 255, 60), 1))
        p.drawLine(QPointF(track.left() - 7, uy), QPointF(track.left() - 3, uy))
        p.drawLine(QPointF(track.right() + 3, uy), QPointF(track.right() + 7, uy))

        handle = QRectF(cx - self.HANDLE_W / 2, y - self.HANDLE_H / 2, self.HANDLE_W, self.HANDLE_H)
        if self._hover or self._drag_offset is not None:
            p.setPen(Qt.NoPen)
            p.setBrush(with_alpha(color, 50))
            p.drawRoundedRect(handle.adjusted(-4, -4, 4, 4), 12, 12)
        grad = QLinearGradient(0, handle.top(), 0, handle.bottom())
        grad.setColorAt(0, QColor("#2A2F3B"))
        grad.setColorAt(1, QColor("#1D212B"))
        p.setBrush(grad)
        p.setPen(QPen(QColor(255, 255, 255, 40), 1))
        p.drawRoundedRect(handle, self.HANDLE_H / 2, self.HANDLE_H / 2)
        p.setPen(QPen(color, 2, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(cx - 7, y), QPointF(cx + 7, y))
        p.end()

    def mousePressEvent(self, event) -> None:
        if event.button() != Qt.LeftButton:
            return
        y = event.position().y()
        hy = self._y_for(self._value)
        if abs(y - hy) <= self.HANDLE_H:
            self._drag_offset = y - hy          # grab the handle without jumping
        else:
            self._drag_offset = 0.0
            self.setValue(self._value_for(y))
        self.update()

    def mouseMoveEvent(self, event) -> None:
        if self._drag_offset is not None:
            self.setValue(self._value_for(event.position().y() - self._drag_offset))
        else:
            hover = abs(event.position().y() - self._y_for(self._value)) <= self.HANDLE_H
            if hover != self._hover:
                self._hover = hover
                self.update()

    def mouseReleaseEvent(self, event) -> None:
        self._drag_offset = None
        self.update()

    def leaveEvent(self, event) -> None:
        self._hover = False
        self.update()

    def mouseDoubleClickEvent(self, event) -> None:
        self.setValue(100)

    def wheelEvent(self, event) -> None:
        steps = event.angleDelta().y() / 120
        delta = int(round(steps * 2))
        if delta == 0 and steps:
            delta = 1 if steps > 0 else -1
        self.setValue(self._value + delta)
        event.accept()


# ----------------------------------------------------------------- mute icon
class MuteButton(QAbstractButton):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setCheckable(True)
        self.setFixedSize(34, 30)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.NoFocus)
        self.toggled.connect(lambda _on: self.retranslate())
        self.retranslate()

    def retranslate(self) -> None:
        self.setToolTip(tr("unmute") if self.isChecked() else tr("mute"))

    def sizeHint(self) -> QSize:
        return QSize(34, 30)

    def enterEvent(self, event) -> None:
        self.update()

    def leaveEvent(self, event) -> None:
        self.update()

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        muted = self.isChecked()
        hover = self.underMouse()
        if muted or hover:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(239, 68, 68, 36) if muted else QColor(HOVER))
            p.drawRoundedRect(r, 9, 9)
        color = QColor(DANGER) if muted else QColor(TEXT if hover else TEXT_DIM)
        icon = QRectF(r.center().x() - 9, r.center().y() - 9, 18, 18)
        paint_icon(p, "speaker_muted" if muted else "speaker", icon, color)
        p.end()


# -------------------------------------------------------------- channel strip
class ChannelStrip(QFrame):
    gainChanged = Signal(float)
    muteToggled = Signal(bool)

    def __init__(self, title: str, color: str, parent=None):
        super().__init__(parent)
        self.setObjectName("strip")
        self.color = color
        self.setFixedWidth(96)

        head = QHBoxLayout()
        head.setSpacing(6)
        dot = QLabel()
        dot.setFixedSize(7, 7)
        dot.setStyleSheet(f"background: {color}; border-radius: 3px;")
        self.name_label = name = QLabel(title)
        name.setFont(ui_font(None, QFont.DemiBold))
        name.setStyleSheet(f"color: {TEXT}; font-size: 12px; font-weight: 600;")
        head.addStretch(1)
        head.addWidget(dot)
        head.addWidget(name)
        head.addStretch(1)

        self.meter = SlimMeter(color)
        self.fader = ModernFader(color)
        self.fader.valueChanged.connect(self._on_value)
        self.meter.top_margin = self.meter.bottom_margin = ModernFader.MARGIN
        body = QHBoxLayout()
        body.setSpacing(8)
        body.addStretch(1)
        body.addSpacing(13)                 # balance the meter so the fader sits centred
        body.addWidget(self.fader)
        body.addWidget(self.meter)
        body.addStretch(1)

        self.pct = QLabel("100%")
        self.pct.setAlignment(Qt.AlignCenter)
        self.pct.setFont(ui_font(None, QFont.DemiBold, tabular=True))
        self.pct.setStyleSheet(f"color: {TEXT}; font-size: 13px; font-weight: 600;")
        self.db = QLabel("+0.0 dB")
        self.db.setAlignment(Qt.AlignCenter)
        self.db.setFont(ui_font(None, None, tabular=True))
        self.db.setStyleSheet(f"color: {TEXT_FAINT}; font-size: 11px;")

        self.mute_btn = MuteButton()
        self.mute_btn.toggled.connect(self._on_mute)
        mute_row = QHBoxLayout()
        mute_row.addStretch(1)
        mute_row.addWidget(self.mute_btn)
        mute_row.addStretch(1)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(6, 12, 6, 10)
        lay.setSpacing(4)
        lay.addLayout(head)
        lay.addSpacing(4)
        lay.addLayout(body, 1)
        lay.addSpacing(4)
        lay.addWidget(self.pct)
        lay.addWidget(self.db)
        lay.addSpacing(4)
        lay.addLayout(mute_row)

    def set_title(self, title: str) -> None:
        self.name_label.setText(title)
        self.fader.retranslate()
        self.mute_btn.retranslate()

    def _on_value(self, value: int) -> None:
        self.pct.setText(f"{value}%")
        self.db.setText(format_db(value))
        self.gainChanged.emit(value / 100.0)

    def _on_mute(self, on: bool) -> None:
        self.fader.set_dimmed(on)
        self.muteToggled.emit(on)

    def percent(self) -> int:
        return self.fader.value()

    def set_percent(self, value: int) -> None:
        self.fader.setValue(value)

    def set_muted(self, on: bool) -> None:
        self.mute_btn.setChecked(on)

    def is_muted(self) -> bool:
        return self.mute_btn.isChecked()


# ---------------------------------------------------------- segmented toggle
class SegmentedToggle(QWidget):
    currentChanged = Signal(int)

    def __init__(self, options: list[str], parent=None):
        super().__init__(parent)
        self.options = options
        self._index = 0
        self._hover = -1
        self.setFixedHeight(32)
        self.setMouseTracking(True)
        self.setCursor(Qt.PointingHandCursor)
        self.set_options(options)

    def set_options(self, options: list[str]) -> None:
        self.options = options
        fm = self.fontMetrics()
        self._seg_w = max(fm.horizontalAdvance(o) for o in options) + 30
        self.setFixedWidth(int(self._seg_w * len(options) + 6))
        self.update()

    def currentIndex(self) -> int:
        return self._index

    def setCurrentIndex(self, index: int, emit: bool = True) -> None:
        if index != self._index:
            self._index = index
            self.update()
            if emit:
                self.currentChanged.emit(index)

    def _seg_at(self, x: float) -> int:
        return max(0, min(len(self.options) - 1, int((x - 3) // self._seg_w)))

    def mousePressEvent(self, event) -> None:
        self.setCurrentIndex(self._seg_at(event.position().x()))

    def mouseMoveEvent(self, event) -> None:
        h = self._seg_at(event.position().x())
        if h != self._hover:
            self._hover = h
            self.update()

    def leaveEvent(self, event) -> None:
        self._hover = -1
        self.update()

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        p.setPen(QPen(BORDER_Q, 1))
        p.setBrush(QColor("#0E1117"))
        p.drawRoundedRect(r, r.height() / 2, r.height() / 2)
        p.setFont(ui_font(None, QFont.Medium))
        for i, label in enumerate(self.options):
            seg = QRectF(3 + i * self._seg_w, 3, self._seg_w, self.height() - 6)
            if i == self._index:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor("#232937"))
                p.drawRoundedRect(seg, seg.height() / 2, seg.height() / 2)
                p.setPen(QColor(TEXT))
            else:
                p.setPen(QColor(TEXT if i == self._hover else TEXT_DIM))
            p.drawText(seg, Qt.AlignCenter, label)
        p.end()


# ------------------------------------------------------------------ waveform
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
    """Seekable bar-style waveform; played region in the accent colour."""

    seekRequested = Signal(float)    # fraction 0..1

    BAR_W, GAP = 2.0, 1.5

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(64)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setCursor(Qt.PointingHandCursor)
        self.setMouseTracking(True)
        self._env: np.ndarray | None = None
        self._fraction = 0.0
        self._hover: float | None = None
        self._dragging = False
        self._cache: tuple[QPixmap, QPixmap] | None = None
        self.duration = 0.0

    def set_envelope(self, env: np.ndarray | None, duration: float) -> None:
        if env is not None and env.max() > 0:
            env = np.sqrt(env / env.max())         # perceptual scaling fills the height nicely
        self._env, self.duration = env, duration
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

    def _render(self, color: QColor) -> QPixmap:
        dpr = self.devicePixelRatioF()
        pm = QPixmap(int(self.width() * dpr), int(self.height() * dpr))
        pm.setDevicePixelRatio(dpr)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setPen(Qt.NoPen)
        p.setBrush(color)
        w, h = self.width(), self.height()
        step = self.BAR_W + self.GAP
        count = max(2, int(w // step))
        vals = np.interp(np.linspace(0, len(self._env) - 1, count), np.arange(len(self._env)), self._env)
        mid = h / 2
        for k, v in enumerate(vals):
            bh = max(2.0, v * (h - 6))
            p.drawRoundedRect(QRectF(k * step, mid - bh / 2, self.BAR_W, bh), 1, 1)
        p.end()
        return pm

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        if self._env is None:
            p.setPen(QColor(TEXT_FAINT))
            p.drawText(self.rect(), Qt.AlignCenter, tr("wave_empty"))
            p.end()
            return
        if self._cache is None:
            self._cache = (self._render(QColor(255, 255, 255, 40)), self._render(QColor(ACCENT)))
        dim, bright = self._cache
        x = self._fraction * self.width()
        p.drawPixmap(0, 0, dim)
        p.save()
        p.setClipRect(QRectF(0, 0, x, self.height()))
        p.drawPixmap(0, 0, bright)
        p.restore()
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#FFFFFF"))
        p.drawRoundedRect(QRectF(x - 1, 0, 2, self.height()), 1, 1)

        if self._hover is not None and self.duration > 0:
            hx = self._hover * self.width()
            p.setBrush(QColor(255, 255, 255, 90))
            p.drawRect(QRectF(hx - 0.5, 4, 1, self.height() - 8))
            label = format_time(self._hover * self.duration)
            p.setFont(ui_font(None, QFont.DemiBold, tabular=True))
            tw = p.fontMetrics().horizontalAdvance(label) + 14
            tx = min(max(hx - tw / 2, 0), self.width() - tw)
            pill = QRectF(tx, 2, tw, 18)
            p.setBrush(QColor("#1A1F2B"))
            p.drawRoundedRect(pill, 9, 9)
            p.setPen(QColor(TEXT))
            p.drawText(pill, Qt.AlignCenter, label)
        p.end()

    def _frac_at(self, x: float) -> float:
        return min(1.0, max(0.0, x / max(1, self.width())))

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.LeftButton and self._env is not None:
            self._dragging = True
            self._fraction = self._frac_at(event.position().x())
            self.seekRequested.emit(self._fraction)
            self.update()

    def mouseMoveEvent(self, event) -> None:
        if self._env is None:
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
