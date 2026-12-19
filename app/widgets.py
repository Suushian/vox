"""Small, dependency-free widgets that define the app's visual language."""

from __future__ import annotations

import re
from collections import deque

from PySide6.QtCore import (
    QEasingCurve,
    QPropertyAnimation,
    QRectF,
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
    QFrame,
    QGraphicsOpacityEffect,
    QLabel,
    QListView,
    QTextEdit,
    QWidget,
)

from app import theme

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
        self.setFixedSize(10, 10)

    def set_color(self, color: str) -> None:
        self._color = QColor(color)
        self.update()

    def paintEvent(self, _event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        glow = QColor(self._color)
        glow.setAlpha(48)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(glow)
        p.drawEllipse(QRectF(0, 0, 10, 10))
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


# ---------------------------------------------------------------------- select
class Select(QComboBox):
    """Flat combo box with a hand-drawn chevron."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setView(QListView(self))
        self.setMaxVisibleItems(9)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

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
        self._fade.setDuration(160)
        self._fade.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._fade.finished.connect(self._on_fade_finished)

        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._dismiss)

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
        self._fade.stop()
        self._fade.setStartValue(self._effect.opacity())
        self._fade.setEndValue(1.0)
        self._fade.start()
        self._timer.start(msec)

    def _dismiss(self) -> None:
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

        self._font_size = 17
        self._timestamps = False
        self._committed_len = 0
        self._partial_active = False
        self._partial_text = ""
        self._partial_from = 0.0
        self._blocks: list[tuple[str, float]] = []
        self._stick = True
        self._auto_scrolling = False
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

        italic = QFont(body)
        italic.setItalic(True)
        self._partial_fmt = QTextCharFormat()
        self._partial_fmt.setForeground(QColor("#7D838C"))
        self._partial_fmt.setFont(italic)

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
        blocks = list(self._blocks)
        partial, partial_from = self._partial_text, self._partial_from
        self._committed_len = 0
        self._partial_active = False
        self._blocks = []
        super().clear()
        for text, start in blocks:
            self.add_final(text, start)
        if partial:
            self.set_partial(partial, partial_from)

    def set_timestamps(self, enabled: bool) -> None:
        self._timestamps = enabled

    # --------------------------------------------------------------- mutation
    def _partial_start(self) -> int:
        last = max(0, self.document().characterCount() - 1)
        return min(max(0, self._committed_len), last)

    def _strip_partial(self) -> None:
        if not self._partial_active:
            return
        cursor = QTextCursor(self.document())
        cursor.setPosition(self._partial_start())
        cursor.movePosition(QTextCursor.MoveOperation.End, QTextCursor.MoveMode.KeepAnchor)
        cursor.removeSelectedText()
        self._partial_active = False
        self._partial_text = ""

    def add_final(self, text: str, start: float = 0.0) -> None:
        text = text.strip()
        if not text:
            return
        cursor = QTextCursor(self.document())
        self._strip_partial()
        cursor.movePosition(QTextCursor.MoveOperation.End)
        if self._committed_len:
            cursor.insertText("\n")
        if self._timestamps:
            cursor.insertText(f"{_stamp(start)}   ", self._stamp_fmt)
        cursor.insertText(text, self._final_fmt)
        self._committed_len = cursor.position()
        self._blocks.append((text, start))
        self._after_change()

    def set_partial(self, text: str, start: float = 0.0) -> None:
        text = text.strip()
        if not text:
            if self._partial_active:
                self._strip_partial()
                self._after_change()
            return
        cursor = QTextCursor(self.document())
        self._strip_partial()
        cursor.movePosition(QTextCursor.MoveOperation.End)
        if self._committed_len:
            cursor.insertText("\n")
        self._partial_active = True
        self._partial_text = text
        self._partial_from = start
        cursor.insertText(text, self._partial_fmt)
        self._after_change()

    def promote_partial(self) -> None:
        """Commit a live block when a session ends mid-utterance."""
        if not self._partial_active or not self._partial_text:
            return
        text, start = self._partial_text, self._partial_from
        self._strip_partial()
        self.add_final(text, start)

    def set_final_text(self, text: str) -> None:
        """Replace the whole document (used after a restyle)."""
        self._committed_len = 0
        self._partial_active = False
        self._partial_text = ""
        self._blocks = []
        super().clear()
        if text.strip():
            self.add_final(text)

    def clear_transcript(self) -> None:
        self._committed_len = 0
        self._partial_active = False
        self._partial_text = ""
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
            fmt.setTopMargin(0 if block.blockNumber() == 0 else 15)
            cursor = QTextCursor(block)
            cursor.setBlockFormat(fmt)
            block = block.next()
        self._caret_on = True
        if self._stick:
            QTimer.singleShot(0, self._to_bottom)
        self.changed.emit()

    def _to_bottom(self) -> None:
        bar = self.verticalScrollBar()
        self._auto_scrolling = True
        bar.setValue(bar.maximum())
        self._auto_scrolling = False

    def _on_scroll(self, value: int) -> None:
        if self._auto_scrolling:
            return
        self._stick = value >= self.verticalScrollBar().maximum() - 6

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        if self._stick:
            self._to_bottom()

    def is_empty(self) -> bool:
        return not self._blocks and not self._partial_active

    def committed_text(self) -> str:
        return " ".join(text for text, _ in self._blocks).strip()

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

    # ------------------------------------------------------------------- menu
    def _menu(self, pos) -> None:
        from PySide6.QtWidgets import QMenu

        menu = QMenu(self)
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