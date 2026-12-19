"""Small, dependency-free widgets that define the app's visual language."""

from __future__ import annotations

import difflib
import math
import re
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
    Qt,
    QTimer,
    QVariantAnimation,
    Signal,
)
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetricsF,
    QIcon,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QPolygonF,
    QTextBlockFormat,
    QTextCharFormat,
    QTextCursor,
    QTextOption,
)
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QFrame,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListView,
    QMenu,
    QPushButton,
    QProgressBar,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from app import config, theme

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


# --------------------------------------------------------------------------- mark
class Mark(QWidget):
    """The product mark: three signal bars."""

    def __init__(
        self,
        size: int = 20,
        parent: QWidget | None = None,
        animated: bool = False,
        interval: int = 55,
    ) -> None:
        super().__init__(parent)
        self._size = size
        self._animated = animated
        self._phase = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(interval)
        self._timer.timeout.connect(self._tick)
        self.setFixedSize(size, size)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

    def set_animated(self, animated: bool) -> None:
        self._animated = animated
        if not animated:
            self._timer.stop()
            self._phase = 0.0
        elif self.isVisible():
            self._timer.start()
        self.update()

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        if self._animated:
            self._timer.start()

    def hideEvent(self, event) -> None:  # noqa: N802
        super().hideEvent(event)
        self._timer.stop()

    def _tick(self) -> None:
        self._phase = (self._phase + 0.10) % (2 * math.pi)
        self.update()

    def paintEvent(self, _event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(theme.ACCENT))
        w = self._size / 5.2
        gap = (self._size - 3 * w) / 2
        heights = (0.46, 1.0, 0.68)
        for i, h in enumerate(heights):
            if self._animated:
                h *= 0.82 + 0.18 * (0.5 + 0.5 * math.sin(self._phase + i * 1.05))
            bar_h = self._size * h
            x = i * (w + gap)
            y = (self._size - bar_h) / 2
            p.drawRoundedRect(QRectF(x, y, w, bar_h), w / 2.2, w / 2.2)
        p.end()


# ---------------------------------------------------------------------- status
class StatusDot(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._color = QColor(theme.FAINT)
        self._pulsing = False
        self._animated = True
        self._phase = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(60)
        self._timer.timeout.connect(self._tick)
        self.setFixedSize(14, 14)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

    def set_color(self, color: str) -> None:
        new = QColor(color)
        if new == self._color:
            return
        self._color = new
        self.update()

    def set_pulsing(self, pulsing: bool, animated: bool = True) -> None:
        self._pulsing = bool(pulsing)
        self._animated = animated
        if pulsing and animated and self.isVisible():
            if not self._timer.isActive():
                self._timer.start()
        else:
            self._timer.stop()
            self._phase = 0.0
        self.update()

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        if self._pulsing and self._animated and not self._timer.isActive():
            self._timer.start()

    def hideEvent(self, event) -> None:  # noqa: N802
        super().hideEvent(event)
        self._timer.stop()

    def _tick(self) -> None:
        self._phase = (self._phase + 0.13) % (2 * math.pi)
        self.update()

    def paintEvent(self, _event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        cx = cy = 7.0
        if self._pulsing and self._animated:
            pulse = 0.5 + 0.5 * math.sin(self._phase)
            glow = QColor(self._color)
            glow.setAlpha(int(22 + 58 * pulse))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(glow)
            radius = 6.2 + 5.4 * pulse
            p.drawEllipse(QRectF(cx - radius, cy - radius, radius * 2, radius * 2))
        else:
            glow = QColor(self._color)
            glow.setAlpha(28)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(glow)
            p.drawEllipse(QRectF(cx - 5.6, cy - 5.6, 11.2, 11.2))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(self._color)
        p.drawEllipse(QRectF(cx - 2.6, cy - 2.6, 5.2, 5.2))
        p.end()


# ----------------------------------------------------------------- level meter
class LevelMeter(QWidget):
    """A compact rolling audio-level meter.

    The timer only runs while audio is live (plus a short drain afterwards), so
    an idle Vox uses no frames at all for the meter.
    """

    BARS = 14
    BAR_W = 2.8
    GAP = 2.6

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedSize(78, 18)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self._levels: deque[float] = deque([0.0] * self.BARS, maxlen=self.BARS)
        self._pending = 0.0
        self._active = False
        self._timer = QTimer(self)
        self._timer.setInterval(42)
        self._timer.timeout.connect(self._tick)

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        if self._active:
            if not self._timer.isActive():
                self._timer.start()
        elif any(self._levels):
            self._levels = deque([0.0] * self.BARS, maxlen=self.BARS)
            self.update()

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
        if active:
            self._pending = 0.0
            if not self._timer.isActive():
                self._timer.start()
        else:
            self._pending = 0.0
            if not self._timer.isActive():
                self._levels = deque([0.0] * self.BARS, maxlen=self.BARS)
                self.update()
        self.update()

    def _tick(self) -> None:
        if self._active:
            value = min(1.0, (self._pending ** 0.62) * 2.6)
            self._pending *= 0.25
        else:
            value = 0.0
            self._pending = 0.0
        self._levels.append(value)
        self.update()
        if not self._active and max(self._levels) < 0.01:
            self._timer.stop()

    def paintEvent(self, _event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        total = self.BARS * self.BAR_W + (self.BARS - 1) * self.GAP
        x0 = (self.width() - total) / 2
        base_y = self.height() - 1.5
        track = QColor(theme.BORDER)
        for i, level in enumerate(self._levels):
            x = x0 + i * (self.BAR_W + self.GAP)
            p.setBrush(track)
            p.drawRoundedRect(
                QRectF(x, base_y - 2.0, self.BAR_W, 2.0), 1.0, 1.0
            )
            if level > 0.015:
                age = i / (self.BARS - 1)
                height = 2.0 + min(1.0, level) * (self.height() - 5.0)
                color = _mix(
                    QColor(theme.ACCENT_LO), QColor(theme.ACCENT_HI), level * 0.85
                )
                color.setAlpha(int(100 + 155 * age))
                p.setBrush(color)
                p.drawRoundedRect(
                    QRectF(x, base_y - height, self.BAR_W, height), 1.4, 1.4
                )
        p.end()


# ------------------------------------------------------------------ fade menu
class FadeMenu(QMenu):
    """Menu that fades in instead of popping."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._animated = True
        self._anim: QPropertyAnimation | None = None

    def set_animated(self, animated: bool) -> None:
        self._animated = animated

    def showEvent(self, event) -> None:  # noqa: N802
        if self._animated:
            self.setWindowOpacity(0.0)
        else:
            self.setWindowOpacity(1.0)
        super().showEvent(event)
        if not self._animated:
            return
        if self._anim is not None:
            self._anim.stop()
        animation = QPropertyAnimation(self, b"windowOpacity", self)
        animation.setDuration(140)
        animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        animation.setStartValue(0.0)
        animation.setEndValue(1.0)
        self._anim = animation
        animation.start()


class FadeListView(QListView):
    """Popup list used by combo boxes, faded in at the window level."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._animated = True
        self._anim: QPropertyAnimation | None = None
        self.setUniformItemSizes(True)
        self.setVerticalScrollMode(QListView.ScrollMode.ScrollPerPixel)

    def set_animated(self, animated: bool) -> None:
        self._animated = animated

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        if self._animated:
            QTimer.singleShot(0, self._fade)

    def _fade(self) -> None:
        window = self.window()
        parent = self.parentWidget()
        if window is None or (parent is not None and window is parent.window()):
            return
        window.setWindowOpacity(0.0)
        if self._anim is not None:
            self._anim.stop()
        animation = QPropertyAnimation(window, b"windowOpacity", self)
        animation.setDuration(125)
        animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        animation.setStartValue(0.0)
        animation.setEndValue(1.0)
        self._anim = animation
        animation.start()


# ---------------------------------------------------------------------- select
class Select(QComboBox):
    """Flat combo box with a hand-drawn, animated chevron."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._view = FadeListView(self)
        self.setView(self._view)
        self.setMaxVisibleItems(9)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._animated = True
        self._open = False
        self._chevron = 0.0
        self._chevron_anim = QVariantAnimation(self)
        self._chevron_anim.setDuration(150)
        self._chevron_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._chevron_anim.valueChanged.connect(self._on_chevron)

    def set_animated(self, animated: bool) -> None:
        self._animated = animated
        self._view.set_animated(animated)
        self._chevron_anim.stop()
        self._chevron = 180.0 if self._open else 0.0
        self.update()

    def _on_chevron(self, value) -> None:
        self._chevron = float(value)
        self.update()

    def _animate_chevron(self, target: float) -> None:
        self._chevron_anim.stop()
        if not self._animated or not self.isVisible():
            self._chevron = target
            self.update()
            return
        self._chevron_anim.setStartValue(self._chevron)
        self._chevron_anim.setEndValue(float(target))
        self._chevron_anim.start()

    def showPopup(self) -> None:
        super().showPopup()
        self._open = True
        self._animate_chevron(180.0)

    def hidePopup(self) -> None:
        super().hidePopup()
        self._open = False
        self._animate_chevron(0.0)

    def paintEvent(self, event) -> None:  # noqa: N802
        super().paintEvent(event)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if not self.isEnabled():
            color = QColor(theme.FAINT)
        elif self._open:
            color = QColor(theme.ACCENT)
        else:
            color = QColor(theme.MUTED)
        pen = QPen(color)
        pen.setWidthF(1.35)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        p.translate(self.width() - 16.0, self.height() / 2.0)
        p.rotate(self._chevron)
        path = QPainterPath()
        path.moveTo(-3.4, -1.6)
        path.lineTo(0.0, 1.8)
        path.lineTo(3.4, -1.6)
        p.drawPath(path)
        p.end()


# ----------------------------------------------------------------- model picker
class ModelPicker(QPushButton):
    """A compact button whose menu is grouped into Shenava / Whisper sections."""

    currentIndexChanged = Signal(int)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("modelPicker")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(34)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._index = 0
        self._animated = True
        self._open = False
        self._chevron = 0.0
        self._menu = FadeMenu(self)
        self._menu.aboutToHide.connect(self._on_menu_hide)
        self._actions: dict[str, object] = {}
        self._icons: dict[bool, QIcon] = {
            False: self._dot_icon(False),
            True: self._dot_icon(True),
        }
        self.clicked.connect(self._show_menu)
        self._chevron_anim = QVariantAnimation(self)
        self._chevron_anim.setDuration(150)
        self._chevron_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._chevron_anim.valueChanged.connect(self._on_chevron)
        self._build_menu()
        self._sync()

    @staticmethod
    def _dot_icon(checked: bool) -> QIcon:
        pixmap = QPixmap(32, 32)
        pixmap.fill(Qt.GlobalColor.transparent)
        p = QPainter(pixmap)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if checked:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(theme.ACCENT))
            p.drawEllipse(QRectF(10.0, 10.0, 12.0, 12.0))
        else:
            pen = QPen(QColor(theme.BORDER_HI))
            pen.setWidthF(1.6)
            p.setPen(pen)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(QRectF(10.5, 10.5, 11.0, 11.0))
        p.end()
        return QIcon(pixmap)

    def _build_menu(self) -> None:
        self._menu.clear()
        self._actions = {}
        for group_key, group_label in config.MODEL_GROUPS:
            self._menu.addSection(group_label)
            for index, (key, label) in enumerate(config.MODELS):
                if config.MODEL_GROUP.get(key, "whisper") != group_key:
                    continue
                action = self._menu.addAction(label)
                action.setCheckable(True)
                action.setIcon(self._icons[key == self.currentData()])
                action.triggered.connect(
                    lambda _checked=False, idx=index: self.setCurrentIndex(idx)
                )
                self._actions[key] = action

    def _show_menu(self) -> None:
        self._menu.setMinimumWidth(max(self.width(), 196))
        self._open = True
        self._animate_chevron(180.0)
        self._menu.popup(self.mapToGlobal(QPoint(0, self.height() + 6)))

    def _on_menu_hide(self) -> None:
        self._open = False
        self._animate_chevron(0.0)

    def _on_chevron(self, value) -> None:
        self._chevron = float(value)
        self.update()

    def _animate_chevron(self, target: float) -> None:
        self._chevron_anim.stop()
        if not self._animated or not self.isVisible():
            self._chevron = target
            self.update()
            return
        self._chevron_anim.setStartValue(self._chevron)
        self._chevron_anim.setEndValue(float(target))
        self._chevron_anim.start()

    def set_animated(self, animated: bool) -> None:
        self._animated = animated
        self._menu.set_animated(animated)
        self._chevron_anim.stop()
        self._chevron = 180.0 if self._open else 0.0
        self.update()

    def _sync(self) -> None:
        text = self.currentText()
        short = text if len(text) <= 13 else text.split()[0]
        self.setText(short)
        current = self.currentData()
        for key, action in self._actions.items():
            action.setChecked(key == current)
            action.setIcon(self._icons[key == current])

    def setCurrentIndex(self, index: int) -> None:
        if index < 0 or index >= len(config.MODELS):
            return
        changed = index != self._index
        self._index = index
        self._sync()
        if changed:
            self.currentIndexChanged.emit(index)

    def currentData(self) -> str:
        return config.MODELS[self._index][0]

    def currentText(self) -> str:
        return config.MODELS[self._index][1]

    def findData(self, key: str) -> int:
        for index, (name, _) in enumerate(config.MODELS):
            if name == key:
                return index
        return -1

    def paintEvent(self, event) -> None:  # noqa: N802
        super().paintEvent(event)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if not self.isEnabled():
            color = QColor(theme.FAINT)
        elif self._open:
            color = QColor(theme.ACCENT)
        else:
            color = QColor(theme.MUTED)
        pen = QPen(color)
        pen.setWidthF(1.35)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        p.translate(self.width() - 16.0, self.height() / 2.0)
        p.rotate(self._chevron)
        path = QPainterPath()
        path.moveTo(-3.4, -1.6)
        path.lineTo(0.0, 1.8)
        path.lineTo(3.4, -1.6)
        p.drawPath(path)
        p.end()


# --------------------------------------------------------------- start button
class StartButton(QPushButton):
    """Primary start/stop control with a smooth hover, press and live glow."""

    def __init__(self, text: str = "Start listening", parent: QWidget | None = None) -> None:
        super().__init__(text, parent)
        self.setObjectName("startButton")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setFixedHeight(44)
        self._listening = False
        self._animated = True
        self._hover = 0.0
        self._pulse = 0.0
        self._hover_anim = QVariantAnimation(self)
        self._hover_anim.setDuration(140)
        self._hover_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._hover_anim.valueChanged.connect(self._on_hover)
        self._pulse_timer = QTimer(self)
        self._pulse_timer.setInterval(58)
        self._pulse_timer.timeout.connect(self._pulse_tick)

    def _on_hover(self, value) -> None:
        self._hover = float(value)
        self.update()

    def _animate_hover(self, target: float) -> None:
        self._hover_anim.stop()
        if not self._animated:
            self._hover = target
            self.update()
            return
        self._hover_anim.setStartValue(self._hover)
        self._hover_anim.setEndValue(float(target))
        self._hover_anim.start()

    def set_listening(self, listening: bool, animated: bool = True) -> None:
        self._listening = bool(listening)
        if listening and self._animated and animated and self.isVisible():
            if not self._pulse_timer.isActive():
                self._pulse_timer.start()
        else:
            self._pulse_timer.stop()
            self._pulse = 0.0
        self.update()

    def set_animated(self, animated: bool) -> None:
        self._animated = animated
        if not animated:
            self._pulse_timer.stop()
            self._pulse = 0.0
            self._hover_anim.stop()
            self._hover = 1.0 if self.underMouse() and self.isEnabled() else 0.0
        elif self._listening and self.isVisible():
            self._pulse_timer.start()
        self.update()

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        if self._listening and self._animated:
            self._pulse_timer.start()

    def hideEvent(self, event) -> None:  # noqa: N802
        super().hideEvent(event)
        self._pulse_timer.stop()

    def enterEvent(self, event) -> None:  # noqa: N802
        super().enterEvent(event)
        if self.isEnabled():
            self._animate_hover(1.0)

    def leaveEvent(self, event) -> None:  # noqa: N802
        super().leaveEvent(event)
        self._animate_hover(0.0)

    def changeEvent(self, event) -> None:  # noqa: N802
        if event.type() == QEvent.Type.EnabledChange:
            self.update()
        super().changeEvent(event)

    def _pulse_tick(self) -> None:
        self._pulse = (self._pulse + 0.087) % (2 * math.pi)
        self.update()

    def paintEvent(self, _event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = float(self.width()), float(self.height())
        outer = QRectF(2.0, 2.0, w - 4.0, h - 4.0)
        radius = 11.0
        enabled = self.isEnabled()
        pressed = self.isDown() and enabled
        hover = self._hover if enabled else 0.0

        if not enabled:
            p.setPen(QPen(QColor(theme.BORDER), 1.0))
            p.setBrush(QColor(theme.SURFACE_2))
            p.drawRoundedRect(outer, radius, radius)
            fg = QColor(theme.FAINT)
            icon_fg = QColor(theme.FAINT)
        elif self._listening:
            pulse = 0.5 + 0.5 * math.sin(self._pulse) if self._animated else 0.35
            halo = QColor(theme.ACCENT)
            halo.setAlpha(int(16 + 22 * pulse + 14 * hover))
            p.setPen(QPen(halo, 1.6))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(
                outer.adjusted(-0.9, -0.9, 0.9, 0.9), radius + 1.0, radius + 1.0
            )
            top = _mix(QColor("#1F242C"), QColor("#29303A"), hover)
            bottom = _mix(QColor("#14171D"), QColor("#1A1E25"), hover)
            if pressed:
                top = top.darker(112)
                bottom = bottom.darker(112)
            grad = QLinearGradient(0.0, outer.top(), 0.0, outer.bottom())
            grad.setColorAt(0.0, top)
            grad.setColorAt(1.0, bottom)
            border = _mix(QColor("#363E4A"), QColor("#5E7A3D"), pulse * 0.55)
            border = _mix(border, QColor("#8BB05E"), hover * 0.35)
            if pressed:
                border = border.darker(112)
            p.setBrush(grad)
            p.setPen(QPen(border, 1.1))
            p.drawRoundedRect(outer, radius, radius)
            sheen = QPen(QColor(255, 255, 255, int(10 + 12 * pulse)), 1.0)
            p.setPen(sheen)
            p.drawLine(
                QPointF(outer.left() + radius, outer.top() + 1.1),
                QPointF(outer.right() - radius, outer.top() + 1.1),
            )
            fg = QColor("#F3F5F8")
            icon_fg = _mix(QColor(theme.DANGER), QColor(theme.DANGER_HI), 0.35 + 0.4 * hover)
        else:
            if hover > 0.01:
                halo = QColor(theme.ACCENT)
                halo.setAlpha(int(28 * hover))
                p.setPen(QPen(halo, 1.8))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawRoundedRect(
                    outer.adjusted(-0.9, -0.9, 0.9, 0.9), radius + 1.0, radius + 1.0
                )
            top = _mix(QColor(theme.ACCENT), QColor(theme.ACCENT_HI), 0.18 + 0.55 * hover)
            bottom = _mix(QColor(theme.ACCENT), QColor(theme.ACCENT_LO), 0.55 - 0.30 * hover)
            if pressed:
                top = top.darker(107)
                bottom = bottom.darker(109)
            grad = QLinearGradient(0.0, outer.top(), 0.0, outer.bottom())
            grad.setColorAt(0.0, top)
            grad.setColorAt(0.55, _mix(top, bottom, 0.45))
            grad.setColorAt(1.0, bottom)
            p.setBrush(grad)
            p.setPen(QPen(_mix(QColor(theme.ACCENT), QColor(theme.ACCENT_HI), hover * 0.6), 1.0))
            p.drawRoundedRect(outer, radius, radius)
            sheen = QPen(QColor(255, 255, 255, int(55 + 35 * hover)), 1.1)
            p.setPen(sheen)
            p.drawLine(
                QPointF(outer.left() + radius, outer.top() + 1.3),
                QPointF(outer.right() - radius, outer.top() + 1.3),
            )
            fg = QColor(theme.ACCENT_INK)
            icon_fg = QColor(theme.ACCENT_INK)

        if self.hasFocus():
            ring = QColor(theme.ACCENT_HI) if not self._listening else QColor(theme.ACCENT)
            ring.setAlpha(190)
            p.setPen(QPen(ring, 1.6))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(
                outer.adjusted(-1.0, -1.0, 1.0, 1.0), radius + 1.0, radius + 1.0
            )

        font = ui_font(13, QFont.Weight.DemiBold)
        p.setFont(font)
        fm = QFontMetricsF(font)
        text = self.text()
        text_w = fm.horizontalAdvance(text)
        icon_w, gap = 11.0, 9.0
        total = icon_w + gap + text_w
        x0 = (w - total) / 2.0
        cy = h / 2.0

        if self._listening:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(icon_fg)
            p.drawRoundedRect(QRectF(x0 + 0.5, cy - 4.5, 9.0, 9.0), 2.2, 2.2)
        else:
            path = QPainterPath()
            path.moveTo(x0 + 1.0, cy - 5.0)
            path.lineTo(x0 + 1.0, cy + 5.0)
            path.lineTo(x0 + 9.2, cy)
            path.closeSubpath()
            pen = QPen(icon_fg, 1.2)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            p.setPen(pen)
            p.setBrush(icon_fg)
            p.drawPath(path)

        p.setPen(fg)
        p.drawText(
            QRectF(x0 + icon_w + gap, 0.0, text_w + 4.0, h),
            int(Qt.AlignmentFlag.AlignVCenter.value | Qt.AlignmentFlag.AlignLeft.value),
            text,
        )
        p.end()


# -------------------------------------------------------------- chrome button
class ChromeButton(QPushButton):
    """Crisp vector-drawn window control for the custom title bar."""

    def __init__(
        self,
        kind: str = "menu",
        parent: QWidget | None = None,
        tooltip: str = "",
    ) -> None:
        super().__init__(parent)
        self._kind = kind
        self._danger = kind == "close"
        self.setFixedSize(30, 26)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setObjectName("chromeClose" if self._danger else "chrome")
        if tooltip:
            self.setToolTip(tooltip)
        self.setAccessibleName(tooltip or kind)

    def set_kind(self, kind: str) -> None:
        if kind == self._kind:
            return
        self._kind = kind
        self._danger = kind == "close"
        self.setObjectName("chromeClose" if self._danger else "chrome")
        self.update()

    def enterEvent(self, event) -> None:  # noqa: N802
        super().enterEvent(event)
        self.update()

    def leaveEvent(self, event) -> None:  # noqa: N802
        super().leaveEvent(event)
        self.update()

    def paintEvent(self, _event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = float(self.width()), float(self.height())
        hovered = self.underMouse() and self.isEnabled()
        down = self.isDown() and self.isEnabled()
        if hovered or down:
            if self._danger:
                bg = QColor(theme.DANGER_BG) if not down else QColor("#3A1C21")
                border = QColor(theme.DANGER_BORDER) if not down else QColor("#63323A")
            else:
                bg = QColor(theme.SURFACE_3) if not down else QColor(theme.SURFACE_4)
                border = QColor(theme.BORDER_2) if not down else QColor(theme.BORDER_HI)
            p.setPen(QPen(border, 1.0))
            p.setBrush(bg)
            p.drawRoundedRect(QRectF(0.5, 0.5, w - 1.0, h - 1.0), 7.0, 7.0)
        elif self.hasFocus():
            ring = QColor(theme.ACCENT_LO)
            ring.setAlpha(130)
            p.setPen(QPen(ring, 1.0))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(QRectF(0.5, 0.5, w - 1.0, h - 1.0), 7.0, 7.0)

        if not self.isEnabled():
            color = QColor(theme.FAINT)
            color.setAlpha(130)
        elif self._danger and hovered:
            color = QColor(theme.DANGER_HI)
        elif hovered or down:
            color = QColor(theme.TEXT)
        else:
            color = QColor(theme.MUTED)

        cx, cy = w / 2.0, h / 2.0
        kind = self._kind
        if kind == "menu":
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(color)
            for offset in (-5.0, 0.0, 5.0):
                p.drawEllipse(QRectF(cx + offset - 1.25, cy - 1.25, 2.5, 2.5))
            p.end()
            return

        pen = QPen(color, 1.45)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        if kind == "min":
            p.drawLine(QPointF(cx - 4.2, cy), QPointF(cx + 4.2, cy))
        elif kind == "max":
            p.drawRoundedRect(QRectF(cx - 4.2, cy - 4.2, 8.4, 8.4), 1.4, 1.4)
        elif kind == "restore":
            p.drawRoundedRect(QRectF(cx - 4.6, cy - 1.7, 6.2, 6.2), 1.2, 1.2)
            path = QPainterPath()
            path.moveTo(cx - 1.4, cy - 2.6)
            path.lineTo(cx - 1.4, cy - 4.4)
            path.lineTo(cx + 4.6, cy - 4.4)
            path.lineTo(cx + 4.6, cy + 1.6)
            path.lineTo(cx + 2.6, cy + 1.6)
            p.drawPath(path)
        else:  # close
            p.drawLine(QPointF(cx - 4.0, cy - 4.0), QPointF(cx + 4.0, cy + 4.0))
            p.drawLine(QPointF(cx + 4.0, cy - 4.0), QPointF(cx - 4.0, cy + 4.0))
        p.end()


# -------------------------------------------------------------- refresh button
class RefreshButton(QPushButton):
    """Icon button whose circular arrow spins once on activation."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("icon")
        self.setFixedSize(30, 30)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._animated = True
        self._angle = 0.0
        self._spin = QVariantAnimation(self)
        self._spin.setDuration(440)
        self._spin.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._spin.valueChanged.connect(self._on_spin)
        self.clicked.connect(self._start_spin)

    def set_animated(self, animated: bool) -> None:
        self._animated = animated
        if not animated:
            self._spin.stop()
            self._angle = 0.0
            self.update()

    def _start_spin(self) -> None:
        if not self._animated or not self.isEnabled():
            return
        self._spin.stop()
        self._spin.setStartValue(0.0)
        self._spin.setEndValue(360.0)
        self._spin.start()

    def _on_spin(self, value) -> None:
        self._angle = float(value)
        self.update()

    def enterEvent(self, event) -> None:  # noqa: N802
        super().enterEvent(event)
        self.update()

    def leaveEvent(self, event) -> None:  # noqa: N802
        super().leaveEvent(event)
        self.update()

    def paintEvent(self, _event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = float(self.width()), float(self.height())
        hovered = self.underMouse() and self.isEnabled()
        down = self.isDown() and self.isEnabled()
        if hovered or down:
            p.setPen(QPen(QColor(theme.BORDER_2), 1.0))
            p.setBrush(QColor(theme.SURFACE_4 if down else theme.SURFACE_3))
            p.drawRoundedRect(QRectF(0.5, 0.5, w - 1.0, h - 1.0), 8.0, 8.0)
        elif self.hasFocus():
            ring = QColor(theme.ACCENT_LO)
            ring.setAlpha(140)
            p.setPen(QPen(ring, 1.0))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(QRectF(0.5, 0.5, w - 1.0, h - 1.0), 8.0, 8.0)

        if not self.isEnabled():
            color = QColor(theme.FAINT)
            color.setAlpha(140)
        elif hovered or down:
            color = QColor(theme.TEXT)
        else:
            color = QColor(theme.MUTED)

        p.translate(w / 2.0, h / 2.0)
        p.rotate(self._angle)
        radius = 5.4
        pen = QPen(color, 1.5)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        start_deg, span_deg = 52.0, 282.0
        rect = QRectF(-radius, -radius, radius * 2, radius * 2)
        p.drawArc(rect, int(start_deg * 16), int(span_deg * 16))
        end_rad = math.radians(start_deg + span_deg)
        ex = radius * math.cos(end_rad)
        ey = -radius * math.sin(end_rad)
        tx, ty = -math.sin(end_rad), -math.cos(end_rad)
        nx, ny = -ty, tx
        tip = QPointF(ex + tx * 2.0, ey + ty * 2.0)
        base1 = QPointF(ex - tx * 1.7 + nx * 2.1, ey - ty * 1.7 + ny * 2.1)
        base2 = QPointF(ex - tx * 1.7 - nx * 2.1, ey - ty * 1.7 - ny * 2.1)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(color)
        p.drawPolygon(QPolygonF([tip, base1, base2]))
        p.end()


# ----------------------------------------------------------------------- toast
class Toast(QLabel):
    """Transient confirmation pill floating at the bottom of its parent."""

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setObjectName("toast")
        self.setFont(ui_font(12))
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.hide()

        self._effect = QGraphicsOpacityEffect(self)
        self._effect.setOpacity(0.0)
        self.setGraphicsEffect(self._effect)

        self._fade = QPropertyAnimation(self._effect, b"opacity", self)
        self._fade.setDuration(180)
        self._fade.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._fade.finished.connect(self._on_fade_finished)

        self._slide = QPropertyAnimation(self, b"pos", self)
        self._slide.setDuration(220)
        self._slide.setEasingCurve(QEasingCurve.Type.OutCubic)

        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._dismiss)
        self._animated = True

    def set_animated(self, animated: bool) -> None:
        self._animated = animated

    def show_message(self, text: str, msec: int = 1700) -> None:
        parent = self.parentWidget()
        limit = min(560, max(300, parent.width() - 48)) if parent is not None else 560
        self.setWordWrap(True)
        self.setMaximumWidth(limit)
        self.setMinimumWidth(min(360, limit))
        # Let unbroken paths / tracebacks wrap instead of stretching off-screen.
        display = re.sub(r"(\S{36})", "\\1\u200b", text)
        self.setText(display)
        self.adjustSize()
        self.move(
            max(12, (self.parentWidget().width() - self.width()) // 2),
            max(12, self.parentWidget().height() - self.height() - 78),
        )
        self.raise_()
        self.show()
        if not self._animated:
            self._fade.stop()
            self._slide.stop()
            self._effect.setOpacity(1.0)
            self._timer.start(msec)
            return
        target = self.pos()
        self.move(target.x(), target.y() + 10)
        self._slide.stop()
        self._slide.setStartValue(self.pos())
        self._slide.setEndValue(target)
        self._slide.start()
        self._fade.stop()
        self._fade.setStartValue(self._effect.opacity())
        self._fade.setEndValue(1.0)
        self._fade.start()
        self._timer.start(msec)

    def _dismiss(self) -> None:
        if not self._animated:
            self._effect.setOpacity(0.0)
            self.hide()
            return
        self._fade.stop()
        self._fade.setStartValue(self._effect.opacity())
        self._fade.setEndValue(0.0)
        self._fade.start()

    def _on_fade_finished(self) -> None:
        if self._effect.opacity() <= 0.01:
            self.hide()


# ------------------------------------------------------------------ transcript
_RTL_CHARS = re.compile(r"[\u0590-\u08FF\uFB1D-\uFDFF\uFE70-\uFEFF]")
_WORD_RE = re.compile(r"[\w\u200c'’-]+", re.UNICODE)

_RTL_LINE_HEIGHT = 184
_LTR_LINE_HEIGHT = 158
_PARAGRAPH_TOP_MARGIN = 18
_TOKEN_FADE_S = 0.30
_COMMIT_FADE_S = 0.22
_TEXT_FADE_S = 0.17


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
        self.document().setDocumentMargin(30)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
            | Qt.TextInteractionFlag.TextSelectableByKeyboard
        )
        self.setCursorWidth(2)
        self.viewport().setAutoFillBackground(False)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self._menu)
        self.setMouseTracking(True)

        # Floating per-paragraph actions (Copy / Edit) with a soft fade.
        self._hover_copy = QPushButton("Copy", self.viewport())
        self._hover_edit = QPushButton("Edit", self.viewport())
        for button, tip in (
            (self._hover_copy, "Copy this paragraph"),
            (self._hover_edit, "Edit this paragraph"),
        ):
            button.setObjectName("hoverAction")
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setFixedHeight(22)
            button.setToolTip(tip)
            button.hide()
        self._hover_effect_copy = QGraphicsOpacityEffect(self._hover_copy)
        self._hover_effect_copy.setOpacity(0.0)
        self._hover_copy.setGraphicsEffect(self._hover_effect_copy)
        self._hover_effect_edit = QGraphicsOpacityEffect(self._hover_edit)
        self._hover_effect_edit.setOpacity(0.0)
        self._hover_edit.setGraphicsEffect(self._hover_effect_edit)
        self._hover_copy.clicked.connect(self._copy_hovered)
        self._hover_edit.clicked.connect(self._edit_hovered)
        self._hover_index = -1
        self._hover_geometry: tuple[int, int, int] | None = None
        self._hover_anim: QVariantAnimation | None = None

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
        self._partial_color = QColor("#939AA5")

        self._reveal_timer = QTimer(self)
        self._reveal_timer.setInterval(58)
        self._reveal_timer.timeout.connect(self._reveal_tick)
        self._caret_on = True
        self._caret_timer = QTimer(self)
        self._caret_timer.setInterval(560)
        self._caret_timer.timeout.connect(self._blink)

        self._final_fmt = QTextCharFormat()
        self._partial_fmt = QTextCharFormat()
        self._stamp_fmt = QTextCharFormat()
        self._apply_typography()

        # "Jump to latest" pill appears when the reader scrolls up.
        self._jump = QPushButton("Jump to latest  ↓", self.viewport())
        self._jump.setObjectName("jumpButton")
        self._jump.setFixedHeight(26)
        self._jump.setCursor(Qt.CursorShape.PointingHandCursor)
        self._jump.setToolTip("Scroll to the newest text")
        self._jump.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self._jump.hide()
        self._jump_effect = QGraphicsOpacityEffect(self._jump)
        self._jump_effect.setOpacity(0.0)
        self._jump.setGraphicsEffect(self._jump_effect)
        self._jump_shown = False
        self._jump_anim: QPropertyAnimation | None = None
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
        self._font_size = size
        self._apply_typography()
        self.restore(blocks, partial)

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
            if self._jump_anim is not None:
                self._jump_anim.stop()
                self._jump_anim = None
            self._jump_effect.setOpacity(1.0 if self._jump_shown else 0.0)
            if not self._jump_shown:
                self._jump.hide()
            if self._hover_anim is not None:
                self._hover_anim.stop()
                self._hover_anim = None
            if self._hover_index >= 0:
                self._apply_hover_opacity(1.0)
            self._caret_timer.stop()
            self._caret_on = True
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
        self._caret_on = True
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
        self._caret_on = True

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
        self._caret_on = True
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
        self._caret_on = True

    def clear_transcript(self) -> None:
        self._clear_state()
        super().clear()
        self._after_change()

    # ---------------------------------------------------------------- helpers
    def _blink(self) -> None:
        if not self._partial_active:
            self._caret_timer.stop()
            return
        self._caret_on = not self._caret_on
        cursor = QTextCursor(self.document())
        cursor.movePosition(QTextCursor.MoveOperation.End)
        rect = self.cursorRect(cursor)
        # Repaint only the caret strip rather than the whole transcript.
        self.viewport().update(rect.adjusted(-2, -3, 8, 3))

    def paintEvent(self, event) -> None:  # noqa: N802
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
        color = QColor(theme.ACCENT)
        color.setAlpha(215 if self._caret_on else 45)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(color)
        height = max(12.0, rect.height() * 0.72)
        painter.drawRoundedRect(
            QRectF(rect.left() + 1.5, rect.top() + 3.0, 2.6, height), 1.3, 1.3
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
        self._caret_on = True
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
        if self._scroll_anim is None:
            animation = QPropertyAnimation(bar, b"value", self)
            animation.setDuration(190)
            animation.setEasingCurve(QEasingCurve.Type.OutCubic)
            self._scroll_anim = animation
        animation = self._scroll_anim
        animation.stop()
        animation.setStartValue(bar.value())
        animation.setEndValue(target)
        animation.start()

    def _on_scroll(self, value: int) -> None:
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
        y = max(8, viewport.height() - self._jump.height() - 12)
        self._jump.move(x, y)

    def _set_jump_visible(self, show: bool) -> None:
        show = bool(show)
        if show == self._jump_shown:
            if show:
                self._position_jump()
            return
        self._jump_shown = show
        if self._jump_anim is not None:
            self._jump_anim.stop()
            self._jump_anim = None
        if show:
            self._position_jump()
            self._jump.show()
            self._jump.raise_()
            if not self._animated:
                self._jump_effect.setOpacity(1.0)
                return
            start = float(self._jump_effect.opacity())
            animation = QPropertyAnimation(self._jump_effect, b"opacity", self)
            animation.setDuration(160)
            animation.setEasingCurve(QEasingCurve.Type.OutCubic)
            animation.setStartValue(start)
            animation.setEndValue(1.0)
            self._jump_anim = animation
            animation.start()
            return
        if not self._animated:
            self._jump_effect.setOpacity(0.0)
            self._jump.hide()
            return
        start = float(self._jump_effect.opacity())
        animation = QPropertyAnimation(self._jump_effect, b"opacity", self)
        animation.setDuration(130)
        animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        animation.setStartValue(start)
        animation.setEndValue(0.0)
        animation.finished.connect(self._hide_jump_if_idle)
        self._jump_anim = animation
        animation.start()

    def _hide_jump_if_idle(self) -> None:
        if not self._jump_shown:
            self._jump.hide()

    def _jump_latest(self) -> None:
        self._stick = True
        self._set_jump_visible(False)
        self._to_bottom()

    def resizeEvent(self, event) -> None:  # noqa: N802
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
        self._caret_on = True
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

    # ------------------------------------------------------- hover paragraph UI
    def _apply_hover_opacity(self, value) -> None:
        opacity = float(value)
        self._hover_effect_copy.setOpacity(opacity)
        self._hover_effect_edit.setOpacity(opacity)

    def _show_hover_controls(self) -> None:
        if not self._animated:
            self._hover_anim = None
            self._apply_hover_opacity(1.0)
            return
        if self._hover_anim is not None:
            self._hover_anim.stop()
        animation = QVariantAnimation(self)
        animation.setDuration(130)
        animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        animation.setStartValue(float(self._hover_effect_copy.opacity()))
        animation.setEndValue(1.0)
        animation.valueChanged.connect(self._apply_hover_opacity)
        self._hover_anim = animation
        animation.start()

    def _hide_hover(self) -> None:
        if self._hover_anim is not None:
            self._hover_anim.stop()
            self._hover_anim = None
        self._hover_effect_copy.setOpacity(0.0)
        self._hover_effect_edit.setOpacity(0.0)
        self._hover_copy.hide()
        self._hover_edit.hide()
        self._hover_index = -1
        self._hover_geometry = None

    def _copy_hovered(self) -> None:
        if 0 <= self._hover_index < len(self._blocks):
            self.block_copied.emit(self._blocks[self._hover_index][0])
        self._hide_hover()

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
        width = 92
        x = 8 if rtl else max(8, self.viewport().width() - width - 10)
        y = max(2, rect.top() - 1)
        if self._hover_index == index and self._hover_geometry == (x, y):
            return
        self._hover_index = index
        self._hover_geometry = (x, y)
        self._hover_copy.setGeometry(x, y, 44, 22)
        self._hover_edit.setGeometry(x + 48, y, 44, 22)
        self._hover_copy.show()
        self._hover_edit.show()
        self._hover_copy.raise_()
        self._hover_edit.raise_()
        self._show_hover_controls()

    def leaveEvent(self, event) -> None:  # noqa: N802
        super().leaveEvent(event)
        if self._hover_index >= 0:
            self._hide_hover()

    # ------------------------------------------------------------------- menu
    def _menu(self, pos) -> None:
        menu = FadeMenu(self)
        menu.set_animated(self._animated)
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
    """Small in-card find bar with match count."""

    query_changed = Signal(str)
    next_requested = Signal()
    previous_requested = Signal()
    closed = Signal()

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setObjectName("searchBar")
        self.setFixedHeight(40)
        self.setProperty("focused", False)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 4, 6, 4)
        layout.setSpacing(6)

        self.edit = QLineEdit()
        self.edit.setObjectName("searchEdit")
        self.edit.setPlaceholderText("Search transcript")
        self.edit.setClearButtonEnabled(True)
        self.edit.textChanged.connect(self.query_changed.emit)
        self.edit.returnPressed.connect(self.next_requested.emit)
        self.edit.installEventFilter(self)

        self.count = QLabel("")
        self.count.setObjectName("searchCount")
        self.count.setMinimumWidth(54)
        self.count.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

        prev = QPushButton("↑")
        nxt = QPushButton("↓")
        close = QPushButton("×")
        for button, tip in ((prev, "Previous match"), (nxt, "Next match"), (close, "Close")):
            button.setObjectName("searchButton")
            button.setFixedSize(26, 26)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setToolTip(tip)
        prev.setAccessibleName("Previous match")
        nxt.setAccessibleName("Next match")
        close.setAccessibleName("Close search")
        prev.clicked.connect(self.previous_requested.emit)
        nxt.clicked.connect(self.next_requested.emit)
        close.clicked.connect(self.close_bar)

        layout.addWidget(self.edit, 1)
        layout.addWidget(self.count)
        layout.addWidget(prev)
        layout.addWidget(nxt)
        layout.addWidget(close)
        self.hide()

    def eventFilter(self, watched, event) -> bool:  # noqa: N802
        if watched is self.edit and event.type() in (
            QEvent.Type.FocusIn,
            QEvent.Type.FocusOut,
        ):
            self.setProperty("focused", event.type() == QEvent.Type.FocusIn)
            self.style().unpolish(self)
            self.style().polish(self)
            self.update()
        return super().eventFilter(watched, event)

    def open(self) -> None:
        self.show()
        self.raise_()
        self.edit.setFocus()
        self.edit.selectAll()

    def close_bar(self) -> None:
        self.hide()
        self.closed.emit()

    def set_count(self, current: int, total: int) -> None:
        self.count.setText("" if total == 0 else f"{current}/{total}")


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
        self._expanded = False
        self._animated = True
        self._anim: QPropertyAnimation | None = None

        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 6, 8, 6)
        layout.setSpacing(10)

        self._message = QLabel("")
        self._message.setObjectName("bannerText")
        self._message.setWordWrap(True)

        self._progress = QProgressBar()
        self._progress.setObjectName("bannerProgress")
        self._progress.setTextVisible(False)
        self._progress.setFixedWidth(150)
        self._progress.hide()

        self._retry = QPushButton("Retry")
        self._retry.setObjectName("bannerAction")
        self._retry.setCursor(Qt.CursorShape.PointingHandCursor)
        self._retry.clicked.connect(self.retry_requested.emit)
        self._details = QPushButton("Details")
        self._details.setObjectName("bannerAction")
        self._details.setCursor(Qt.CursorShape.PointingHandCursor)
        self._details.clicked.connect(self.details_requested.emit)
        self._close = QPushButton("×")
        self._close.setObjectName("bannerClose")
        self._close.setCursor(Qt.CursorShape.PointingHandCursor)
        self._close.setFixedSize(24, 24)
        self._close.setToolTip("Dismiss")
        self._close.clicked.connect(self.hide_banner)

        layout.addWidget(self._message, 1)
        layout.addWidget(self._progress)
        layout.addWidget(self._retry)
        layout.addWidget(self._details)
        layout.addWidget(self._close)
        self.hide()

    def set_animated(self, animated: bool) -> None:
        self._animated = animated

    def _animate(self, height: int) -> None:
        if not self._animated:
            if self._anim is not None:
                self._anim.stop()
                self._anim = None
            self.setMaximumHeight(height)
            self.setVisible(height > 0)
            return
        if self._anim is not None:
            self._anim.stop()
        if height > 0:
            self.show()
        animation = QPropertyAnimation(self, b"maximumHeight", self)
        animation.setDuration(170)
        animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        animation.setStartValue(max(0, self.maximumHeight()))
        animation.setEndValue(height)
        if height == 0:
            animation.finished.connect(self.hide)
        self._anim = animation
        animation.start()

    def show_error(self, message: str) -> None:
        self._progress.hide()
        self._retry.show()
        self._details.show()
        self._message.setText(message)
        self._animate(60)

    def show_progress(self, message: str, percent: int) -> None:
        self._progress.show()
        self._retry.hide()
        self._details.hide()
        self._message.setText(message)
        self._progress.setValue(max(0, min(100, percent)))
        self._animate(60)

    def hide_banner(self) -> None:
        self._animate(0)
        self.dismissed.emit()


# ------------------------------------------------------------------ mini view
class MiniOverlay(QWidget):
    """Always-on-top two-line companion window."""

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
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.resize(500, 136)
        self._drag = None
        self._last_final = ""
        self._last_partial = ""

        shell = QFrame(self)
        shell.setObjectName("miniShell")
        shell.setGeometry(0, 0, 500, 136)
        self._shell = shell

        layout = QVBoxLayout(shell)
        layout.setContentsMargins(16, 10, 12, 12)
        layout.setSpacing(4)

        header = QHBoxLayout()
        header.setSpacing(6)
        self._mark = Mark(14, animated=True, interval=72)
        title = QLabel("VOX · LIVE")
        title.setObjectName("miniTitle")
        close = QPushButton("×")
        close.setObjectName("miniClose")
        close.setFixedSize(20, 20)
        close.setCursor(Qt.CursorShape.PointingHandCursor)
        close.setToolTip("Hide live overlay")
        close.clicked.connect(self.close_overlay)
        header.addWidget(self._mark)
        header.addWidget(title)
        header.addStretch(1)
        header.addWidget(close)

        self._final = QLabel("")
        self._final.setObjectName("miniFinal")
        self._final.setWordWrap(True)
        self._partial = QLabel("")
        self._partial.setObjectName("miniPartial")
        self._partial.setWordWrap(True)

        layout.addLayout(header)
        layout.addWidget(self._final, 1)
        layout.addWidget(self._partial, 1)

    def set_animated(self, animated: bool) -> None:
        self._mark.set_animated(animated)

    def update_text(self, final: str, partial: str) -> None:
        if final != self._last_final:
            self._last_final = final
            self._final.setText(final)
        if partial != self._last_partial:
            self._last_partial = partial
            self._partial.setText(partial)

    def close_overlay(self) -> None:
        self.hide()
        self.closed.emit()

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag = event.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        if self._drag is not None and event.buttons() & Qt.MouseButton.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag)

    def mouseReleaseEvent(self, _event) -> None:  # noqa: N802
        self._drag = None


# ------------------------------------------------------------------ live card
class CardFrame(QFrame):
    """Card with a slow accent breathing border while listening."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("card")
        self._live = False
        self._animated = True
        self._phase = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(72)
        self._timer.timeout.connect(self._tick)

    def set_live(self, live: bool, animated: bool = True) -> None:
        self._live = bool(live)
        self._animated = bool(animated)
        if self._live and self._animated and self.isVisible():
            if not self._timer.isActive():
                self._timer.start()
        else:
            self._timer.stop()
            self._phase = 0.0
        self.update()

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        if self._live and self._animated and not self._timer.isActive():
            self._timer.start()

    def hideEvent(self, event) -> None:  # noqa: N802
        super().hideEvent(event)
        self._timer.stop()

    def _tick(self) -> None:
        self._phase = (self._phase + 0.085) % (2 * math.pi)
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        super().paintEvent(event)
        if not self._live:
            return
        if self._timer.isActive():
            pulse = 0.5 + 0.5 * math.sin(self._phase)
        else:
            # Reduced motion: a steady, understated accent edge.
            pulse = 0.55
        color = _mix(QColor(theme.BORDER), QColor("#4E6328"), 0.30 + 0.70 * pulse)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        pen = QPen(color)
        pen.setWidthF(1.1)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(
            QRectF(0.55, 0.55, self.width() - 1.1, self.height() - 1.1), 13.5, 13.5
        )
        # Thin, low-contrast sheen along the top edge.
        sheen = QLinearGradient(18.0, 0.0, self.width() - 18.0, 0.0)
        sheen.setColorAt(0.0, QColor(255, 255, 255, 0))
        sheen.setColorAt(0.5, QColor(255, 255, 255, int(14 + 16 * pulse)))
        sheen.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(sheen, 1.0))
        painter.drawLine(QPointF(18.0, 1.2), QPointF(self.width() - 18.0, 1.2))
        painter.end()
