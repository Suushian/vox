"""Small, dependency-free widgets that define the app's visual language."""

from __future__ import annotations

import re
from collections import deque

from PySide6.QtCore import (
    QAbstractAnimation,
    QEasingCurve,
    QPoint,
    QPropertyAnimation,
    QRectF,
    QVariantAnimation,
    Qt,
    QTimer,
    Signal,
)
from PySide6.QtGui import (
    QColor,
    QFont,
    QPainter,
    QPainterPath,
    QPen,
    QTextBlockFormat,
    QTextCharFormat,
    QTextCursor,
    QTextOption,
)
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QPushButton,
    QFrame,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListView,
    QMenu,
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


# --------------------------------------------------------------------------- mark
class Mark(QWidget):
    """The product mark: three signal bars."""

    def __init__(self, size: int = 20, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._size = size
        self.setFixedSize(size, size)

    def paintEvent(self, _event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(theme.ACCENT))
        w = self._size / 5.2
        gap = (self._size - 3 * w) / 2
        heights = (0.46, 1.0, 0.68)
        for i, h in enumerate(heights):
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
        self._phase = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(50)
        self._timer.timeout.connect(self._tick)
        self.setFixedSize(10, 10)

    def set_color(self, color: str) -> None:
        self._color = QColor(color)
        self.update()

    def set_pulsing(self, pulsing: bool, animated: bool = True) -> None:
        self._pulsing = pulsing
        self._phase = 0.0
        if pulsing and animated:
            self._timer.start()
        else:
            self._timer.stop()
            self.update()

    def _tick(self) -> None:
        import math

        self._phase = (self._phase + 0.11) % (2 * math.pi)
        self.update()

    def paintEvent(self, _event) -> None:  # noqa: N802
        import math

        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        pulse = 0.5 + 0.5 * math.sin(self._phase) if self._pulsing else 0.0
        glow = QColor(self._color)
        glow.setAlpha(int(30 + 55 * pulse))
        radius = 10 + 3 * pulse
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(glow)
        p.drawEllipse(QRectF((10 - radius) / 2, (10 - radius) / 2, radius, radius))
        p.setBrush(self._color)
        p.drawEllipse(QRectF(2.6, 2.6, 4.8, 4.8))
        p.end()


# ----------------------------------------------------------------- level meter
class LevelMeter(QWidget):
    """A compact rolling audio-level meter."""

    BARS = 14

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedSize(76, 18)
        self._levels: deque[float] = deque([0.0] * self.BARS, maxlen=self.BARS)
        self._pending = 0.0
        self._active = False
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(45)

    def set_level(self, value: float) -> None:
        if value > self._pending:
            self._pending = value

    def set_active(self, active: bool) -> None:
        self._active = active
        if not active:
            self._pending = 0.0

    def _tick(self) -> None:
        if self._active:
            value = min(1.0, (self._pending ** 0.62) * 2.6)
        else:
            value = 0.0
        self._pending *= 0.25
        self._levels.append(value)
        self.update()

    def paintEvent(self, _event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        bar_w, gap = 3.0, 3.2
        total = self.BARS * bar_w + (self.BARS - 1) * gap
        x0 = (self.width() - total) / 2
        base_y = self.height() - 2
        for i, level in enumerate(self._levels):
            alpha = 30 + int(190 * (i / (self.BARS - 1)) ** 1.4)
            color = QColor(theme.ACCENT)
            color.setAlpha(max(18, int(alpha * (0.35 + 0.65 * min(1.0, level * 1.4)))))
            if level < 0.02:
                color = QColor(theme.BORDER_2)
                color.setAlpha(150)
            h = 2.0 + level * (self.height() - 5)
            p.setBrush(color)
            p.drawRoundedRect(
                QRectF(x0 + i * (bar_w + gap), base_y - h, bar_w, h), 1.5, 1.5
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
        super().showEvent(event)
        if not self._animated:
            self.setWindowOpacity(1.0)
            return
        animation = QPropertyAnimation(self, b"windowOpacity", self)
        animation.setDuration(130)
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
        animation = QPropertyAnimation(window, b"windowOpacity", self)
        animation.setDuration(120)
        animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        animation.setStartValue(0.0)
        animation.setEndValue(1.0)
        self._anim = animation
        animation.start()


# ---------------------------------------------------------------------- select
class Select(QComboBox):
    """Flat combo box with a hand-drawn chevron."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._view = FadeListView(self)
        self.setView(self._view)
        self.setMaxVisibleItems(9)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

    def set_animated(self, animated: bool) -> None:
        self._view.set_animated(animated)

    def paintEvent(self, event) -> None:  # noqa: N802
        super().paintEvent(event)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        pen = QPen(QColor(theme.MUTED if self.isEnabled() else theme.FAINT))
        pen.setWidthF(1.3)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        x = self.width() - 17
        y = self.height() / 2 - 1.5
        path = QPainterPath()
        path.moveTo(x - 3.4, y)
        path.lineTo(x, y + 3.3)
        path.lineTo(x + 3.4, y)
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
        self._index = 0
        self._menu = FadeMenu(self)
        self._actions: dict[str, object] = {}
        self.clicked.connect(self._show_menu)
        self._build_menu()
        self._sync()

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
                action.triggered.connect(
                    lambda _checked=False, idx=index: self.setCurrentIndex(idx)
                )
                self._actions[key] = action

    def _show_menu(self) -> None:
        self._menu.popup(self.mapToGlobal(QPoint(0, self.height() + 6)))

    def set_animated(self, animated: bool) -> None:
        self._menu.set_animated(animated)

    def _sync(self) -> None:
        text = self.currentText()
        short = text if len(text) <= 13 else text.split()[0]
        self.setText(f"{short}  ▾")
        for key, action in self._actions.items():
            action.setChecked(key == self.currentData())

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
        self._slide.setDuration(200)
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


def _stamp(seconds: float) -> str:
    seconds = max(0, int(seconds))
    return f"{seconds // 60:02d}:{seconds % 60:02d}"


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
        self.document().setDocumentMargin(28)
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

        self._hover_copy = QPushButton("Copy", self.viewport())
        self._hover_edit = QPushButton("Edit", self.viewport())
        for button in (self._hover_copy, self._hover_edit):
            button.setObjectName("hoverAction")
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setFixedHeight(22)
            button.hide()
        self._hover_copy.clicked.connect(self._copy_hovered)
        self._hover_edit.clicked.connect(self._edit_hovered)
        self._hover_index = -1
        self._hover_side = "right"

        self._font_size = 17
        self._timestamps = False
        self._committed_len = 0
        self._partial_active = False
        self._partial_text = ""
        self._partial_from = 0.0
        self._blocks: list[tuple[str, float]] = []
        self._stick = True
        self._auto_scrolling = False
        self._animated = True
        self._text_anim: QVariantAnimation | None = None
        self._text_range: tuple[int, int, QColor] | None = None
        self._scroll_anim: QPropertyAnimation | None = None
        self._live_target = ""
        self._live_pending = ""
        self._live_start_pos = 0
        self._token_anims: list[QVariantAnimation] = []
        self._commit_anim: QVariantAnimation | None = None
        self._commit_range: tuple[int, int] | None = None
        self._pending_commit: tuple[str, float] | None = None
        self._partial_color = QColor("#8F959E")
        self._reveal_timer = QTimer(self)
        self._reveal_timer.setInterval(55)
        self._reveal_timer.timeout.connect(self._reveal_tick)
        self._caret_on = True
        self._caret_timer = QTimer(self)
        self._caret_timer.setInterval(560)
        self._caret_timer.timeout.connect(self._blink)
        self._caret_timer.start()

        self._final_fmt = QTextCharFormat()
        self._partial_fmt = QTextCharFormat()
        self._stamp_fmt = QTextCharFormat()
        self._apply_typography()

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
        self._stamp_fmt.setForeground(QColor(theme.FAINT))
        self._stamp_fmt.setFont(small)

    def set_font_size(self, size: int) -> None:
        if size == self._font_size:
            return
        self._font_size = size
        self._apply_typography()
        # Re-render existing content with the new type scale.
        self._reveal_timer.stop()
        self._stop_token_anims(finalize=False)
        self._stop_commit_anim()
        self._stop_text_animation()
        blocks = list(self._blocks)
        partial = self._live_target or self._partial_text
        partial_from = self._partial_from
        self._committed_len = 0
        self._partial_active = False
        self._partial_text = ""
        self._live_target = ""
        self._live_pending = ""
        self._pending_commit = None
        self._live_start_pos = 0
        self._blocks = []
        super().clear()
        for text, start in blocks:
            self.add_final(text, start)
        if partial:
            self.set_partial(partial, partial_from)

    def set_timestamps(self, enabled: bool) -> None:
        self._timestamps = enabled

    def set_animated(self, animated: bool) -> None:
        self._animated = animated
        if not animated:
            if self._partial_active:
                self._flush_pending()
                if self._pending_commit is not None:
                    self._finish_pending_commit()
                elif self._partial_text:
                    self._paint_solid(
                        self._live_start_pos,
                        len(self._partial_text),
                        self._partial_color,
                    )
                self.changed.emit()
            self._stop_text_animation()
            if self._scroll_anim is not None:
                self._scroll_anim.stop()

    # --------------------------------------------------------------- mutation
    def _paint_solid(self, start: int, length: int, color: QColor) -> None:
        if length <= 0 or start < 0:
            return
        if start + length > self.document().characterCount():
            return
        cursor = QTextCursor(self.document())
        cursor.setPosition(start)
        cursor.setPosition(start + length, QTextCursor.MoveMode.KeepAnchor)
        fmt = QTextCharFormat()
        fmt.setForeground(QColor(color))
        cursor.mergeCharFormat(fmt)

    def _stop_token_anims(self, finalize: bool = True) -> None:
        for animation in list(self._token_anims):
            animation.stop()
        self._token_anims.clear()
        if finalize and self._partial_active:
            self._paint_solid(
                self._live_start_pos, len(self._partial_text), self._partial_color
            )

    def _stop_commit_anim(self) -> None:
        if self._commit_anim is not None:
            self._commit_anim.stop()
            self._commit_anim = None
        if self._commit_range is not None:
            start, length = self._commit_range
            self._paint_solid(start, length, QColor(theme.TEXT))
            self._commit_range = None

    def _animate_token(self, start: int, length: int) -> None:
        if length <= 0:
            return
        if not self._animated:
            self._paint_solid(start, length, self._partial_color)
            return
        base = QColor(self._partial_color)
        animation = QVariantAnimation(self)
        animation.setDuration(300)
        animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        animation.setStartValue(0.0)
        animation.setEndValue(1.0)

        def apply(value: float) -> None:
            if start + length > self.document().characterCount():
                return
            color = QColor(base)
            color.setAlphaF(0.08 + 0.92 * float(value))
            cursor = QTextCursor(self.document())
            cursor.setPosition(start)
            cursor.setPosition(start + length, QTextCursor.MoveMode.KeepAnchor)
            fmt = QTextCharFormat()
            fmt.setForeground(color)
            cursor.mergeCharFormat(fmt)

        def finished() -> None:
            apply(1.0)
            if animation in self._token_anims:
                self._token_anims.remove(animation)

        animation.valueChanged.connect(apply)
        animation.finished.connect(finished)
        self._token_anims.append(animation)
        animation.start()

    def _partial_start(self) -> int:
        last = max(0, self.document().characterCount() - 1)
        return min(max(0, self._committed_len), last)

    def _paint_text_range(
        self, start: int, length: int, base: QColor, value: float
    ) -> None:
        if start < 0 or start + length > self.document().characterCount():
            return
        tinted = QColor(base)
        tinted.setAlphaF(0.35 + 0.65 * float(value))
        cursor = QTextCursor(self.document())
        cursor.setPosition(start)
        cursor.setPosition(start + length, QTextCursor.MoveMode.KeepAnchor)
        fmt = QTextCharFormat()
        fmt.setForeground(tinted)
        cursor.mergeCharFormat(fmt)

    def _stop_text_animation(self) -> None:
        if self._text_anim is not None:
            self._text_anim.stop()
            self._text_anim = None
        if self._text_range is not None:
            start, length, base = self._text_range
            self._paint_text_range(start, length, base, 1.0)
            self._text_range = None

    def _animate_text(self, start: int, length: int, color: str) -> None:
        if not self._animated or length <= 0:
            return
        self._stop_text_animation()
        base = QColor(color)
        self._text_range = (start, length, base)
        animation = QVariantAnimation(self)
        animation.setDuration(170)
        animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        animation.setStartValue(0.0)
        animation.setEndValue(1.0)
        animation.valueChanged.connect(
            lambda value: self._paint_text_range(start, length, base, value)
        )
        animation.finished.connect(
            lambda: self._paint_text_range(start, length, base, 1.0)
        )
        self._text_anim = animation
        animation.start()

    def _start_live(self, start: float) -> None:
        if self._partial_active:
            return
        cursor = QTextCursor(self.document())
        cursor.movePosition(QTextCursor.MoveOperation.End)
        if self._committed_len:
            cursor.insertText("\n")
        self._partial_active = True
        self._partial_text = ""
        self._live_target = ""
        self._live_pending = ""
        self._partial_from = start
        self._live_start_pos = cursor.position()
        self._after_change()

    def _remove_live(self) -> None:
        if not self._partial_active:
            return
        self._reveal_timer.stop()
        self._stop_token_anims(finalize=False)
        self._stop_text_animation()
        cursor = QTextCursor(self.document())
        start = self._live_start_pos - (1 if self._committed_len else 0)
        cursor.setPosition(max(0, start))
        cursor.movePosition(QTextCursor.MoveOperation.End, QTextCursor.MoveMode.KeepAnchor)
        cursor.removeSelectedText()
        self._partial_active = False
        self._partial_text = ""
        self._live_target = ""
        self._live_pending = ""
        self._pending_commit = None
        self._live_start_pos = 0
        self._after_change()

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

    def _queue_pending(self, text: str) -> None:
        self._live_pending = text
        if not text:
            self._reveal_timer.stop()
            return
        self._set_reveal_speed()
        if not self._reveal_timer.isActive():
            self._reveal_timer.start()

    def _set_reveal_speed(self) -> None:
        words = len(self._live_pending.split())
        if words > 20:
            self._reveal_timer.setInterval(22)
        elif words > 10:
            self._reveal_timer.setInterval(35)
        else:
            self._reveal_timer.setInterval(60)

    def _next_chunk(self) -> str:
        pending = self._live_pending
        if not pending:
            return ""
        match = re.match(r"\s*\S+\s*", pending)
        return match.group(0) if match is not None else pending

    def _format_live_block(self) -> None:
        block = self.document().lastBlock()
        if not block.isValid():
            return
        fmt = QTextBlockFormat()
        height = QTextBlockFormat.LineHeightTypes.ProportionalHeight.value
        rtl = bool(_RTL_CHARS.search(block.text()))
        fmt.setLayoutDirection(
            Qt.LayoutDirection.RightToLeft if rtl else Qt.LayoutDirection.LeftToRight
        )
        fmt.setAlignment(
            (Qt.AlignmentFlag.AlignRight if rtl else Qt.AlignmentFlag.AlignLeft)
            | Qt.AlignmentFlag.AlignAbsolute
        )
        fmt.setLineHeight(184 if rtl else 158, height)
        fmt.setTopMargin(18 if block.blockNumber() else 0)
        QTextCursor(block).setBlockFormat(fmt)

    def _reveal_tick(self) -> None:
        if not self._partial_active or not self._live_pending:
            self._reveal_timer.stop()
            if self._partial_active:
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
        self._live_pending = self._live_pending[len(chunk) :]
        if self._live_pending:
            self._set_reveal_speed()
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
            self._finish_pending_commit()

    def _finish_pending_commit(self) -> None:
        if self._pending_commit is None or self._live_pending:
            return
        text, start = self._pending_commit
        self._pending_commit = None
        self._commit_live(text, start)

    def _reconcile_live(self, new_text: str, allow_shrink: bool) -> None:
        visible = self._partial_text
        if new_text.startswith(visible):
            self._queue_pending(new_text[len(visible) :])
            return
        if allow_shrink and visible.startswith(new_text):
            self._reveal_timer.stop()
            self._stop_token_anims(finalize=False)
            cursor = QTextCursor(self.document())
            cursor.setPosition(self._live_start_pos + len(new_text))
            cursor.movePosition(
                QTextCursor.MoveOperation.End, QTextCursor.MoveMode.KeepAnchor
            )
            cursor.removeSelectedText()
            self._partial_text = new_text
            self._queue_pending("")
            self._paint_solid(
                self._live_start_pos, len(self._partial_text), self._partial_color
            )
            return
        common = self._common_prefix(visible, new_text)
        suffix = self._common_suffix(visible, new_text, common)
        self._reveal_timer.stop()
        self._stop_token_anims(finalize=False)

        if suffix > 0:
            # Punctuation or a word changed in the middle: edit only that span
            # and keep the already-typed tail untouched.
            start = self._live_start_pos + common
            end = self._live_start_pos + len(visible) - suffix
            cursor = QTextCursor(self.document())
            cursor.setPosition(start)
            cursor.setPosition(end, QTextCursor.MoveMode.KeepAnchor)
            cursor.removeSelectedText()
            middle = new_text[common : len(new_text) - suffix]
            if middle:
                cursor = QTextCursor(self.document())
                cursor.setPosition(start)
                cursor.insertText(middle, self._partial_fmt)
            self._partial_text = new_text
            self._live_pending = ""
            self._format_live_block()
            self._paint_solid(
                self._live_start_pos, len(self._partial_text), self._partial_color
            )
            return

        cursor = QTextCursor(self.document())
        cursor.setPosition(self._live_start_pos + common)
        cursor.movePosition(QTextCursor.MoveOperation.End, QTextCursor.MoveMode.KeepAnchor)
        cursor.removeSelectedText()
        self._partial_text = visible[:common]
        self._queue_pending(new_text[common:])
        self._format_live_block()
        if self._partial_text:
            self._paint_solid(
                self._live_start_pos, len(self._partial_text), self._partial_color
            )

    def set_partial(self, text: str, start: float = 0.0) -> None:
        text = text.strip()
        if not text:
            if self._partial_active:
                self._remove_live()
            return
        if not self._partial_active:
            self._start_live(start)
        self._partial_from = start
        self._live_target = text
        self._reconcile_live(text, allow_shrink=False)
        if self._stick:
            self._to_bottom()
        self.changed.emit()

    def _flush_pending(self) -> None:
        if not self._live_pending:
            return
        cursor = QTextCursor(self.document())
        cursor.movePosition(QTextCursor.MoveOperation.End)
        cursor.insertText(self._live_pending, self._partial_fmt)
        self._partial_text += self._live_pending
        self._live_pending = ""
        self._reveal_timer.stop()

    def _tween_to_final(self, start: int, length: int) -> None:
        self._stop_commit_anim()
        if not self._animated or length <= 0:
            self._paint_solid(start, length, QColor(theme.TEXT))
            return
        self._commit_range = (start, length)
        animation = QVariantAnimation(self)
        animation.setDuration(220)
        animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        animation.setStartValue(0.0)
        animation.setEndValue(1.0)
        begin = QColor(self._partial_color)
        end = QColor(theme.TEXT)

        def apply(value: float) -> None:
            if start + length > self.document().characterCount():
                return
            color = QColor(
                int(begin.red() + (end.red() - begin.red()) * value),
                int(begin.green() + (end.green() - begin.green()) * value),
                int(begin.blue() + (end.blue() - begin.blue()) * value),
            )
            self._paint_solid(start, length, color)

        animation.valueChanged.connect(apply)
        animation.finished.connect(lambda: self._paint_solid(start, length, end))
        self._commit_anim = animation
        animation.start()

    def _commit_live(self, text: str, start: float) -> None:
        self._reveal_timer.stop()
        self._flush_pending()
        visible = self._partial_text
        common = self._common_prefix(visible, text)
        if common < len(visible):
            self._stop_token_anims(finalize=False)
            cursor = QTextCursor(self.document())
            cursor.setPosition(self._live_start_pos + common)
            cursor.movePosition(
                QTextCursor.MoveOperation.End, QTextCursor.MoveMode.KeepAnchor
            )
            cursor.removeSelectedText()
            visible = visible[:common]
            self._partial_text = visible
        if len(visible) < len(text):
            cursor = QTextCursor(self.document())
            cursor.movePosition(QTextCursor.MoveOperation.End)
            cursor.insertText(text[len(visible) :], self._final_fmt)
            self._partial_text = text
        self._stop_token_anims(finalize=False)

        text_start = self._live_start_pos
        if self._timestamps:
            cursor = QTextCursor(self.document())
            cursor.setPosition(text_start)
            cursor.insertText(f"{_stamp(start)}   ", self._stamp_fmt)
            text_start += len(f"{_stamp(start)}   ")

        total = len(text)
        self._tween_to_final(text_start, total)
        self._committed_len = text_start + total
        self._blocks.append((text, start))
        self._partial_active = False
        self._partial_text = ""
        self._live_target = ""
        self._live_pending = ""
        self._pending_commit = None
        self._live_start_pos = 0
        self._after_change()

    def _append_committed(self, text: str, start: float) -> None:
        cursor = QTextCursor(self.document())
        cursor.movePosition(QTextCursor.MoveOperation.End)
        if self._committed_len:
            cursor.insertText("\n")
        if self._timestamps:
            cursor.insertText(f"{_stamp(start)}   ", self._stamp_fmt)
        text_start = cursor.position()
        cursor.insertText(text, self._final_fmt)
        self._committed_len = cursor.position()
        self._blocks.append((text, start))
        self._after_change()
        self._animate_text(text_start, len(text), theme.TEXT)

    def add_final(self, text: str, start: float = 0.0) -> None:
        text = text.strip()
        if not text:
            return
        if not self._partial_active:
            self._append_committed(text, start)
            return
        visible = self._partial_text
        if text == visible and not self._live_pending:
            self._commit_live(text, start)
            return
        common = self._common_prefix(visible, text)
        if visible and common < min(3, len(visible), len(text)) and not visible.startswith(text):
            self._pending_commit = None
            self._commit_live(text, start)
            return
        self._pending_commit = (text, start)
        self._live_target = text
        self._reconcile_live(text, allow_shrink=True)
        if self._partial_text == text and not self._live_pending:
            self._finish_pending_commit()

    def promote_partial(self) -> None:
        """Commit a live block when a session ends mid-utterance."""
        if not self._partial_active:
            return
        text = self._live_target or self._partial_text
        if not text:
            self._remove_live()
            return
        self._pending_commit = None
        self._commit_live(text, self._partial_from)

    def set_final_text(self, text: str) -> None:
        """Replace the whole document (used after a restyle)."""
        self.clear_transcript()
        if text.strip():
            self.add_final(text)

    def clear_transcript(self) -> None:
        self._reveal_timer.stop()
        self._stop_token_anims(finalize=False)
        self._stop_commit_anim()
        self._stop_text_animation()
        self._committed_len = 0
        self._partial_active = False
        self._partial_text = ""
        self._live_target = ""
        self._live_pending = ""
        self._pending_commit = None
        self._live_start_pos = 0
        self._blocks = []
        super().clear()
        self._after_change()

    # ---------------------------------------------------------------- helpers
    def _blink(self) -> None:
        if not self._partial_active:
            return
        self._caret_on = not self._caret_on
        self.viewport().update()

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

    def _after_change(self) -> None:
        block = self.document().firstBlock()
        fmt = QTextBlockFormat()
        height = QTextBlockFormat.LineHeightTypes.ProportionalHeight.value
        while block.isValid():
            rtl = bool(_RTL_CHARS.search(block.text()))
            fmt.setLayoutDirection(
                Qt.LayoutDirection.RightToLeft if rtl else Qt.LayoutDirection.LeftToRight
            )
            fmt.setAlignment(
                (Qt.AlignmentFlag.AlignRight if rtl else Qt.AlignmentFlag.AlignLeft)
                | Qt.AlignmentFlag.AlignAbsolute
            )
            # Persian and Arabic scripts need more leading than Latin text.
            fmt.setLineHeight(184 if rtl else 158, height)
            fmt.setTopMargin(0 if block.blockNumber() == 0 else 18)
            cursor = QTextCursor(block)
            cursor.setBlockFormat(fmt)
            block = block.next()
        self._caret_on = True
        if self._stick:
            QTimer.singleShot(0, self._to_bottom)
        self.changed.emit()

    def _to_bottom(self) -> None:
        bar = self.verticalScrollBar()
        target = bar.maximum()
        if not self._animated or abs(target - bar.value()) < 4:
            self._auto_scrolling = True
            bar.setValue(target)
            self._auto_scrolling = False
            return
        if self._scroll_anim is not None:
            self._scroll_anim.stop()
        animation = QPropertyAnimation(bar, b"value", self)
        animation.setDuration(190)
        animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        animation.setStartValue(bar.value())
        animation.setEndValue(target)
        self._scroll_anim = animation
        animation.start()

    def _on_scroll(self, value: int) -> None:
        if self._auto_scrolling:
            return
        if (
            self._scroll_anim is not None
            and self._scroll_anim.state() == QAbstractAnimation.State.Running
        ):
            return
        self._stick = value >= self.verticalScrollBar().maximum() - 6

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        if self._stick:
            self._to_bottom()

    def is_empty(self) -> bool:
        return not self._blocks and not self._partial_text

    def committed_text(self) -> str:
        return " ".join(text for text, _ in self._blocks).strip()

    def pending_final_text(self) -> str | None:
        return self._pending_commit[0] if self._pending_commit else None

    def plain_text(self) -> str:
        return self.document().toPlainText().strip()

    def word_count(self) -> int:
        return len(
            re.findall(r"[\w\u200c'’-]+", self.plain_text(), flags=re.UNICODE)
        )

    def copy_all(self) -> str:
        text = self.plain_text()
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
        return list(self._blocks)

    def partial_state(self) -> tuple[str, float] | None:
        if self._partial_active and self._partial_text:
            return self._partial_text, self._partial_from
        return None

    def restore(self, blocks: list[tuple[str, float]], partial: tuple[str, float] | None = None) -> None:
        self._reveal_timer.stop()
        self._stop_token_anims(finalize=False)
        self._stop_commit_anim()
        self._stop_text_animation()
        self._committed_len = 0
        self._partial_active = False
        self._partial_text = ""
        self._live_target = ""
        self._live_pending = ""
        self._pending_commit = None
        self._live_start_pos = 0
        self._blocks = []
        super().clear()
        for text, start in blocks:
            self.add_final(text, start)
        if partial:
            self.set_partial(*partial)
        self._after_change()

    def update_block(self, index: int, text: str) -> None:
        if 0 <= index < len(self._blocks):
            _, start = self._blocks[index]
            self._blocks[index] = (text.strip(), start)
            self.restore(self._blocks, self.partial_state())

    def _hide_hover(self) -> None:
        self._hover_copy.hide()
        self._hover_edit.hide()
        self._hover_index = -1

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
        block = self.cursorForPosition(event.position().toPoint()).block()
        index = block.blockNumber()
        if index < 0 or index >= len(self._blocks):
            self._hide_hover()
            return
        self._hover_index = index
        rect = self.cursorRect(QTextCursor(block))
        text = self._blocks[index][0]
        rtl = bool(_RTL_CHARS.search(text))
        width = 92
        x = 8 if rtl else max(8, self.viewport().width() - width - 10)
        y = max(2, rect.top() - 1)
        self._hover_copy.setGeometry(x, y, 44, 22)
        self._hover_edit.setGeometry(x + 48, y, 44, 22)
        self._hover_copy.show()
        self._hover_edit.show()
        self._hover_copy.raise_()
        self._hover_edit.raise_()

    def leaveEvent(self, event) -> None:  # noqa: N802
        super().leaveEvent(event)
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
        act_all.setEnabled(bool(self.plain_text()))
        act_all.triggered.connect(self.copy_all)
        menu.addSeparator()
        act_sel = menu.addAction("Select all")
        act_sel.triggered.connect(self.selectAll)
        act_clear = menu.addAction("Clear")
        act_clear.setEnabled(bool(self.plain_text()))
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
        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 4, 6, 4)
        layout.setSpacing(6)

        self.edit = QLineEdit()
        self.edit.setObjectName("searchEdit")
        self.edit.setPlaceholderText("Search transcript")
        self.edit.setClearButtonEnabled(True)
        self.edit.textChanged.connect(lambda text: self.query_changed.emit(text))
        self.edit.returnPressed.connect(self.next_requested.emit)

        self.count = QLabel("")
        self.count.setObjectName("searchCount")
        self.count.setMinimumWidth(54)
        self.count.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

        prev = QPushButton("↑")
        nxt = QPushButton("↓")
        close = QPushButton("✕")
        for button, tip in ((prev, "Previous match"), (nxt, "Next match"), (close, "Close")):
            button.setObjectName("searchButton")
            button.setFixedSize(26, 26)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setToolTip(tip)
        prev.clicked.connect(self.previous_requested.emit)
        nxt.clicked.connect(self.next_requested.emit)
        close.clicked.connect(self.close_bar)

        layout.addWidget(self.edit, 1)
        layout.addWidget(self.count)
        layout.addWidget(prev)
        layout.addWidget(nxt)
        layout.addWidget(close)
        self.hide()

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
        layout.setContentsMargins(14, 6, 8, 6)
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
        self._retry.clicked.connect(self.retry_requested.emit)
        self._details = QPushButton("Details")
        self._details.setObjectName("bannerAction")
        self._details.clicked.connect(self.details_requested.emit)
        self._close = QPushButton("✕")
        self._close.setObjectName("bannerClose")
        self._close.setFixedSize(24, 24)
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
        self.resize(500, 132)
        self._drag = None

        shell = QFrame(self)
        shell.setObjectName("miniShell")
        shell.setGeometry(0, 0, 500, 132)
        self._shell = shell

        layout = QVBoxLayout(shell)
        layout.setContentsMargins(16, 10, 12, 12)
        layout.setSpacing(4)

        header = QHBoxLayout()
        mark = Mark(14)
        title = QLabel("VOX · LIVE")
        title.setObjectName("miniTitle")
        close = QPushButton("✕")
        close.setObjectName("miniClose")
        close.setFixedSize(20, 20)
        close.clicked.connect(self.close_overlay)
        header.addWidget(mark)
        header.addSpacing(6)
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

    def update_text(self, final: str, partial: str) -> None:
        self._final.setText(final)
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
        self._phase = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(60)
        self._timer.timeout.connect(self._tick)

    def set_live(self, live: bool, animated: bool = True) -> None:
        self._live = live
        if live and animated:
            self._timer.start()
        else:
            self._timer.stop()
            self._phase = 0.0
            self.update()

    def _tick(self) -> None:
        self._phase = (self._phase + 0.07) % 6.28318
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        import math

        super().paintEvent(event)
        if not self._live:
            return
        pulse = 0.5 + 0.5 * math.sin(self._phase)
        start = QColor(theme.BORDER)
        end = QColor("#39481E")
        color = QColor(
            int(start.red() + (end.red() - start.red()) * pulse),
            int(start.green() + (end.green() - start.green()) * pulse),
            int(start.blue() + (end.blue() - start.blue()) * pulse),
        )
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        pen = QPen(color)
        pen.setWidth(1)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(QRectF(0.5, 0.5, self.width() - 1, self.height() - 1), 12, 12)
        painter.end()
