"""Small, dependency-free widgets that define the app's visual language."""

from __future__ import annotations

import ctypes
import ctypes.wintypes
import difflib
import math
import re
import sys
import time
from collections import deque

from PySide6.QtCore import (
    QAbstractAnimation,
    QEasingCurve,
    QEvent,
    QPoint,
    QPointF,
    QPropertyAnimation,
    QRectF,
    QSize,
    Qt,
    QTimer,
    QVariantAnimation,
    Signal,
)
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetricsF,
    QGuiApplication,
    QIcon,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QTextBlockFormat,
    QTextCharFormat,
    QTextCursor,
    QTextOption,
)
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMenu,
    QPushButton,
    QSizePolicy,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from app import motion, theme

UI_FAMILIES = [
    "Inter Variable", "Inter", "Vazirmatn",
    "Segoe UI Variable Text", "Segoe UI", "Tahoma", "DejaVu Sans",
]


def ui_font(size: int = 13, weight: QFont.Weight = QFont.Weight.Normal) -> QFont:
    font = QFont()
    font.setFamilies(UI_FAMILIES)
    font.setPixelSize(size)
    font.setWeight(weight)
    font.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
    return font


def _mix(a: QColor | str, b: QColor | str, t: float) -> QColor:
    """Linear blend between two colours (t=0 → a, t=1 → b)."""
    t = max(0.0, min(1.0, float(t)))
    ca, cb = QColor(a), QColor(b)
    return QColor(
        int(round(ca.red() + (cb.red() - ca.red()) * t)),
        int(round(ca.green() + (cb.green() - ca.green()) * t)),
        int(round(ca.blue() + (cb.blue() - ca.blue()) * t)),
        int(round(ca.alpha() + (cb.alpha() - ca.alpha()) * t)),
    )


def _ease_out_cubic(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return 1.0 - (1.0 - t) ** 3


def native_frame(window: QWidget) -> None:
    """Ask Windows 11 for its own rounded corners, shadow and border colour.

    Older versions ignore the attributes and keep a plain square window.
    """
    if sys.platform != "win32" or QGuiApplication.platformName() != "windows":
        return

    def colorref(value: str) -> int:
        color = QColor(value)
        return color.red() | color.green() << 8 | color.blue() << 16

    try:
        handle = ctypes.c_void_p(int(window.winId()))
        for attribute, value in (
            (20, int(theme.IS_DARK)),              # dark native title bar
            (33, 2),                               # rounded corners
            (34, colorref(theme.BORDER_STRONG)),   # window border
            (35, colorref(theme.SHEET)),           # native caption
        ):
            data = ctypes.c_int(value)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(
                handle, attribute, ctypes.byref(data), ctypes.sizeof(data)
            )
    except Exception:
        pass


def join_native_animations(window: QWidget) -> None:
    """Give a frameless window the style bits of a regular one.

    Windows only animates minimise, maximise, restore and snapping for windows
    that have a caption and a sizing frame. ``frame_message`` keeps that frame
    from being drawn.
    """
    if sys.platform != "win32" or QGuiApplication.platformName() != "windows":
        return
    try:
        user32 = ctypes.windll.user32
        user32.GetWindowLongPtrW.restype = ctypes.c_ssize_t
        user32.GetWindowLongPtrW.argtypes = (ctypes.c_void_p, ctypes.c_int)
        user32.SetWindowLongPtrW.argtypes = (ctypes.c_void_p, ctypes.c_int, ctypes.c_ssize_t)
        handle = ctypes.c_void_p(int(window.winId()))
        style = user32.GetWindowLongPtrW(handle, -16)
        # WS_CAPTION | WS_SYSMENU | WS_THICKFRAME | WS_MINIMIZEBOX | WS_MAXIMIZEBOX
        wanted = style | 0x00C00000 | 0x00080000 | 0x00040000 | 0x00020000 | 0x00010000
        if wanted != style:
            user32.SetWindowLongPtrW(handle, -16, wanted)
            # Keep position, size and order; only recompute the frame.
            user32.SetWindowPos(handle, None, 0, 0, 0, 0, 0x0037)
    except Exception:
        pass


class _MonitorInfo(ctypes.Structure):
    _fields_ = [
        ("cbSize", ctypes.wintypes.DWORD),
        ("rcMonitor", ctypes.wintypes.RECT),
        ("rcWork", ctypes.wintypes.RECT),
        ("dwFlags", ctypes.wintypes.DWORD),
    ]


def frame_message(address: int) -> bool:
    """Handle WM_NCCALCSIZE so the whole window stays ours to paint."""
    message = ctypes.wintypes.MSG.from_address(address)
    if message.message != 0x0083 or not message.wParam:
        return False
    user32 = ctypes.windll.user32
    if user32.IsZoomed(ctypes.c_void_p(message.hWnd)):
        # A maximised window hangs over the screen edges by its hidden frame.
        user32.MonitorFromWindow.restype = ctypes.c_void_p
        monitor = user32.MonitorFromWindow(ctypes.c_void_p(message.hWnd), 2)
        info = _MonitorInfo()
        info.cbSize = ctypes.sizeof(info)
        if user32.GetMonitorInfoW(ctypes.c_void_p(monitor), ctypes.byref(info)):
            area = ctypes.wintypes.RECT.from_address(message.lParam)
            work = info.rcWork
            area.left, area.top = work.left, work.top
            area.right, area.bottom = work.right, work.bottom
    return True


# ----------------------------------------------------------------------- glyphs
def _polyline(p: QPainter, *points: tuple[float, float]) -> None:
    path = QPainterPath(QPointF(*points[0]))
    for point in points[1:]:
        path.lineTo(QPointF(*point))
    p.drawPath(path)


def draw_glyph(
    p: QPainter, kind: str, color: QColor, center: QPointF, t: float = 0.0
) -> None:
    """Draw one icon from the app's 16 px, single-weight line set.

    ``t`` runs from 0 to 1 while the pointer rests on the icon. Each glyph
    answers with a small movement that hints at what it does.
    """
    p.save()
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.translate(center)
    pen = QPen(color, 1.35)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)

    if kind == "search":
        p.rotate(-14.0 * t)
        p.drawEllipse(QRectF(-5.6, -5.6, 8.8, 8.8))
        _polyline(p, (2.2, 2.2), (5.6, 5.6))
    elif kind == "copy":
        p.save()
        p.translate(0.7 * t, 0.7 * t)
        p.drawRoundedRect(QRectF(-2.4, -2.4, 8.0, 8.0), 1.8, 1.8)
        p.restore()
        p.translate(-0.7 * t, -0.7 * t)
        path = QPainterPath(QPointF(-2.6, 2.4))
        path.lineTo(-3.8, 2.4)
        path.quadTo(-5.6, 2.4, -5.6, 0.6)
        path.lineTo(-5.6, -3.8)
        path.quadTo(-5.6, -5.6, -3.8, -5.6)
        path.lineTo(0.6, -5.6)
        path.quadTo(2.4, -5.6, 2.4, -3.8)
        path.lineTo(2.4, -2.6)
        p.drawPath(path)
    elif kind == "trash":
        _polyline(p, (-4.3, -3.4), (-3.7, 5.8), (3.7, 5.8), (4.3, -3.4))
        # The lid opens around its left hinge.
        p.translate(-5.6, -3.6)
        p.rotate(-16.0 * t)
        p.translate(5.6, 3.6)
        _polyline(p, (-5.6, -3.6), (5.6, -3.6))
        _polyline(p, (-2.0, -3.8), (-2.0, -5.8), (2.0, -5.8), (2.0, -3.8))
    elif kind == "edit":
        p.translate(-0.6 * t, 0.6 * t)
        p.rotate(-8.0 * t)
        _polyline(
            p, (-5.4, 5.4), (-4.7, 2.3), (3.0, -5.4), (5.4, -3.0), (-2.3, 4.7), (-5.4, 5.4)
        )
    elif kind == "more":
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(color)
        spread = 4.8 + 0.9 * t
        for x in (-spread, 0.0, spread):
            p.drawEllipse(QPointF(x, 0.0), 1.2, 1.2)
    elif kind == "up":
        p.translate(0.0, -1.2 * t)
        _polyline(p, (-4.0, 2.0), (0.0, -2.0), (4.0, 2.0))
    elif kind == "down":
        p.translate(0.0, 1.2 * t)
        _polyline(p, (-4.0, -2.0), (0.0, 2.0), (4.0, -2.0))
    elif kind == "caret":
        p.rotate(180.0 * t)
        _polyline(p, (-3.0, -1.4), (0.0, 1.6), (3.0, -1.4))
    elif kind == "check":
        _polyline(p, (-4.2, 0.2), (-1.4, 3.0), (4.2, -3.2))
    elif kind == "min":
        p.translate(0.0, 2.0 * t)
        _polyline(p, (-4.5, 0.0), (4.5, 0.0))
    elif kind == "max":
        p.scale(1.0 + 0.12 * t, 1.0 + 0.12 * t)
        p.drawRoundedRect(QRectF(-4.5, -4.5, 9.0, 9.0), 1.2, 1.2)
    elif kind == "restore":
        p.scale(1.0 - 0.08 * t, 1.0 - 0.08 * t)
        p.drawRoundedRect(QRectF(-4.7, -2.3, 7.0, 7.0), 1.2, 1.2)
        _polyline(p, (-2.2, -4.7), (4.7, -4.7), (4.7, 2.2))
    elif kind == "close":
        p.rotate(90.0 * t)
        _polyline(p, (-4.2, -4.2), (4.2, 4.2))
        _polyline(p, (4.2, -4.2), (-4.2, 4.2))
    p.restore()


def check_icon(checked: bool) -> QIcon:
    pixmap = QPixmap(32, 32)
    pixmap.setDevicePixelRatio(2.0)
    pixmap.fill(Qt.GlobalColor.transparent)
    if checked:
        painter = QPainter(pixmap)
        draw_glyph(painter, "check", QColor(theme.TEXT), QPointF(8.0, 8.0))
        painter.end()
    return QIcon(pixmap)


def _alpha(color: str, opacity: float) -> QColor:
    result = QColor(color)
    result.setAlphaF(max(0.0, min(1.0, opacity)))
    return result


def _swap_opacity(t: float) -> tuple[float, float]:
    """Opacity of outgoing and incoming content: old leaves before new lands."""
    return max(0.0, 1.0 - 2.0 * t), max(0.0, min(1.0, (t - 0.25) / 0.75))


# ------------------------------------------------------------- picture effects
class Veil(QWidget):
    """A picture of how something just looked, fading to show what replaced it."""

    def __init__(self, host: QWidget, source: QWidget, drift: float) -> None:
        super().__init__(host)
        self._picture = source.grab()
        self._drift = drift
        self._shown = motion.Value(self, 1.0)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setGeometry(source.geometry() if source is not host else host.rect())
        self.show()
        self.raise_()

    @classmethod
    def over(
        cls, host: QWidget, source: QWidget | None = None, ms: int = motion.SLOW, drift: float = 0.0
    ) -> None:
        """Cover ``source`` with its current picture, then dissolve it."""
        source = source or host
        if not motion.enabled() or not source.isVisible() or host.window().isMinimized():
            return
        veil = cls(host, source, drift)
        veil._shown.to(0.0, ms, done=veil._finish)

    def _finish(self) -> None:
        self.hide()
        self.deleteLater()

    def paintEvent(self, _event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setOpacity(self._shown())
        p.drawPixmap(QPointF(0.0, -self._drift * (1.0 - self._shown())), self._picture)
        p.end()


class Ghost(QWidget):
    """Lets a popup fade out after Qt has already closed the real one."""

    _alive: set["Ghost"] = set()

    def __init__(self, source: QWidget) -> None:
        super().__init__(
            None,
            Qt.WindowType.ToolTip
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.NoDropShadowWindowHint
            | Qt.WindowType.WindowTransparentForInput
            | Qt.WindowType.WindowStaysOnTopHint,
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WidgetAttribute.WA_QuitOnClose, False)
        self._picture = source.grab()
        self._shown = motion.Value(self, 1.0)
        self.setGeometry(source.geometry())
        self.show()
        Ghost._alive.add(self)
        self._shown.to(0.0, motion.FAST, done=self._finish)

    def _finish(self) -> None:
        Ghost._alive.discard(self)
        self.hide()
        self.deleteLater()

    def paintEvent(self, _event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setOpacity(self._shown())
        p.drawPixmap(0, 0, self._picture)
        p.end()


class Scrim(QWidget):
    """Dims the window behind a dialog."""

    def __init__(self, host: QWidget) -> None:
        super().__init__(host)
        self._shown = motion.Value(self, 0.0)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setGeometry(host.rect())
        self.show()
        self.raise_()
        self._shown.to(1.0, motion.SLOW)

    def leave(self) -> None:
        self._shown.to(0.0, motion.BASE, done=self._finish)

    def _finish(self) -> None:
        self.hide()
        self.deleteLater()

    def paintEvent(self, _event) -> None:  # noqa: N802
        p = QPainter(self)
        strength = 0.45 if theme.IS_DARK else 0.22
        p.fillRect(self.rect(), _alpha("#000000", strength * self._shown()))
        p.end()


# ------------------------------------------------------------------------ text
class AnimatedLabel(QWidget):
    """Text that crossfades with a short rise whenever it changes."""

    def __init__(
        self,
        size: int = 13,
        color: str = "TEXT",
        weight: QFont.Weight = QFont.Weight.Normal,
        wrap: bool = False,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._font = ui_font(size, weight)
        self._color = color
        self._wrap = wrap
        self._text = self._old = ""
        self._swap = motion.Value(self, 1.0)
        policy = QSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Preferred)
        policy.setHeightForWidth(wrap)
        self.setSizePolicy(policy)

    def text(self) -> str:
        return self._text

    def setText(self, text: str, animate: bool = True) -> None:  # noqa: N802
        if text == self._text:
            return
        self._old, self._text = self._text, text
        self.setAccessibleName(text)
        self.updateGeometry()
        if not animate or not self.isVisible():
            self._swap.set(1.0)
            return
        self._swap.set(0.0)
        self._swap.to(1.0, 240)

    def set_style(self, color: str, weight: QFont.Weight) -> None:
        self._color = color
        self._font.setWeight(weight)
        self.updateGeometry()
        self.update()

    def enter(self, delay: int = 0) -> None:
        """Bring the current text in, as part of a sequence."""
        self._old = ""
        self._swap.set(0.0)
        self._swap.to(1.0, 340, delay=delay)

    def _flags(self) -> Qt.AlignmentFlag:
        if self._wrap:
            return (
                Qt.AlignmentFlag.AlignTop
                | Qt.AlignmentFlag.AlignLeft
                | Qt.TextFlag.TextWordWrap
            )
        return Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft

    def _measure(self, width: float) -> QRectF:
        bounds = QRectF(0.0, 0.0, max(1.0, width), 10000.0)
        return QFontMetricsF(self._font).boundingRect(
            bounds, int(self._flags().value), self._text or " "
        )

    def heightForWidth(self, width: int) -> int:  # noqa: N802
        return math.ceil(self._measure(width).height())

    def sizeHint(self) -> QSize:  # noqa: N802
        metrics = QFontMetricsF(self._font)
        width = metrics.horizontalAdvance(self._text) if self._text else 0.0
        if self._wrap:
            width = min(width, 420.0)
        height = self._measure(width).height() if self._wrap else metrics.height()
        return QSize(math.ceil(width) + 1, math.ceil(height))

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        return QSize(0, math.ceil(QFontMetricsF(self._font).height()))

    def paintEvent(self, _event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setFont(self._font)
        p.setPen(QColor(getattr(theme, self._color)))
        t = self._swap()
        area = QRectF(self.rect())
        leaving, arriving = _swap_opacity(t) if t < 1.0 else (0.0, 1.0)
        if self._old and leaving > 0.0:
            p.setOpacity(leaving)
            p.drawText(area.translated(0.0, -5.0 * t), int(self._flags().value), self._old)
        p.setOpacity(arriving)
        p.drawText(area.translated(0.0, 6.0 * (1.0 - t)), int(self._flags().value), self._text)
        p.end()


class RollingLabel(QWidget):
    """Single line where only the characters that changed roll into place.

    Digits share one width, so counters and clocks never shift sideways.
    """

    def __init__(
        self,
        size: int = 13,
        color: str = "TEXT",
        align_right: bool = False,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._font = ui_font(size)
        self._color = color
        self._align_right = align_right
        self._text = self._old = ""
        self._swap = motion.Value(self, 1.0, steps=7)

    def text(self) -> str:
        return self._text

    def setText(self, text: str) -> None:  # noqa: N802
        if text == self._text:
            return
        if not self._swap.running():
            # Fast updates join the roll in progress instead of restarting it.
            self._old = self._text
            if self.isVisible():
                self._swap.set(0.0)
                self._swap.to(1.0, 220)
        self._text = text
        self.setAccessibleName(text)
        self.updateGeometry()
        self.update()

    def _advances(self, text: str) -> list[float]:
        metrics = QFontMetricsF(self._font)
        digit = metrics.horizontalAdvance("0")
        return [digit if c.isdigit() else metrics.horizontalAdvance(c) for c in text]

    def sizeHint(self) -> QSize:  # noqa: N802
        height = QFontMetricsF(self._font).height()
        return QSize(math.ceil(sum(self._advances(self._text))) + 1, math.ceil(height) + 4)

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        return self.sizeHint()

    def paintEvent(self, _event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setFont(self._font)
        p.setPen(QColor(getattr(theme, self._color)))
        t = self._swap()
        leaving, arriving = _swap_opacity(t) if t < 1.0 else (0.0, 1.0)
        height = float(self.height())
        advances = self._advances(self._text)
        x = self.width() - sum(advances) if self._align_right else 0.0
        flags = int((Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignHCenter).value)
        for i, char in enumerate(self._text):
            cell = QRectF(x - 2.0, 0.0, advances[i] + 4.0, height)
            before = self._old[i] if i < len(self._old) else ""
            if t >= 1.0 or char == before:
                p.setOpacity(1.0)
                p.drawText(cell, flags, char)
            else:
                if before and leaving > 0.0:
                    p.setOpacity(leaving)
                    p.drawText(cell.translated(0.0, -8.0 * t), flags, before)
                p.setOpacity(arriving)
                p.drawText(cell.translated(0.0, 8.0 * (1.0 - t)), flags, char)
            x += advances[i]
        p.end()


# ------------------------------------------------------------------------- mark
class Mark(QWidget):
    """The product mark: three signal bars, which grow in on first show."""

    def __init__(self, size: int = 16, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedSize(size, size)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self._grown = motion.Value(self, 0.0)

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        if self._grown.target < 1.0:
            self._grown.to(1.0, 620, motion.SPRING, delay=120)

    def paintEvent(self, _event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(theme.TEXT))
        size = float(self.width())
        bar = size / 5.6
        gap = (size - 3 * bar) / 2
        for i, share in enumerate((0.5, 1.0, 0.7)):
            height = max(bar, min(size, size * share * self._grown()))
            p.drawRoundedRect(
                QRectF(i * (bar + gap), (size - height) / 2, bar, height), bar / 2, bar / 2
            )
        p.end()


# ----------------------------------------------------------------- level meter
class LevelMeter(QWidget):
    """A compact rolling audio-level meter.

    It opens when Vox starts listening and folds away afterwards; its timer
    only runs in between.
    """

    BARS = 12
    BAR_W = 2.0
    GAP = 3.0
    WIDTH = 58

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedSize(0, 18)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setAccessibleName("Audio level")
        self._levels: deque[float] = deque([0.0] * self.BARS, maxlen=self.BARS)
        self._pending = 0.0
        self._active = False
        self._open = motion.Value(self, 0.0, self._on_open)
        self._timer = QTimer(self)
        self._timer.setInterval(50)
        self._timer.timeout.connect(self._tick)
        self.hide()

    def _on_open(self) -> None:
        self.setFixedWidth(round(self.WIDTH * self._open()))
        self.update()

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        if self._active:
            self._timer.start()

    def hideEvent(self, event) -> None:  # noqa: N802
        super().hideEvent(event)
        self._timer.stop()

    def set_level(self, value: float) -> None:
        if self._active and value > self._pending:
            self._pending = value

    def set_active(self, active: bool) -> None:
        active = bool(active)
        if active == self._active:
            return
        self._active = active
        self._pending = 0.0
        if active:
            self._levels.extend([0.0] * self.BARS)
            self.show()
            self._open.to(1.0, motion.SLOW)
        else:
            self._timer.stop()
            self._open.to(0.0, motion.SLOW, done=self.hide)

    def _tick(self) -> None:
        self._levels.append(min(1.0, (self._pending ** 0.62) * 2.6))
        self._pending *= 0.25
        self.update()

    def paintEvent(self, _event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        opened = self._open()
        p.setOpacity(opened)
        middle = self.height() / 2
        for i, level in enumerate(self._levels):
            height = 2.0 + level * opened * (self.height() - 2.0)
            p.setBrush(_mix(theme.FAINT, theme.TEXT, level * 1.6))
            p.drawRoundedRect(
                QRectF(i * (self.BAR_W + self.GAP), middle - height / 2, self.BAR_W, height),
                1.0,
                1.0,
            )
        p.end()


class ProgressLine(QWidget):
    """Thin progress bar that unfolds, and glides between updates."""

    def __init__(self, padding: int = 0, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._padding = padding
        self._share = motion.Value(self, 0.0)
        self._open = motion.Value(self, 0.0, self._on_open)
        self.setFixedHeight(0)
        self.hide()

    def _on_open(self) -> None:
        self.setFixedHeight(round((4 + self._padding) * self._open()))
        self.update()

    def set_value(self, percent: float) -> None:
        if self.isHidden() or self._open.target < 1.0:
            self._share.set(percent / 100.0)
            self.show()
            self._open.to(1.0)
        else:
            self._share.to(percent / 100.0, 400)

    def fold(self) -> None:
        self._open.to(0.0, done=self.hide)

    def paintEvent(self, _event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setOpacity(self._open())
        track = QRectF(0.0, self.height() - 4.0, self.width(), 4.0)
        p.setBrush(QColor(theme.ELEMENT_ACTIVE))
        p.drawRoundedRect(track, 2, 2)
        if self._share() > 0.0:
            track.setWidth(max(4.0, track.width() * self._share()))
            p.setBrush(QColor(theme.TEXT))
            p.drawRoundedRect(track, 2, 2)
        p.end()


# ------------------------------------------------------------------ fade menu
class FadeMenu(QMenu):
    """Rounded menu that slides out of its button and fades away on close."""

    def __init__(
        self, parent: QWidget | None = None, title: str = "", slide: tuple[int, int] = (0, -8)
    ) -> None:
        super().__init__(title, parent)
        self.setWindowFlags(
            self.windowFlags()
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.NoDropShadowWindowHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.slide = slide
        self._home = QPoint()
        self._shown = motion.Value(self, 1.0, self._apply)

    def add_choice(self, text: str, checked: bool, handler):
        """Add a checkable entry that uses the app's own tick."""
        action = self.addAction(check_icon(checked), text)
        action.setCheckable(True)
        action.setChecked(checked)
        action.triggered.connect(handler)
        return action

    def add_heading(self, text: str) -> None:
        action = self.addAction(text)
        action.setEnabled(False)
        action.setFont(ui_font(12))

    def _apply(self) -> None:
        away = 1.0 - self._shown()
        self.setWindowOpacity(max(0.0, min(1.0, self._shown())))
        self.move(self._home + QPoint(round(self.slide[0] * away), round(self.slide[1] * away)))

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        self._home = self.pos()
        if motion.enabled():
            self._shown.set(0.0)
            self._shown.to(1.0, 170)

    def hideEvent(self, event) -> None:  # noqa: N802
        if motion.enabled() and self._shown() > 0.5:
            Ghost(self)
        super().hideEvent(event)


# ------------------------------------------------------------------- pressable
def _focus_ring(p: QPainter, w: float, h: float, radius: float = 7.0) -> None:
    p.setPen(QPen(QColor(theme.MUTED), 1.0))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawRoundedRect(QRectF(0.5, 0.5, w - 1, h - 1), radius, radius)


class Pressable(QPushButton):
    """Shared feel of every control: it appears softly, warms up under the
    pointer, gives under a press and springs back."""

    SHRINK = 0.05

    def __init__(self, text: str = "", parent: QWidget | None = None) -> None:
        super().__init__(text, parent)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.slide = (0.0, 0.0)
        self._appear = motion.Value(self, 1.0)
        self._hover = motion.Value(self, 0.0)
        self._press = motion.Value(self, 0.0)
        self._ready = motion.Value(self, 1.0)
        self.pressed.connect(self._on_pressed)
        self.released.connect(self._on_released)

    def _on_pressed(self) -> None:
        self._press.to(1.0, 80)

    def _on_released(self) -> None:
        if motion.enabled():
            # Even a very quick click is felt.
            self._press.set(max(self._press(), 0.8))
        self._press.to(0.0, 260, motion.SPRING)

    def appear(self) -> None:
        self.show()
        if motion.enabled():
            self._appear.set(0.0)
            self._appear.to(1.0)

    def vanish(self) -> None:
        self._appear.to(0.0, motion.FAST, done=self.hide)

    def enterEvent(self, event) -> None:  # noqa: N802
        super().enterEvent(event)
        if self.isEnabled():
            self._hover.to(1.0, 160)

    def leaveEvent(self, event) -> None:  # noqa: N802
        super().leaveEvent(event)
        self._hover.to(0.0, 220)

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        if not event.spontaneous() and motion.enabled():
            self._appear.set(0.0)
            self._appear.to(1.0, 220)

    def hideEvent(self, event) -> None:  # noqa: N802
        super().hideEvent(event)
        if not event.spontaneous():
            self._hover.set(0.0)
            self._press.set(0.0)
            self._appear.set(1.0)

    def changeEvent(self, event) -> None:  # noqa: N802
        super().changeEvent(event)
        if event.type() == QEvent.Type.EnabledChange and hasattr(self, "_ready"):
            self._ready.to(1.0 if self.isEnabled() else 0.0)
            hovered = self.isEnabled() and self.underMouse()
            self._hover.to(1.0 if hovered else 0.0)

    def _begin(self) -> tuple[QPainter, float, float]:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = float(self.width()), float(self.height())
        appear = self._appear()
        away = 1.0 - appear
        scale = (1.0 - self.SHRINK * self._press()) * (0.94 + 0.06 * appear)
        p.setOpacity(max(0.0, min(1.0, appear)))
        p.translate(w / 2 + self.slide[0] * away, h / 2 + self.slide[1] * away)
        p.scale(scale, scale)
        p.translate(-w / 2, -h / 2)
        return p, w, h

    def _tint(self, p: QPainter, w: float, h: float, base: float = 0.0) -> None:
        """Hover and press background of controls that have none at rest."""
        amount = max(base, self._hover(), self._press())
        if amount > 0.0:
            color = _mix(theme.ELEMENT_HOVER, theme.ELEMENT_ACTIVE, self._press())
            color.setAlphaF(max(0.0, min(1.0, amount)))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(color)
            p.drawRoundedRect(QRectF(0, 0, w, h), 7, 7)


# --------------------------------------------------------------------- buttons
class Button(Pressable):
    """Text button: ``plain``, ``primary``, ``quiet`` or ``floating``."""

    def __init__(self, text: str, kind: str = "plain", parent: QWidget | None = None) -> None:
        super().__init__("", parent)
        self._kind = kind
        self._label = text
        self._old = ""
        self._font = ui_font(13, QFont.Weight.Medium)
        self._swap = motion.Value(self, 1.0)
        self._width = motion.Value(self, 0.0, self._on_width)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.setAccessibleName(text)
        self._width.set(self._target_width())

    def text(self) -> str:
        return self._label

    def setText(self, text: str) -> None:  # noqa: N802
        if text == self._label:
            return
        self._old, self._label = self._label, text
        self.setAccessibleName(text)
        self._width.to(self._target_width())
        if self.isVisible():
            self._swap.set(0.0)
        self._swap.to(1.0, 240)

    def _on_width(self) -> None:
        self.updateGeometry()
        self.update()

    def _target_width(self) -> float:
        padding = 20 if self._kind == "quiet" else 28
        return QFontMetricsF(self._font).horizontalAdvance(self._label) + padding

    def sizeHint(self) -> QSize:  # noqa: N802
        return QSize(math.ceil(self._width()), 32)

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        return self.sizeHint()

    def _draw_label(self, p: QPainter, area: QRectF, ink: QColor) -> None:
        p.save()
        p.setClipRect(area)
        p.setFont(self._font)
        p.setPen(ink)
        base, t = p.opacity(), self._swap()
        leaving, arriving = _swap_opacity(t) if t < 1.0 else (0.0, 1.0)
        flags = int(Qt.AlignmentFlag.AlignCenter.value)
        if self._old and leaving > 0.0:
            p.setOpacity(base * leaving)
            p.drawText(area.translated(0.0, -9.0 * t), flags, self._old)
        p.setOpacity(base * arriving)
        p.drawText(area.translated(0.0, 9.0 * (1.0 - t)), flags, self._label)
        p.restore()

    def paintEvent(self, _event) -> None:  # noqa: N802
        p, w, h = self._begin()
        hover, press, ready = self._hover(), max(0.0, self._press()), self._ready()
        border: QPen | Qt.PenStyle = Qt.PenStyle.NoPen
        ink = _mix(theme.FAINT, theme.TEXT, ready)
        if self._kind == "quiet":
            self._tint(p, w, h)
            ink = _mix(theme.FAINT, _mix(theme.MUTED, theme.TEXT, hover), ready)
        else:
            if self._kind == "primary":
                fill = _mix(theme.SOLID, theme.SOLID_HOVER, hover)
                fill = _mix(fill, theme.SOLID_ACTIVE, press)
                fill = _mix(theme.ELEMENT, fill, ready)
                ink = _mix(theme.FAINT, theme.SOLID_INK, ready)
            else:
                rest = theme.POPUP if self._kind == "floating" else theme.ELEMENT
                fill = _mix(rest, theme.ELEMENT_HOVER, hover)
                fill = _mix(fill, theme.ELEMENT_ACTIVE, press)
            if self._kind == "floating":
                border = QPen(QColor(theme.BORDER_STRONG), 1.0)
            p.setPen(border)
            p.setBrush(fill)
            p.drawRoundedRect(QRectF(0.5, 0.5, w - 1, h - 1), 7, 7)
        if self.hasFocus():
            if self._kind == "primary":
                p.setPen(QPen(ink, 1.0))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawRoundedRect(QRectF(3.0, 3.0, w - 6, h - 6), 5, 5)
            else:
                _focus_ring(p, w, h)
        self._draw_label(p, QRectF(0, 0, w, h), ink)
        p.end()


class StartButton(Button):
    """Primary action. It melts from solid to outline while Vox is listening,
    and shows a spinner while the speech model loads."""

    SHRINK = 0.035

    def __init__(self, text: str = "Start listening", parent: QWidget | None = None) -> None:
        super().__init__(text, "primary", parent)
        self._font = ui_font(13, QFont.Weight.DemiBold)
        self.setFixedSize(142, 36)
        self._live = motion.Value(self, 0.0)
        self._busy = motion.Value(self, 0.0)
        self._spin = QVariantAnimation(self)
        self._spin.setStartValue(0.0)
        self._spin.setEndValue(360.0)
        self._spin.setDuration(900)
        self._spin.setLoopCount(-1)
        self._spin.valueChanged.connect(lambda _value: self.update())

    def set_listening(self, listening: bool) -> None:
        self._live.to(1.0 if listening else 0.0, motion.SLOW)

    def set_busy(self, busy: bool) -> None:
        if busy and motion.enabled():
            self._spin.start()
        self._busy.to(1.0 if busy else 0.0, done=None if busy else self._spin.stop)

    def paintEvent(self, _event) -> None:  # noqa: N802
        p, w, h = self._begin()
        hover, press, ready = self._hover(), max(0.0, self._press()), self._ready()
        live = self._live()
        solid = _mix(_mix(theme.SOLID, theme.SOLID_HOVER, hover), theme.SOLID_ACTIVE, press)
        quiet = _mix(_mix(theme.ELEMENT, theme.ELEMENT_HOVER, hover), theme.ELEMENT_ACTIVE, press)
        fill = _mix(theme.ELEMENT, _mix(solid, quiet, live), ready)
        ink = _mix(theme.FAINT, _mix(theme.SOLID_INK, theme.TEXT, live), ready)
        p.setPen(QPen(_mix(fill, theme.BORDER_STRONG, live), 1.0))
        p.setBrush(fill)
        p.drawRoundedRect(QRectF(0.5, 0.5, w - 1, h - 1), 8, 8)
        if self.hasFocus():
            # Inset ring so it stays visible on the solid fill.
            p.setPen(QPen(ink, 1.0))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(QRectF(3.0, 3.0, w - 6, h - 6), 5.5, 5.5)

        lead = 18.0 * live
        self._draw_label(p, QRectF(lead, 0, w - lead, h), ink)
        if live > 0.01:
            text = QFontMetricsF(self._font).horizontalAdvance(self._label)
            center = QPointF((w - text - 9.0) / 2, h / 2)
            busy, base = self._busy(), p.opacity()
            if busy < 1.0:
                size = 9.0 * live * (1.0 - busy)
                p.setOpacity(base * live * (1.0 - busy))
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(ink)
                p.drawRoundedRect(
                    QRectF(center.x() - size / 2, center.y() - size / 2, size, size), 2, 2
                )
            if busy > 0.0:
                p.setOpacity(base * live * busy)
                pen = QPen(ink, 1.6)
                pen.setCapStyle(Qt.PenCapStyle.RoundCap)
                p.setPen(pen)
                p.setBrush(Qt.BrushStyle.NoBrush)
                angle = float(self._spin.currentValue() or 0.0)
                p.drawArc(
                    QRectF(center.x() - 5, center.y() - 5, 10, 10), int(-angle * 16), 250 * 16
                )
        p.end()


class IconButton(Pressable):
    """Borderless vector icon used for every secondary action."""

    SHRINK = 0.1

    def __init__(
        self,
        kind: str,
        tooltip: str,
        size: tuple[int, int] = (32, 32),
        parent: QWidget | None = None,
    ) -> None:
        super().__init__("", parent)
        self._kind = self._glyph = self._old = kind
        self._swap = motion.Value(self, 1.0)
        self._active = motion.Value(self, 0.0)
        self._revert = QTimer(self)
        self._revert.setSingleShot(True)
        self._revert.timeout.connect(lambda: self._show_glyph(self._kind))
        self.setFixedSize(*size)
        self.set_label(tooltip)

    def set_label(self, tooltip: str) -> None:
        self.setToolTip(tooltip)
        self.setAccessibleName(tooltip)

    def _show_glyph(self, kind: str) -> None:
        if kind == self._glyph:
            return
        self._old, self._glyph = self._glyph, kind
        if self.isVisible():
            self._swap.set(0.0)
        self._swap.to(1.0, 240)

    def set_kind(self, kind: str) -> None:
        self._kind = kind
        self._revert.stop()
        self._show_glyph(kind)

    def confirm(self) -> None:
        """Turn into a tick for a moment: the action worked."""
        self._show_glyph("check")
        self._revert.start(1100)

    def set_active(self, active: bool) -> None:
        """Stay lit while the thing this icon opened is on screen."""
        self._active.to(1.0 if active else 0.0)

    def paintEvent(self, _event) -> None:  # noqa: N802
        p, w, h = self._begin()
        self._tint(p, w, h, self._active())
        if self.hasFocus():
            _focus_ring(p, w, h)
        lit = max(self._hover(), self._active())
        color = _mix(theme.MUTED, theme.TEXT, lit)
        base = p.opacity() * (0.45 + 0.55 * self._ready())
        t = self._swap()
        leaving, arriving = _swap_opacity(t) if t < 1.0 else (0.0, 1.0)
        for kind, opacity, scale in (
            (self._old, leaving, 1.0 - 0.4 * t),
            (self._glyph, arriving, 0.6 + 0.4 * t),
        ):
            if opacity <= 0.0:
                continue
            p.save()
            p.setOpacity(base * opacity)
            p.translate(w / 2, h / 2)
            p.scale(scale, scale)
            draw_glyph(p, kind, color, QPointF(0, 0), self._hover())
            p.restore()
        p.end()


# ---------------------------------------------------------------------- select
class MenuSelect(Pressable):
    """Quiet labelled picker, e.g. ``Language  English``, that opens a menu.

    It follows the parts of the QComboBox interface the window relies on.
    """

    currentIndexChanged = Signal(int)
    about_to_open = Signal()

    PAD = 10.0
    SHRINK = 0.025

    def __init__(
        self, caption: str, max_value_width: int = 180, parent: QWidget | None = None
    ) -> None:
        super().__init__("", parent)
        self._caption = caption
        self._max_value_width = max_value_width
        self._items: list[tuple[str, object, str]] = []
        self._headings: dict[int, str] = {}
        self._index = -1
        self._menu: FadeMenu | None = None
        self._display = self._old = ""
        self._swap = motion.Value(self, 1.0)
        self._opened = motion.Value(self, 0.0)
        self._width = motion.Value(self, 0.0, self._on_width)
        self._settle_timer = QTimer(self)
        self._settle_timer.setSingleShot(True)
        self._settle_timer.timeout.connect(self._settle)
        self.setFixedHeight(32)
        self.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
        self.clicked.connect(self.open_menu)

    # -- items
    def addItem(self, text: str, data=None, hint: str = "") -> None:  # noqa: N802
        self._items.append((text, data, hint))
        if self._index < 0:
            self._index = 0
        self._sync()

    def add_heading(self, text: str) -> None:
        self._headings[len(self._items)] = text

    def clear(self) -> None:
        self._items.clear()
        self._headings.clear()
        self._index = -1
        self._sync()

    def count(self) -> int:
        return len(self._items)

    def findData(self, data) -> int:  # noqa: N802
        for index, item in enumerate(self._items):
            if item[1] == data:
                return index
        return -1

    def currentIndex(self) -> int:  # noqa: N802
        return self._index

    def currentData(self):  # noqa: N802
        return self._items[self._index][1] if self._index >= 0 else None

    def currentText(self) -> str:  # noqa: N802
        return self._items[self._index][0] if self._index >= 0 else ""

    def setCurrentIndex(self, index: int) -> None:  # noqa: N802
        if not 0 <= index < len(self._items) or index == self._index:
            return
        self._index = index
        self._sync()
        self.currentIndexChanged.emit(index)

    def _sync(self) -> None:
        self.setAccessibleName(f"{self._caption}: {self.currentText()}")
        self.setToolTip(self.currentText())
        if self.isVisible():
            # Rebuilding the list passes through other values; show the result.
            self._settle_timer.start(0)
        else:
            self._settle()

    def _settle(self) -> None:
        text = self.currentText()
        if text == self._display:
            return
        self._old, self._display = self._display, text
        self._width.to(self._value_width(), 240)
        if self.isVisible():
            self._swap.set(0.0)
        self._swap.to(1.0, 260)

    # -- menu
    def open_menu(self) -> None:
        self.about_to_open.emit()
        menu = FadeMenu(self, slide=(0, 10))
        menu.setToolTipsVisible(True)
        current = None
        for index, (text, _data, hint) in enumerate(self._items):
            if index in self._headings:
                if index:
                    menu.addSeparator()
                menu.add_heading(self._headings[index])
            action = menu.add_choice(
                text,
                index == self._index,
                lambda _checked=False, i=index: self.setCurrentIndex(i),
            )
            if hint and hint != text:
                action.setToolTip(hint)
            if index == self._index:
                current = action
        menu.setMinimumWidth(max(200, self.width()))
        menu.aboutToHide.connect(self._on_menu_hide)
        self._menu = menu
        self._opened.to(1.0)

        # The pickers live at the bottom of the window, so open upwards.
        height = menu.sizeHint().height()
        target = self.mapToGlobal(QPoint(0, -height - 6))
        screen = self.screen()
        if screen is not None and target.y() < screen.availableGeometry().top():
            target = self.mapToGlobal(QPoint(0, self.height() + 6))
            menu.slide = (0, -10)
        menu.popup(target)
        if current is not None:
            menu.setActiveAction(current)

    def _on_menu_hide(self) -> None:
        self._opened.to(0.0)
        if self._menu is not None:
            self._menu.deleteLater()
            self._menu = None

    # -- painting
    def _on_width(self) -> None:
        self.updateGeometry()
        self.update()

    def _value_width(self) -> float:
        advance = QFontMetricsF(ui_font(13)).horizontalAdvance(self._display)
        return min(advance + 1.0, float(self._max_value_width))

    def _frame_width(self) -> float:
        return self.PAD * 2 + QFontMetricsF(ui_font(13)).horizontalAdvance(self._caption) + 23

    def sizeHint(self) -> QSize:  # noqa: N802
        return QSize(math.ceil(self._frame_width() + self._width()), 32)

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        return QSize(math.ceil(self._frame_width() + min(self._width(), 70.0)), 32)

    def paintEvent(self, _event) -> None:  # noqa: N802
        p, w, h = self._begin()
        self._tint(p, w, h, self._opened())
        if self.hasFocus():
            _focus_ring(p, w, h)

        font = ui_font(13)
        metrics = QFontMetricsF(font)
        p.setFont(font)
        flags = int((Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft).value)
        ready, base = self._ready(), p.opacity()
        x = self.PAD
        caption = metrics.horizontalAdvance(self._caption)
        p.setPen(_mix(theme.FAINT, theme.MUTED, ready))
        p.drawText(QRectF(x, 0, caption + 2, h), flags, self._caption)
        x += caption + 7
        room = max(0.0, w - x - self.PAD - 16)

        t = self._swap()
        leaving, arriving = _swap_opacity(t) if t < 1.0 else (0.0, 1.0)
        p.setPen(_mix(theme.MUTED, theme.TEXT, ready))
        for text, opacity, offset in (
            (self._old, leaving, -8.0 * t),
            (self._display, arriving, 8.0 * (1.0 - t)),
        ):
            if text and opacity > 0.0:
                p.setOpacity(base * opacity)
                value = metrics.elidedText(text, Qt.TextElideMode.ElideRight, room + 1)
                p.drawText(QRectF(x, offset, room + 2, h), flags, value)
        p.setOpacity(base)
        if self._items:
            color = _mix(theme.FAINT, theme.MUTED, ready)
            draw_glyph(p, "caret", color, QPointF(w - self.PAD - 3, h / 2), self._opened())
        p.end()


# ----------------------------------------------------------------------- toast
class Toast(QLabel):
    """Transient confirmation floating above the control bar."""

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setObjectName("toast")
        self._anchor: QWidget | None = None
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self._effect = QGraphicsOpacityEffect(self)
        self._effect.setOpacity(0.0)
        self.setGraphicsEffect(self._effect)
        self._home = QPoint()
        self._shown = motion.Value(self, 0.0, self._apply)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._dismiss)
        self.hide()

    def set_anchor(self, widget: QWidget) -> None:
        """Float just above the lower edge of ``widget``."""
        self._anchor = widget

    def _apply(self) -> None:
        shown = self._shown()
        self._effect.setOpacity(max(0.0, min(1.0, shown)))
        self.move(self._home + QPoint(0, round(12 * (1.0 - shown))))

    def show_message(self, text: str, msec: int = 1700) -> None:
        parent = self.parentWidget()
        limit = max(240, min(520, parent.width() - 48))
        # Let unbroken paths / tracebacks wrap instead of stretching off-screen.
        display = re.sub(r"(\S{36})", "\\1\u200b", text)
        self.setWordWrap(False)
        self.setMinimumWidth(0)
        self.setMaximumWidth(16777215)
        self.setText(display)
        if self.sizeHint().width() > limit:
            self.setWordWrap(True)
            self.setFixedWidth(limit)
        self.adjustSize()
        bottom = parent.height()
        if self._anchor is not None:
            bottom = self._anchor.mapTo(parent, QPoint(0, self._anchor.height())).y()
        self._home = QPoint(
            max(12, (parent.width() - self.width()) // 2),
            max(12, bottom - self.height() - 16),
        )
        self.raise_()
        self.show()
        if motion.enabled():
            # A new message replaces the old one with its own small entrance.
            self._shown.set(min(self._shown(), 0.35))
        self._shown.to(1.0, 300, motion.SPRING)
        self._timer.start(msec)

    def _dismiss(self) -> None:
        self._shown.to(0.0, 170, motion.IN, done=self.hide)


# ------------------------------------------------------------------ transcript
_RTL_CHARS = re.compile(r"[\u0590-\u08FF\uFB1D-\uFDFF\uFE70-\uFEFF]")
_WORD_RE = re.compile(r"[\w\u200c'’-]+", re.UNICODE)

_RTL_LINE_HEIGHT = 152
_LTR_LINE_HEIGHT = 158
_PARAGRAPH_TOP_MARGIN = 18
_TOKEN_FADE_S = 0.30
_COMMIT_FADE_S = 0.22
_TEXT_FADE_S = 0.17

# Reading column: about 70 characters wide, with room beside it for actions.
_COLUMN_EM = 38
_DOC_MARGIN = 28
_MIN_SIDE = 48


def _stamp(seconds: float) -> str:
    seconds = max(0, int(seconds))
    return f"{seconds // 60:02d}:{seconds % 60:02d}"


def _word_total(text: str) -> int:
    return len(_WORD_RE.findall(text))


class TranscriptView(QTextEdit):
    """Append-only transcript with a live (partial) block at the end."""

    copied = Signal(str)
    changed = Signal()
    block_copied = Signal(str)
    block_edit_requested = Signal(int, str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("transcript")
        self.setReadOnly(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setAcceptRichText(False)
        self.setWordWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
        self.document().setDocumentMargin(_DOC_MARGIN)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        # Without keyboard selection Qt draws no text cursor of its own, and the
        # arrow and page keys scroll. Ctrl+A and Ctrl+C keep working.
        self.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.viewport().setAutoFillBackground(False)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self._menu)
        self.setMouseTracking(True)
        self.viewport().setMouseTracking(True)
        self._placeholder: QWidget | None = None

        # Per-paragraph actions sit in the margin, never on top of the words.
        self._hover_copy = IconButton("copy", "Copy paragraph", (28, 28), self)
        self._hover_edit = IconButton("edit", "Edit paragraph", (28, 28), self)
        self._hover_copy.hide()
        self._hover_edit.hide()
        self._hover_copy.clicked.connect(self._copy_hovered)
        self._hover_edit.clicked.connect(self._edit_hovered)
        self._hover_index = -1
        self._hover_geometry: tuple[int, int] | None = None

        self._font_size = 17
        self._timestamps = False
        self._committed_len = 0
        self._partial_active = False
        self._active_final = False
        self._partial_text = ""
        self._partial_from = 0.0
        # ``_blocks`` holds paragraphs that are fully displayed; the accepted
        # list is the logical transcript and is updated as soon as a final
        # arrives so the engine prompt, copy, export and undo never lag behind
        # the typewriter reveal.
        self._blocks: list[tuple[str, float]] = []
        self._accepted_blocks: list[tuple[str, float]] = []
        self._final_queue: deque[tuple[str, float]] = deque()
        self._pending_partial: tuple[str, float] | None = None
        self._committed_words = 0
        self._partial_words = 0
        self._stick = True
        self._auto_scrolling = False
        self._animated = True
        self._batching = False

        # Incremental formatting animation state. Every text effect (live
        # word fades, commit tween, block fade) runs through ONE timer and one
        # edit block per frame instead of dozens of per-word animations.
        self._anim_timer = QTimer(self)
        self._anim_timer.setInterval(33)
        self._anim_timer.timeout.connect(self._anim_tick)
        self._fade_tokens: list[tuple[int, int, float]] = []
        self._commit_tweens: list[tuple[int, int, float]] = []
        self._text_tween: tuple[int, int, QColor, float] | None = None
        self._text_range: tuple[int, int, QColor] | None = None

        self._scroll_anim: QPropertyAnimation | None = None
        self._live_target = ""
        self._live_pending = ""
        self._live_pending_words = 0
        self._final_queue_words = 0
        self._pending_partial_words = 0
        self._live_start_pos = 0
        self._live_styled = False
        self._live_rtl = False
        self._live_block_number = -1
        self._partial_color = QColor(theme.TEXT_DIM)

        self._reveal_timer = QTimer(self)
        self._reveal_timer.setInterval(58)
        self._reveal_timer.timeout.connect(self._reveal_tick)
        self._caret = motion.Value(self, 1.0, self._repaint_caret, steps=5)
        self._caret_timer = QTimer(self)
        self._caret_timer.setInterval(560)
        self._caret_timer.timeout.connect(self._blink)

        self._final_fmt = QTextCharFormat()
        self._partial_fmt = QTextCharFormat()
        self._stamp_fmt = QTextCharFormat()
        self._apply_typography()

        # "Jump to latest" pill appears when the reader scrolls up.
        self._jump = Button("Jump to latest", "floating", self.viewport())
        self._jump.slide = (0.0, 10.0)
        self._jump.setToolTip("Scroll to the newest text")
        self._jump.hide()
        self._jump_shown = False
        self._flash = motion.Value(self, 0.0, self.viewport().update)
        self._flash_index = -1
        self._jump.clicked.connect(self._jump_latest)

        self.verticalScrollBar().valueChanged.connect(self._on_scroll)

    # ------------------------------------------------------------------ setup
    def _apply_typography(self) -> None:
        body = ui_font(self._font_size)
        body.setWeight(QFont.Weight.Normal)
        self.document().setDefaultFont(body)

        self._final_fmt = QTextCharFormat()
        self._final_fmt.setForeground(QColor(theme.TEXT))
        self._final_fmt.setFont(body)

        self._partial_fmt = QTextCharFormat()
        self._partial_fmt.setForeground(QColor(self._partial_color))
        self._partial_fmt.setFont(body)

        small = ui_font(max(11, self._font_size - 5))
        self._stamp_fmt = QTextCharFormat()
        self._stamp_fmt.setForeground(QColor(theme.MUTED))
        self._stamp_fmt.setFont(small)

    def set_font_size(self, size: int) -> None:
        if size == self._font_size:
            return
        blocks = self.blocks()
        partial = self.partial_state()
        Veil.over(self, self.viewport(), motion.BASE)
        self._font_size = size
        self._apply_typography()
        self._fit_column()
        self.restore(blocks, partial)

    def refresh_theme(self) -> None:
        """Repaint existing text after the palette changed."""
        blocks = self.blocks()
        partial = self.partial_state()
        self._partial_color = QColor(theme.TEXT_DIM)
        self._apply_typography()
        self.restore(blocks, partial)

    def set_placeholder(self, widget: QWidget) -> None:
        """Show ``widget`` where the first paragraph will appear."""
        widget.setParent(self)
        self._placeholder = widget
        self._fit_column()

    def _fit_column(self) -> None:
        column = self._font_size * _COLUMN_EM + 2 * _DOC_MARGIN
        side = max(_MIN_SIDE, (self.width() - column) // 2)
        if self.viewportMargins().left() != side:
            self.setViewportMargins(side, 0, side, 0)
        # Qt skips this relayout while the window is still hidden.
        self.document().setTextWidth(self.viewport().width())
        if self._placeholder is not None:
            self._placeholder.setGeometry(
                side + _DOC_MARGIN,
                _DOC_MARGIN,
                max(0, self.width() - 2 * (side + _DOC_MARGIN)),
                max(0, self.height() - 2 * _DOC_MARGIN),
            )

    def set_timestamps(self, enabled: bool) -> None:
        self._timestamps = enabled

    def set_animated(self, animated: bool) -> None:
        self._animated = bool(animated)
        if not self._animated:
            had_work = (
                self._partial_active
                or bool(self._final_queue)
                or self._pending_partial is not None
            )
            self._stop_token_anims(finalize=False)
            self._stop_commit_anim()
            self._stop_text_animation()
            self._reveal_timer.stop()
            if self._partial_active:
                self._fill_active_instant()
                if self._active_final:
                    self._finish_active_final(animate=False)
            self._start_next_typing()
            self._reveal_timer.stop()
            if self._stick:
                self._to_bottom()
            if self._scroll_anim is not None:
                self._scroll_anim.stop()
            self._caret_timer.stop()
            self._caret.set(1.0)
            if had_work:
                self.viewport().update()
                self.changed.emit()
        else:
            if self._partial_active:
                if not self._caret_timer.isActive():
                    self._caret_timer.start()
                self._arm_reveal()
            elif self._final_queue or self._pending_partial is not None:
                self._start_next_typing()

    # ----------------------------------------------------------- text helpers
    @staticmethod
    def _make_block_format(rtl: bool, first: bool) -> QTextBlockFormat:
        fmt = QTextBlockFormat()
        height = QTextBlockFormat.LineHeightTypes.ProportionalHeight.value
        fmt.setLayoutDirection(
            Qt.LayoutDirection.RightToLeft if rtl else Qt.LayoutDirection.LeftToRight
        )
        fmt.setAlignment(
            (Qt.AlignmentFlag.AlignRight if rtl else Qt.AlignmentFlag.AlignLeft)
            | Qt.AlignmentFlag.AlignAbsolute
        )
        fmt.setLineHeight(_RTL_LINE_HEIGHT if rtl else _LTR_LINE_HEIGHT, height)
        fmt.setTopMargin(0 if first else _PARAGRAPH_TOP_MARGIN)
        return fmt

    def _style_block(self, block) -> None:
        rtl = bool(_RTL_CHARS.search(block.text()))
        fmt = self._make_block_format(rtl, block.blockNumber() == 0)
        QTextCursor(block).setBlockFormat(fmt)

    def _style_all_blocks(self) -> None:
        block = self.document().firstBlock()
        while block.isValid():
            self._style_block(block)
            block = block.next()

    def _format_live_block(self) -> None:
        block = self.document().lastBlock()
        if not block.isValid():
            return
        rtl = bool(_RTL_CHARS.search(block.text()))
        number = block.blockNumber()
        if (
            self._live_styled
            and rtl == self._live_rtl
            and number == self._live_block_number
        ):
            return
        self._style_block(block)
        self._live_rtl = rtl
        self._live_block_number = number
        self._live_styled = True

    def _merge_fg(
        self, cursor: QTextCursor, start: int, length: int, color: QColor
    ) -> None:
        if length <= 0 or start < 0:
            return
        if start + length > cursor.document().characterCount():
            return
        cursor.setPosition(start)
        cursor.setPosition(start + length, QTextCursor.MoveMode.KeepAnchor)
        fmt = QTextCharFormat()
        fmt.setForeground(color)
        cursor.mergeCharFormat(fmt)

    def _paint_solid(self, start: int, length: int, color: QColor) -> None:
        if length <= 0 or start < 0:
            return
        if start + length > self.document().characterCount():
            return
        cursor = QTextCursor(self.document())
        self._merge_fg(cursor, start, length, QColor(color))

    # ---------------------------------------------------------- animation core
    def _ensure_anim_timer(self) -> None:
        if not self._anim_timer.isActive():
            self._anim_timer.start()

    def _maybe_stop_anim_timer(self) -> None:
        if (
            not self._fade_tokens
            and not self._commit_tweens
            and self._text_tween is None
        ):
            self._anim_timer.stop()

    def _anim_tick(self) -> None:
        now = time.monotonic()
        doc = self.document()
        doc_len = doc.characterCount()
        edit = QTextCursor(doc)
        edit.beginEditBlock()

        active_tokens: list[tuple[int, int, float]] = []
        for start, length, t0 in self._fade_tokens:
            progress = (now - t0) / _TOKEN_FADE_S
            if progress >= 1.0:
                color = QColor(self._partial_color)
            else:
                color = QColor(self._partial_color)
                color.setAlphaF(0.08 + 0.92 * _ease_out_cubic(progress))
                active_tokens.append((start, length, t0))
            self._merge_fg(edit, start, length, color)
        self._fade_tokens = active_tokens

        active_commits: list[tuple[int, int, float]] = []
        for start, length, t0 in self._commit_tweens:
            progress = (now - t0) / _COMMIT_FADE_S
            if progress >= 1.0 or start + length > doc_len:
                self._merge_fg(edit, start, length, QColor(theme.TEXT))
            else:
                color = _mix(
                    self._partial_color, QColor(theme.TEXT), _ease_out_cubic(progress)
                )
                self._merge_fg(edit, start, length, color)
                active_commits.append((start, length, t0))
        self._commit_tweens = active_commits

        if self._text_tween is not None:
            start, length, base, t0 = self._text_tween
            progress = (now - t0) / _TEXT_FADE_S
            if progress >= 1.0 or start + length > doc_len:
                self._merge_fg(edit, start, length, base)
                self._text_tween = None
                self._text_range = None
            else:
                tinted = QColor(base)
                tinted.setAlphaF(0.35 + 0.65 * _ease_out_cubic(progress))
                self._merge_fg(edit, start, length, tinted)

        edit.endEditBlock()
        self._maybe_stop_anim_timer()

    def _stop_token_anims(self, finalize: bool = True) -> None:
        self._fade_tokens.clear()
        if finalize and self._partial_active and self._partial_text:
            self._paint_solid(
                self._live_start_pos, len(self._partial_text), self._partial_color
            )
        self._maybe_stop_anim_timer()

    def _stop_commit_anim(self) -> None:
        if self._commit_tweens:
            for start, length, _t0 in self._commit_tweens:
                self._paint_solid(start, length, QColor(theme.TEXT))
            self._commit_tweens.clear()
        self._maybe_stop_anim_timer()

    def _stop_text_animation(self) -> None:
        if self._text_range is not None:
            start, length, base = self._text_range
            self._text_range = None
            self._text_tween = None
            self._paint_solid(start, length, base)
        self._text_tween = None
        self._maybe_stop_anim_timer()

    def _animate_token(self, start: int, length: int) -> None:
        if length <= 0 or not self._animated:
            return
        dim = QColor(self._partial_color)
        dim.setAlphaF(0.08)
        cursor = QTextCursor(self.document())
        cursor.beginEditBlock()
        self._merge_fg(cursor, start, length, dim)
        cursor.endEditBlock()
        self._fade_tokens.append((start, length, time.monotonic()))
        self._ensure_anim_timer()

    def _animate_text(self, start: int, length: int, color: str) -> None:
        if length <= 0:
            return
        base = QColor(color)
        if not self._animated:
            self._paint_solid(start, length, base)
            return
        self._stop_text_animation()
        self._text_range = (start, length, base)
        self._text_tween = (start, length, base, time.monotonic())
        dim = QColor(base)
        dim.setAlphaF(0.35)
        self._paint_solid(start, length, dim)
        self._ensure_anim_timer()

    # --------------------------------------------------------------- mutation
    def _arm_reveal(self) -> None:
        if not self._animated or not self._partial_active or not self._live_pending:
            return
        self._set_reveal_speed()
        if not self._reveal_timer.isActive():
            self._reveal_timer.start()

    def _sync_reveal(self) -> None:
        if self._partial_active and self._live_pending:
            self._arm_reveal()
        elif self._partial_active and not self._active_final:
            self._reveal_timer.stop()

    def _set_live_pending(self, text: str) -> None:
        self._live_pending = text
        self._live_pending_words = _word_total(text)

    def _set_reveal_speed(self) -> None:
        words = (
            self._live_pending_words
            + self._final_queue_words
            + self._pending_partial_words
        )
        if words > 20:
            self._reveal_timer.setInterval(22)
        elif words > 10:
            self._reveal_timer.setInterval(35)
        else:
            self._reveal_timer.setInterval(58)

    def _next_chunk(self) -> str:
        pending = self._live_pending
        if not pending:
            return ""
        match = re.match(r"\s*\S+\s*", pending)
        return match.group(0) if match is not None else pending

    def _start_next_typing(self) -> None:
        while not self._partial_active:
            if self._final_queue:
                text, start = self._pop_final_queue()
                self._begin_active(text, start, is_final=True)
            elif self._pending_partial is not None:
                text, start = self._pending_partial
                self._clear_pending_partial()
                self._begin_active(text, start, is_final=False)
            else:
                self._reveal_timer.stop()
                self._caret_timer.stop()
                if self._stick:
                    self._to_bottom()
                return

            if self._animated:
                if not self._caret_timer.isActive():
                    self._caret_timer.start()
                if self._live_pending:
                    self._arm_reveal()
                    return
            else:
                self._fill_active_instant()

            if self._active_final:
                self._finish_active_final(animate=False)
                continue

            self._paint_solid(
                self._live_start_pos, len(self._partial_text), self._partial_color
            )
            self._reveal_timer.stop()
            if self._stick:
                self._to_bottom()
            return

    def _begin_active(self, text: str, start: float, is_final: bool) -> None:
        cursor = QTextCursor(self.document())
        cursor.movePosition(QTextCursor.MoveOperation.End)
        if self._committed_len:
            cursor.insertText("\n")
        self._partial_active = True
        self._active_final = is_final
        self._partial_text = ""
        self._partial_from = start
        self._live_target = text
        self._live_start_pos = cursor.position()
        self._partial_words = 0
        self._live_styled = False
        self._caret.set(1.0)
        self._set_live_pending(text)
        self._after_change()

    def _fill_active_instant(self) -> None:
        if not self._partial_active or not self._live_pending:
            return
        pending = self._live_pending
        cursor = QTextCursor(self.document())
        cursor.movePosition(QTextCursor.MoveOperation.End)
        cursor.insertText(pending, self._partial_fmt)
        self._partial_text += pending
        self._partial_words += _word_total(pending)
        self._set_live_pending("")
        self._format_live_block()
        self._caret.set(1.0)

    def _remove_live(self) -> None:
        if not self._partial_active:
            return
        self._reveal_timer.stop()
        self._stop_token_anims(finalize=False)
        self._stop_text_animation()
        self._caret_timer.stop()
        cursor = QTextCursor(self.document())
        start = self._live_start_pos - (1 if self._committed_len else 0)
        cursor.setPosition(max(0, start))
        cursor.movePosition(QTextCursor.MoveOperation.End, QTextCursor.MoveMode.KeepAnchor)
        cursor.removeSelectedText()
        self._partial_active = False
        self._active_final = False
        self._partial_text = ""
        self._partial_from = 0.0
        self._live_target = ""
        self._set_live_pending("")
        self._live_start_pos = 0
        self._partial_words = 0
        self._live_styled = False
        self._after_change()
        self._start_next_typing()

    @staticmethod
    def _common_prefix(left: str, right: str) -> int:
        limit = min(len(left), len(right))
        index = 0
        while index < limit and left[index] == right[index]:
            index += 1
        return index

    @staticmethod
    def _common_suffix(left: str, right: str, prefix: int) -> int:
        limit = min(len(left) - prefix, len(right) - prefix)
        count = 0
        while count < limit and left[-1 - count] == right[-1 - count]:
            count += 1
        return count

    @staticmethod
    def _word_prefix_end(text: str, count: int) -> int:
        """End index of the first ``count`` words, including trailing space."""
        if count <= 0:
            return 0
        matches = list(_WORD_RE.finditer(text))
        if len(matches) <= count:
            return len(text)
        end = matches[count - 1].end()
        while end < len(text) and text[end].isspace():
            end += 1
        return end

    def _reveal_tick(self) -> None:
        if not self._partial_active or not self._live_pending:
            self._reveal_timer.stop()
            if self._partial_active and self._active_final:
                self._finish_active_final()
                self._start_next_typing()
            elif self._partial_active:
                self.changed.emit()
            return
        chunk = self._next_chunk()
        if not chunk:
            self._reveal_timer.stop()
            return
        cursor = QTextCursor(self.document())
        cursor.movePosition(QTextCursor.MoveOperation.End)
        start = cursor.position()
        cursor.insertText(chunk, self._partial_fmt)
        first_token = not self._partial_text
        self._partial_text += chunk
        self._partial_words += _word_total(chunk)
        self._live_pending = self._live_pending[len(chunk) :]
        self._live_pending_words = max(
            0, self._live_pending_words - _word_total(chunk)
        )
        self._animate_token(start, len(chunk))
        self._format_live_block()
        self._caret.set(1.0)
        if first_token:
            self.changed.emit()
        if self._stick:
            self._to_bottom()
        if not self._live_pending:
            self._reveal_timer.stop()
            self.changed.emit()
            if self._active_final:
                self._finish_active_final()
                self._start_next_typing()
        else:
            self._set_reveal_speed()

    def _reconcile_target(self, new_text: str, allow_shrink: bool) -> None:
        visible = self._partial_text
        if new_text == visible:
            self._live_target = new_text
            self._set_live_pending("")
            self._sync_reveal()
            return
        if not visible:
            self._live_target = new_text
            self._set_live_pending(new_text)
            self._sync_reveal()
            return
        if new_text.startswith(visible):
            self._live_target = new_text
            self._set_live_pending(new_text[len(visible) :])
            self._sync_reveal()
            return
        if not allow_shrink and visible.startswith(new_text):
            # A transiently shorter partial must not erase words already shown.
            return

        matcher = difflib.SequenceMatcher(None, visible, new_text, autojunk=False)
        if not allow_shrink and len(visible) >= 12 and matcher.ratio() < 0.55:
            # The model is rewriting the sentence, not extending it. Keep the
            # stable text and wait for the final result instead of flickering.
            return

        # Revise only as many words as are already on screen, then queue the
        # rest one word at a time. A rewritten final therefore never dumps its
        # unseen tail into the document all at once.
        visible_words = _word_total(visible)
        if visible_words <= 0:
            prefix = ""
            suffix = new_text
        else:
            end = self._word_prefix_end(new_text, visible_words)
            prefix = new_text[:end]
            suffix = new_text[end:]

        changed = prefix != visible
        if changed:
            self._stop_token_anims(finalize=False)
            patch = difflib.SequenceMatcher(
                None, visible, prefix, autojunk=False
            )
            # Apply only the changed spans, from the end backwards so earlier
            # positions remain valid. This never retypes the untouched tail.
            for tag, i1, i2, j1, j2 in reversed(patch.get_opcodes()):
                if tag == "equal":
                    continue
                cursor = QTextCursor(self.document())
                cursor.setPosition(self._live_start_pos + i1)
                cursor.setPosition(
                    self._live_start_pos + i2, QTextCursor.MoveMode.KeepAnchor
                )
                cursor.removeSelectedText()
                if j1 != j2:
                    cursor = QTextCursor(self.document())
                    cursor.setPosition(self._live_start_pos + i1)
                    cursor.insertText(prefix[j1:j2], self._partial_fmt)
            self._partial_text = prefix
            self._partial_words = _word_total(prefix)
            self._paint_solid(
                self._live_start_pos, len(prefix), self._partial_color
            )
            self._format_live_block()

        self._live_target = new_text
        self._set_live_pending(suffix)
        self._sync_reveal()
        if self._stick:
            self._to_bottom()
        if changed and not self._batching:
            self.changed.emit()

    def set_partial(self, text: str, start: float = 0.0) -> None:
        text = text.strip()
        if not text:
            if self._partial_active and not self._active_final:
                self._remove_live()
            else:
                self._clear_pending_partial()
            return
        if self._partial_active and not self._active_final:
            self._partial_from = start
            self._live_target = text
            self._reconcile_target(text, allow_shrink=False)
            if self._stick:
                self._to_bottom()
            return
        if self._partial_active:
            self._set_pending_partial(text, start)
            return
        if self._final_queue:
            self._set_pending_partial(text, start)
            self._start_next_typing()
            return
        self._clear_pending_partial()
        self._begin_active(text, start, is_final=False)
        if self._animated:
            if not self._caret_timer.isActive():
                self._caret_timer.start()
            self._arm_reveal()
        else:
            self._fill_active_instant()
            self._paint_solid(
                self._live_start_pos, len(self._partial_text), self._partial_color
            )
        if self._stick:
            self._to_bottom()

    def _tween_to_final(self, start: int, length: int, animate: bool = True) -> None:
        if not self._animated or not animate or length <= 0:
            if length > 0:
                self._paint_solid(start, length, QColor(theme.TEXT))
            return
        self._commit_tweens.append((start, length, time.monotonic()))
        self._paint_solid(start, length, self._partial_color)
        self._ensure_anim_timer()

    def _finish_active_final(self, animate: bool = True) -> None:
        if not (self._partial_active and self._active_final):
            return
        text = self._live_target
        start = self._partial_from
        if self._partial_text != text:
            self._reconcile_target(text, allow_shrink=True)
            if self._live_pending:
                if animate:
                    # Keep typing the unseen suffix one word at a time.
                    return
                self._fill_active_instant()
        if self._partial_text != text:
            # A final must be fully visible before its timestamp and commit
            # tween are applied; never leave a stale partial behind.
            self._set_live_pending(text[len(self._partial_text) :])
            if animate:
                self._arm_reveal()
                return
            self._fill_active_instant()
        self._reveal_timer.stop()
        self._stop_token_anims(finalize=False)
        self._caret_timer.stop()

        text_start = self._live_start_pos
        if self._timestamps:
            stamp = f"{_stamp(start)}   "
            cursor = QTextCursor(self.document())
            cursor.setPosition(text_start)
            cursor.insertText(stamp, self._stamp_fmt)
            text_start += len(stamp)

        total = len(text)
        self._tween_to_final(text_start, total, animate=animate)
        self._committed_len = text_start + total
        self._blocks.append((text, start))
        self._committed_words += _word_total(text)

        self._partial_active = False
        self._active_final = False
        self._partial_text = ""
        self._partial_from = 0.0
        self._partial_words = 0
        self._live_target = ""
        self._set_live_pending("")
        self._live_start_pos = 0
        self._live_styled = False
        self._after_change()

    def _push_final_queue(self, text: str, start: float) -> None:
        self._final_queue.append((text, start))
        self._final_queue_words += _word_total(text)

    def _pop_final_queue(self) -> tuple[str, float]:
        text, start = self._final_queue.popleft()
        self._final_queue_words = max(
            0, self._final_queue_words - _word_total(text)
        )
        return text, start

    def _set_pending_partial(self, text: str, start: float) -> None:
        self._pending_partial = (text, start)
        self._pending_partial_words = _word_total(text)

    def _clear_pending_partial(self) -> None:
        self._pending_partial = None
        self._pending_partial_words = 0

    def add_final(self, text: str, start: float = 0.0) -> None:
        text = text.strip()
        if not text:
            return
        self._accepted_blocks.append((text, start))
        if self._partial_active and not self._active_final:
            # The final belongs to the utterance currently on screen. Keep the
            # visible words, revise them in place if needed, and type out any
            # unseen suffix word by word instead of flushing it.
            self._active_final = True
            self._partial_from = start
            self._live_target = text
            self._reconcile_target(text, allow_shrink=True)
            if not self._live_pending and self._partial_text == text:
                self._finish_active_final()
                self._start_next_typing()
            return
        # The final belongs to a segment waiting behind the current typewriter
        # (or nothing is on screen yet): queue it in order.
        self._clear_pending_partial()
        self._push_final_queue(text, start)
        self._start_next_typing()

    def promote_partial(self) -> None:
        """Commit a live block when a session ends mid-utterance."""
        if self._partial_active and not self._active_final:
            text = (self._live_target or self._partial_text).strip()
            start = self._partial_from
            if text:
                self._accepted_blocks.append((text, start))
                self._active_final = True
                self._live_target = text
                self._reconcile_target(text, allow_shrink=True)
                if not self._live_pending and self._partial_text == text:
                    self._finish_active_final()
                    self._start_next_typing()
            else:
                self._remove_live()
            return
        if self._pending_partial is not None:
            text, start = self._pending_partial
            self._clear_pending_partial()
            text = text.strip()
            if text:
                self._accepted_blocks.append((text, start))
                self._push_final_queue(text, start)
                self._start_next_typing()

    def set_final_text(self, text: str) -> None:
        """Replace the whole document (used after a restyle)."""
        self.clear_transcript()
        if text.strip():
            self.restore([(text.strip(), 0.0)], None)

    def _clear_state(self) -> None:
        self._reveal_timer.stop()
        self._caret_timer.stop()
        self._stop_token_anims(finalize=False)
        self._stop_commit_anim()
        self._stop_text_animation()
        self._committed_len = 0
        self._partial_active = False
        self._active_final = False
        self._partial_text = ""
        self._partial_from = 0.0
        self._live_target = ""
        self._set_live_pending("")
        self._clear_pending_partial()
        self._final_queue.clear()
        self._final_queue_words = 0
        self._live_start_pos = 0
        self._live_styled = False
        self._live_rtl = False
        self._live_block_number = -1
        self._blocks = []
        self._accepted_blocks = []
        self._committed_words = 0
        self._partial_words = 0
        self._caret.set(1.0)

    def clear_transcript(self) -> None:
        if not self.is_empty():
            Veil.over(self, self.viewport(), drift=14.0)
        self._clear_state()
        super().clear()
        self._after_change()

    # ---------------------------------------------------------------- helpers
    def _blink(self) -> None:
        if not self._partial_active:
            self._caret_timer.stop()
            return
        self._caret.to(0.1 if self._caret.target > 0.5 else 1.0, 260, motion.IN_OUT)

    def _repaint_caret(self) -> None:
        if not self._partial_active:
            return
        cursor = QTextCursor(self.document())
        cursor.movePosition(QTextCursor.MoveOperation.End)
        rect = self.cursorRect(cursor)
        # Repaint only the caret strip rather than the whole transcript.
        self.viewport().update(rect.adjusted(-2, -3, 8, 3))

    def flash_block(self, index: int) -> None:
        """Briefly light a paragraph: it was just copied or changed."""
        if not motion.enabled() or not 0 <= index < len(self._blocks):
            return
        self._flash_index = index
        self._flash.set(1.0)
        self._flash.to(0.0, 900, motion.IN_OUT)

    def _paint_flash(self) -> None:
        block = self.document().findBlockByNumber(self._flash_index)
        if not block.isValid():
            return
        area = self.document().documentLayout().blockBoundingRect(block)
        area.translate(0.0, -float(self.verticalScrollBar().value()))
        area.setLeft(float(_DOC_MARGIN - 12))
        area.setRight(float(self.viewport().width() - _DOC_MARGIN + 12))
        painter = QPainter(self.viewport())
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(_alpha(theme.ELEMENT_ACTIVE, self._flash()))
        painter.drawRoundedRect(area.adjusted(0, -3, 0, 3), 8, 8)
        painter.end()

    def paintEvent(self, event) -> None:  # noqa: N802
        if self._flash() > 0.0:
            self._paint_flash()
        super().paintEvent(event)
        if not self._partial_active:
            return
        cursor = QTextCursor(self.document())
        cursor.movePosition(QTextCursor.MoveOperation.End)
        rect = self.cursorRect(cursor)
        if rect.top() < 0 or rect.bottom() > self.viewport().height():
            return
        painter = QPainter(self.viewport())
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        color = QColor(theme.TEXT)
        color.setAlphaF(0.9 * max(0.0, min(1.0, self._caret())))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(color)
        height = max(12.0, rect.height() * 0.72)
        painter.drawRoundedRect(
            QRectF(rect.left() + 1.5, rect.top() + 3.0, 2.0, height), 1.0, 1.0
        )
        painter.end()

    def _after_change(self, full: bool = False) -> None:
        if full:
            self._style_all_blocks()
            block = self.document().lastBlock()
            if block.isValid():
                self._live_rtl = bool(_RTL_CHARS.search(block.text()))
                self._live_block_number = block.blockNumber()
                self._live_styled = True
            else:
                self._live_styled = False
        else:
            # Only the trailing block can have changed RTL direction.
            self._format_live_block()
        self._caret.set(1.0)
        if self._batching:
            return
        if self._stick:
            QTimer.singleShot(0, self._to_bottom)
        elif not self._jump_shown and self.verticalScrollBar().maximum() > 16:
            self._set_jump_visible(True)
        self.changed.emit()

    def _to_bottom(self) -> None:
        bar = self.verticalScrollBar()
        target = bar.maximum()
        if not self._animated or abs(target - bar.value()) < 4:
            self._auto_scrolling = True
            bar.setValue(target)
            self._auto_scrolling = False
            return
        self._glide(target, 190)

    def scroll_to(self, cursor: QTextCursor) -> None:
        """Glide until ``cursor`` is comfortably in view."""
        rect = self.cursorRect(cursor)
        height = self.viewport().height()
        if 24 <= rect.top() and rect.bottom() <= height - 24:
            return
        bar = self.verticalScrollBar()
        target = bar.value() + rect.center().y() - height // 2
        target = max(bar.minimum(), min(bar.maximum(), target))
        self._stick = target >= bar.maximum() - 6
        self._set_jump_visible(not self._stick and bar.maximum() > 16)
        self._glide(target, 320)

    def _glide(self, target: int, ms: int) -> None:
        bar = self.verticalScrollBar()
        if not self._animated:
            self._auto_scrolling = True
            bar.setValue(target)
            self._auto_scrolling = False
            return
        if self._scroll_anim is None:
            self._scroll_anim = QPropertyAnimation(bar, b"value", self)
            self._scroll_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._scroll_anim.stop()
        self._scroll_anim.setDuration(ms)
        self._scroll_anim.setStartValue(bar.value())
        self._scroll_anim.setEndValue(target)
        self._scroll_anim.start()

    def _on_scroll(self, value: int) -> None:
        if self._hover_index >= 0:
            self._hide_hover()
        if self._auto_scrolling:
            return
        if (
            self._scroll_anim is not None
            and self._scroll_anim.state() == QAbstractAnimation.State.Running
        ):
            return
        bar = self.verticalScrollBar()
        self._stick = value >= bar.maximum() - 6
        self._set_jump_visible(
            (not self._stick) and bar.maximum() > 16 and not self.is_empty()
        )

    def _position_jump(self) -> None:
        viewport = self.viewport()
        self._jump.adjustSize()
        x = max(8, (viewport.width() - self._jump.width()) // 2)
        y = max(8, viewport.height() - self._jump.height() - 14)
        self._jump.move(x, y)

    def _set_jump_visible(self, show: bool) -> None:
        show = bool(show)
        if show == self._jump_shown:
            if show:
                self._position_jump()
            return
        self._jump_shown = show
        if show:
            self._position_jump()
            self._jump.appear()
            self._jump.raise_()
        else:
            self._jump.vanish()

    def _jump_latest(self) -> None:
        self._stick = True
        self._set_jump_visible(False)
        self._to_bottom()

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        self._fit_column()

    def resizeEvent(self, event) -> None:  # noqa: N802
        # Margins first, so the document is laid out once at its final width.
        self._fit_column()
        super().resizeEvent(event)
        if self._jump_shown:
            self._position_jump()
        if self._stick:
            self._to_bottom()

    def is_empty(self) -> bool:
        return not self._blocks and not self._partial_text

    def committed_text(self) -> str:
        return " ".join(text for text, _ in self._accepted_blocks).strip()

    def last_final_text(self) -> str:
        return self._accepted_blocks[-1][0] if self._accepted_blocks else ""

    def full_text(self) -> str:
        """Logical transcript (all finals), even while typing is catching up."""
        return "\n".join(text for text, _ in self._accepted_blocks).strip()

    def plain_text(self) -> str:
        return self.document().toPlainText().strip()

    def word_count(self) -> int:
        # Maintained incrementally; avoids regex-scanning the full document on
        # every reveal tick while the reader is typing.
        return self._committed_words + self._partial_words

    def copy_all(self) -> str:
        text = self.full_text()
        if text:
            QApplication.clipboard().setText(text)
            self.copied.emit(text)
        return text

    def copy_selection(self) -> str:
        cursor = self.textCursor()
        text = cursor.selectedText().replace("\u2029", "\n").strip()
        if text:
            QApplication.clipboard().setText(text)
            self.copied.emit(text)
        return text

    # ------------------------------------------------------------- interaction
    def blocks(self) -> list[tuple[str, float]]:
        return list(self._accepted_blocks)

    def partial_state(self) -> tuple[str, float] | None:
        if self._partial_active and not self._active_final and self._partial_text:
            return self._partial_text, self._partial_from
        return None

    def _render_block_instant(self, text: str, start: float) -> None:
        cursor = QTextCursor(self.document())
        cursor.movePosition(QTextCursor.MoveOperation.End)
        if self._committed_len:
            cursor.insertText("\n")
        if self._timestamps:
            cursor.insertText(f"{_stamp(start)}   ", self._stamp_fmt)
        cursor.insertText(text, self._final_fmt)
        self._committed_len = cursor.position()
        self._blocks.append((text, start))
        self._committed_words += _word_total(text)

    def _render_partial_instant(self, text: str, start: float) -> None:
        cursor = QTextCursor(self.document())
        cursor.movePosition(QTextCursor.MoveOperation.End)
        if self._committed_len:
            cursor.insertText("\n")
        self._partial_active = True
        self._active_final = False
        self._partial_text = text
        self._partial_from = start
        self._live_target = text
        self._live_start_pos = cursor.position()
        self._partial_words = _word_total(text)
        self._live_styled = False
        self._caret.set(1.0)
        self._set_live_pending("")
        cursor.insertText(text, self._partial_fmt)

    def restore(self, blocks: list[tuple[str, float]], partial: tuple[str, float] | None = None) -> None:
        self._clear_state()
        super().clear()
        self._batching = True
        try:
            for text, start in blocks:
                text = text.strip()
                if text:
                    self._accepted_blocks.append((text, start))
                    self._render_block_instant(text, start)
            if partial:
                text, start = partial
                text = text.strip()
                if text:
                    self._render_partial_instant(text, start)
        finally:
            self._batching = False
        self._after_change(full=True)

    def update_block(self, index: int, text: str) -> None:
        if 0 <= index < len(self._accepted_blocks):
            _, start = self._accepted_blocks[index]
            self._accepted_blocks[index] = (text.strip(), start)
            self.restore(self._accepted_blocks, self.partial_state())
            self.flash_block(index)

    # ------------------------------------------------------- hover paragraph UI
    def _hide_hover(self) -> None:
        self._hover_copy.vanish()
        self._hover_edit.vanish()
        self._hover_index = -1
        self._hover_geometry = None

    def _copy_hovered(self) -> None:
        if 0 <= self._hover_index < len(self._blocks):
            self.block_copied.emit(self._blocks[self._hover_index][0])
            self._hover_copy.confirm()
            self.flash_block(self._hover_index)

    def _edit_hovered(self) -> None:
        if 0 <= self._hover_index < len(self._blocks):
            text, _ = self._blocks[self._hover_index]
            self.block_edit_requested.emit(self._hover_index, text)
        self._hide_hover()

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        super().mouseMoveEvent(event)
        pos = event.position().toPoint()
        block = self.cursorForPosition(pos).block()
        index = block.blockNumber()
        if index < 0 or index >= len(self._blocks):
            if self._hover_index >= 0:
                self._hide_hover()
            return
        rect = self.cursorRect(QTextCursor(block))
        text = self._blocks[index][0]
        rtl = bool(_RTL_CHARS.search(text))
        area = self.viewport().geometry()
        if rtl:
            x = area.left() + _DOC_MARGIN - 66
        else:
            x = area.right() - _DOC_MARGIN + 10
        y = area.top() + rect.center().y() - 14
        if self._hover_index == index and self._hover_geometry == (x, y):
            return
        self._hover_index = index
        self._hover_geometry = (x, y)
        self._hover_copy.move(x, y)
        self._hover_edit.move(x + 28, y)
        for button in (self._hover_copy, self._hover_edit):
            # Slide out from the side of the text.
            button.slide = (8.0 if rtl else -8.0, 0.0)
            button.appear()
            button.raise_()

    def leaveEvent(self, event) -> None:  # noqa: N802
        super().leaveEvent(event)
        if self._hover_index >= 0:
            self._hide_hover()

    # ------------------------------------------------------------------- menu
    def _menu(self, pos) -> None:
        menu = FadeMenu(self)
        has_selection = bool(self.textCursor().selectedText())
        act_copy = menu.addAction("Copy")
        act_copy.setEnabled(has_selection)
        act_copy.triggered.connect(self.copy_selection)
        act_all = menu.addAction("Copy all")
        act_all.setEnabled(bool(self.full_text()))
        act_all.triggered.connect(self.copy_all)
        menu.addSeparator()
        act_sel = menu.addAction("Select all")
        act_sel.triggered.connect(self.selectAll)
        act_clear = menu.addAction("Clear")
        act_clear.setEnabled(bool(self.full_text()))
        act_clear.triggered.connect(self.clear_transcript)
        menu.exec(self.mapToGlobal(pos))


# --------------------------------------------------------------------- search
class SearchBar(QFrame):
    """Find strip at the top of the sheet, with match count."""

    HEIGHT = 48

    query_changed = Signal(str)
    next_requested = Signal()
    previous_requested = Signal()
    closed = Signal()

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setFixedHeight(self.HEIGHT)
        self._total = 0
        self._shake = motion.Value(self, 1.0, self._on_shake)

        self.edit = QLineEdit()
        self.edit.setObjectName("searchEdit")
        self.edit.setPlaceholderText("Find in transcript")
        self.edit.textChanged.connect(self.query_changed.emit)
        self.edit.returnPressed.connect(self.next_requested.emit)

        self.count = RollingLabel(12, "MUTED", align_right=True)

        previous = IconButton("up", "Previous match", (28, 28))
        following = IconButton("down", "Next match", (28, 28))
        close = IconButton("close", "Close search", (28, 28))
        previous.clicked.connect(self.previous_requested.emit)
        following.clicked.connect(self.next_requested.emit)
        close.clicked.connect(self.close_bar)

        self._row = QHBoxLayout()
        self._row.setContentsMargins(18, 0, 10, 0)
        self._row.setSpacing(2)
        self._row.addWidget(self.edit, 1)
        self._row.addWidget(self.count)
        self._row.addSpacing(8)
        self._row.addWidget(previous)
        self._row.addWidget(following)
        self._row.addWidget(close)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addLayout(self._row, 1)
        line = QFrame()
        line.setObjectName("separator")
        line.setFixedHeight(1)
        layout.addWidget(line)
        self.hide()

    def _on_shake(self) -> None:
        t = self._shake()
        offset = 6.0 * math.sin(t * math.pi * 5.0) * (1.0 - t)
        self._row.setContentsMargins(18 + round(offset), 0, 10, 0)

    def open(self) -> None:
        self.show()
        self.edit.setFocus()
        self.edit.selectAll()

    def close_bar(self) -> None:
        self.closed.emit()

    def set_count(self, current: int, total: int) -> None:
        missed = not total and bool(self.edit.text())
        if total:
            self.count.setText(f"{current} of {total}")
        else:
            self.count.setText("No matches" if missed else "")
        if missed and self._total >= 0:
            self._shake.set(0.0)
            self._shake.to(1.0, 340, motion.OUT)
        self._total = -1 if missed else total


# --------------------------------------------------------------------- banner
class Banner(QFrame):
    """Persistent, actionable message strip (errors, downloads)."""

    retry_requested = Signal()
    details_requested = Signal()
    dismissed = Signal()

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setObjectName("banner")
        self.setMaximumHeight(0)
        self._height = motion.Value(self, 0.0, self._on_height)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(18, 10, 10, 10)
        layout.setSpacing(6)

        self._message = QLabel("")
        self._message.setObjectName("bannerText")
        self._message.setWordWrap(True)

        self._progress = ProgressLine()
        self._progress.setFixedWidth(150)

        self._retry = Button("Try again")
        self._retry.clicked.connect(self.retry_requested.emit)
        self._details = Button("Open log", "quiet")
        self._details.clicked.connect(self.details_requested.emit)
        close = IconButton("close", "Dismiss", (28, 28))
        close.clicked.connect(self.hide_banner)

        layout.addWidget(self._message, 1)
        layout.addWidget(self._progress)
        layout.addWidget(self._details)
        layout.addWidget(self._retry)
        layout.addWidget(close)
        self.hide()

    def _on_height(self) -> None:
        self.setMaximumHeight(max(0, round(self._height())))

    def _open(self) -> None:
        self.show()
        width = self.parentWidget().width()
        height = max(self.sizeHint().height(), self.layout().heightForWidth(width))
        self._height.to(min(120, height), 240)

    def show_error(self, message: str) -> None:
        self._progress.hide()
        self._retry.show()
        self._details.show()
        self._message.setText(message)
        self._open()

    def show_progress(self, message: str, percent: int) -> None:
        self._retry.hide()
        self._details.hide()
        self._message.setText(message)
        self._progress.set_value(max(0, min(100, percent)))
        self._open()

    def hide_banner(self) -> None:
        self._height.to(0.0, done=self.hide)
        self.dismissed.emit()


# ------------------------------------------------------------------ mini view
class MiniOverlay(QWidget):
    """Always-on-top caption window: the last line, and the live one."""

    closed = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Vox — live")
        self.setWindowFlags(
            Qt.WindowType.Window
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setFixedSize(520, 124)
        self._drag = None
        self._motion = motion.WindowMotion(self)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        shell = QFrame()
        shell.setObjectName("miniShell")
        outer.addWidget(shell)

        layout = QHBoxLayout(shell)
        layout.setContentsMargins(18, 12, 8, 14)
        layout.setSpacing(8)
        lines = QVBoxLayout()
        lines.setSpacing(6)
        self._final = AnimatedLabel(13, "MUTED", wrap=True)
        self._partial = AnimatedLabel(15, "TEXT", wrap=True)
        self._partial.setText("Waiting for speech")
        lines.addStretch(1)
        lines.addWidget(self._final)
        lines.addWidget(self._partial)
        lines.addStretch(1)
        layout.addLayout(lines, 1)

        close = IconButton("close", "Hide overlay", (26, 26))
        close.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        close.clicked.connect(self.close_overlay)
        layout.addWidget(close, 0, Qt.AlignmentFlag.AlignTop)

    @staticmethod
    def _tail(text: str, limit: int) -> str:
        """Keep the newest words: that is what the reader is following."""
        if len(text) <= limit:
            return text
        return "…" + text[-limit:].partition(" ")[2]

    def update_text(self, final: str, partial: str) -> None:
        if partial:
            above, live = self._tail(final, 70), self._tail(partial, 110)
        else:
            above, live = "", self._tail(final, 170) or "Waiting for speech"
        # New lines crossfade; a line that is still growing just grows.
        grows = live.startswith(self._partial.text()[:12]) or live.startswith("…")
        self._final.setText(above)
        self._final.setVisible(bool(above))
        self._partial.setText(live, animate=not grows)

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        native_frame(self)
        if not event.spontaneous():
            self._motion.enter()

    def dismiss(self) -> None:
        """Fade out, then hide."""
        if self.isVisible():
            self._motion.leave(self._dismissed)

    def _dismissed(self) -> None:
        self.hide()
        self._motion.reset()

    def close_overlay(self) -> None:
        self.closed.emit()

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self._motion.settle()
            self._drag = event.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        if self._drag is not None and event.buttons() & Qt.MouseButton.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag)

    def mouseReleaseEvent(self, _event) -> None:  # noqa: N802
        self._drag = None
