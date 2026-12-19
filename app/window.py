"""Main application window and session orchestration."""

from __future__ import annotations

import time

from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtGui import QFont, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizeGrip,
    QVBoxLayout,
    QWidget,
)

from app import audio, config, engine, theme, widgets
from app.log import log
from app.config import Settings


class Bridge(QObject):
    """Queues worker-thread events onto the GUI thread."""

    partial = Signal(int, str, float)
    final = Signal(int, str, float)
    status = Signal(str, str)
    level = Signal(float)
    error = Signal(str)


class TitleBar(QWidget):
    """Draggable custom window chrome."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedHeight(52)
        self._drag_offset = None

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() != Qt.MouseButton.LeftButton:
            return
        handle = self.window().windowHandle()
        if handle is not None and handle.startSystemMove():
            return
        self._drag_offset = (
            event.globalPosition().toPoint() - self.window().frameGeometry().topLeft()
        )

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        if self._drag_offset is not None and event.buttons() & Qt.MouseButton.LeftButton:
            self.window().move(event.globalPosition().toPoint() - self._drag_offset)

    def mouseReleaseEvent(self, _event) -> None:  # noqa: N802
        self._drag_offset = None


class MainWindow(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.settings = Settings.load()

        self._capture: audio.LoopbackCapture | None = None
        self._engine: engine.Engine | None = None
        self._segmenter: engine.Segmenter | None = None
        self._running = False
        self._state = "idle"
        self._started_at = 0.0
        self._devices: list[audio.Device] = []

        self._bridge = Bridge(self)
        self._bridge.partial.connect(self._on_partial)
        self._bridge.final.connect(self._on_final)
        self._bridge.status.connect(self._on_status)
        self._bridge.level.connect(self._on_level)
        self._bridge.error.connect(self._on_error)

        self._clock = QTimer(self)
        self._clock.setInterval(500)
        self._clock.timeout.connect(self._tick_clock)

        self._watchdog = QTimer(self)
        self._watchdog.setInterval(1000)
        self._watchdog.timeout.connect(self._watch_session)

        self.setWindowTitle(config.APP_TITLE)
        self.setWindowFlags(Qt.WindowType.Window | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setMinimumSize(820, 560)
        self.resize(1000, 720)

        self._build()
        self.view.changed.connect(self._update_stats)
        self._wire_shortcuts()
        self._apply_settings()
        self._set_state("idle")
        self.refresh_devices()
        self._update_idle_hint()
        self._update_stats()
        self._watchdog.start()

    # ------------------------------------------------------------------ layout
    def _build(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        self._shell = QFrame()
        self._shell.setObjectName("shell")
        outer.addWidget(self._shell)

        column = QVBoxLayout(self._shell)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(0)

        column.addWidget(self._build_titlebar())
        column.addWidget(self._hairline())

        content = QWidget()
        body = QVBoxLayout(content)
        body.setContentsMargins(22, 16, 22, 18)
        body.setSpacing(0)
        body.addWidget(self._build_toolbar())
        body.addSpacing(20)
        body.addWidget(self._build_section_row())
        body.addSpacing(10)
        body.addWidget(self._build_card(), 1)
        body.addWidget(self._build_footer())
        column.addWidget(content, 1)

        self._grip = QSizeGrip(self._shell)
        self._grip.setFixedSize(16, 16)
        self._toast = widgets.Toast(self._shell)

    def _hairline(self) -> QFrame:
        line = QFrame()
        line.setObjectName("hairline")
        line.setFixedHeight(1)
        return line

    def _build_titlebar(self) -> QWidget:
        bar = TitleBar()
        layout = QHBoxLayout(bar)
        layout.setContentsMargins(22, 0, 14, 0)
        layout.setSpacing(9)

        layout.addWidget(widgets.Mark(18))
        wordmark = QLabel("VOX")
        wordmark.setObjectName("wordmark")
        font = widgets.ui_font(14, QFont.Weight.DemiBold)
        font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 1.4)
        wordmark.setFont(font)
        layout.addWidget(wordmark)
        version = QLabel(f"v{config.VERSION}")
        version.setObjectName("version")
        layout.addWidget(version)
        layout.addStretch(1)

        minimize = QPushButton("–")
        minimize.setObjectName("chrome")
        minimize.setToolTip("Minimise")
        minimize.clicked.connect(self.showMinimized)

        close = QPushButton("✕")
        close.setObjectName("chromeClose")
        close.setCursor(Qt.CursorShape.PointingHandCursor)
        close.setFixedSize(30, 26)
        close.setStyleSheet(
            "QPushButton{background:transparent;border:none;border-radius:7px;"
            "color:#4E545C;font-size:12px;padding:0;}"
            "QPushButton:hover{background:#2A1416;color:#FF7A7A;}"
        )
        close.setToolTip("Close")
        close.clicked.connect(self.close)

        minimize.setCursor(Qt.CursorShape.PointingHandCursor)
        minimize.setFixedSize(30, 26)
        minimize.setStyleSheet(
            "QPushButton{background:transparent;border:none;border-radius:7px;"
            "color:#4E545C;font-size:14px;padding:0 0 3px 0;}"
            "QPushButton:hover{background:#16181D;color:#E9EBEE;}"
        )

        layout.addWidget(minimize)
        layout.addWidget(close)
        return bar

    def _build_toolbar(self) -> QWidget:
        bar = QWidget()
        bar.setFixedHeight(36)
        layout = QHBoxLayout(bar)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)

        self._dot = widgets.StatusDot()
        self._status = QLabel("Idle")
        self._status.setObjectName("status")
        self._status.setMinimumWidth(56)
        self._status.setMaximumWidth(150)
        self._meter = widgets.LevelMeter()

        layout.addWidget(self._dot, 0, Qt.AlignmentFlag.AlignVCenter)
        layout.addWidget(self._status)
        layout.addSpacing(2)
        layout.addWidget(self._meter)
        layout.addStretch(1)

        self._refresh_btn = QPushButton("⟳")
        self._refresh_btn.setObjectName("icon")
        self._refresh_btn.setFixedSize(30, 30)
        self._refresh_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._refresh_btn.setToolTip("Refresh output devices")
        self._refresh_btn.clicked.connect(self.refresh_devices)

        self._device_select = widgets.Select()
        self._device_select.setFixedWidth(206)
        self._device_select.setToolTip("System output to listen to")
        self._device_select.currentIndexChanged.connect(self._on_device_changed)

        self._model_select = widgets.Select()
        self._model_select.setFixedWidth(106)
        self._model_select.setToolTip(
            "Speech model. Tiny/Base are fastest, Small is balanced, "
            "Medium/Turbo/Large v3 are the most accurate."
        )
        for key, label in config.MODELS:
            self._model_select.addItem(label, key)
        self._model_select.currentIndexChanged.connect(self._on_model_changed)

        self._language_select = widgets.Select()
        self._language_select.setFixedWidth(118)
        self._language_select.setToolTip(
            "Spoken language. Auto detects it from the audio.\n"
            "For Persian, choose Turbo or Large v3 in the model menu."
        )
        for code, label, hint in config.LANGUAGES:
            self._language_select.addItem(label, code)
            index = self._language_select.count() - 1
            self._language_select.setItemData(
                index, hint, Qt.ItemDataRole.ToolTipRole
            )
        self._language_select.currentIndexChanged.connect(self._on_language_changed)

        layout.addWidget(self._refresh_btn, 0, Qt.AlignmentFlag.AlignVCenter)
        layout.addWidget(self._device_select, 0, Qt.AlignmentFlag.AlignVCenter)
        layout.addWidget(self._model_select, 0, Qt.AlignmentFlag.AlignVCenter)
        layout.addWidget(self._language_select, 0, Qt.AlignmentFlag.AlignVCenter)
        return bar

    def _build_section_row(self) -> QWidget:
        row = QWidget()
        row.setFixedHeight(18)
        layout = QHBoxLayout(row)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        label = QLabel("LIVE TRANSCRIPT")
        label.setObjectName("sectionLabel")
        label_font = widgets.ui_font(10, QFont.Weight.DemiBold)
        label_font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 1.5)
        label.setFont(label_font)

        self._clock_label = QLabel("00:00")
        self._clock_label.setObjectName("stat")
        self._clock_label.setFixedWidth(46)
        self._clock_label.setAlignment(
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        )
        self._words_label = QLabel("0 words")
        self._words_label.setObjectName("stat")
        self._words_label.setMinimumWidth(74)
        self._words_label.setAlignment(
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        )

        layout.addWidget(label)
        layout.addStretch(1)
        layout.addWidget(self._clock_label)
        layout.addWidget(self._words_label)
        return row

    def _build_card(self) -> QWidget:
        card = QFrame()
        card.setObjectName("card")
        self._card = card

        grid = QGridLayout(card)
        grid.setContentsMargins(0, 0, 0, 0)

        self.view = widgets.TranscriptView()
        grid.addWidget(self.view, 0, 0)

        self._empty = QWidget()
        self._empty.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        empty_layout = QVBoxLayout(self._empty)
        empty_layout.setContentsMargins(24, 24, 24, 24)
        empty_layout.setSpacing(10)
        empty_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        empty_title = QLabel("Ready when you are")
        empty_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        empty_title.setFont(widgets.ui_font(15, weight=QFont.Weight.DemiBold))
        empty_title.setStyleSheet(f"color:{theme.TEXT_DIM};")
        self._empty_title = empty_title

        empty_sub = QLabel("Start listening, then play anything on this PC.")
        empty_sub.setAlignment(Qt.AlignmentFlag.AlignCenter)
        empty_sub.setFont(widgets.ui_font(12))
        empty_sub.setStyleSheet(f"color:{theme.FAINT};")
        self._empty_sub = empty_sub

        chip = QLabel("Ctrl  +  Space")
        chip.setObjectName("chip")
        chip.setAlignment(Qt.AlignmentFlag.AlignCenter)
        chip.setFont(widgets.ui_font(11))
        chip.setFixedHeight(24)
        chip.setStyleSheet(
            f"color:{theme.MUTED};border:1px solid {theme.BORDER};"
            "border-radius:6px;padding:0 9px;background:transparent;"
        )
        chip_row = QHBoxLayout()
        chip_row.setContentsMargins(0, 6, 0, 0)
        chip_row.addStretch(1)
        chip_row.addWidget(chip)
        chip_row.addStretch(1)

        empty_layout.addWidget(empty_title)
        empty_layout.addWidget(empty_sub)
        empty_layout.addLayout(chip_row)
        grid.addWidget(self._empty, 0, 0, Qt.AlignmentFlag.AlignCenter)
        return card

    def _build_footer(self) -> QWidget:
        foot = QWidget()
        foot.setFixedHeight(60)
        layout = QHBoxLayout(foot)
        layout.setContentsMargins(0, 14, 0, 0)
        layout.setSpacing(10)

        self._hint = QLabel("Audio is processed on this device and never uploaded.")
        self._hint.setObjectName("hint")

        self._copy_btn = QPushButton("Copy")
        self._copy_btn.setObjectName("ghost")
        self._copy_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._copy_btn.setFixedHeight(38)
        self._copy_btn.clicked.connect(self._copy)

        self._clear_btn = QPushButton("Clear")
        self._clear_btn.setObjectName("ghost")
        self._clear_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._clear_btn.setFixedHeight(38)
        self._clear_btn.clicked.connect(self._clear)

        self._start_btn = QPushButton("Start listening")
        self._start_btn.setObjectName("primary")
        self._start_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._start_btn.setFixedHeight(42)
        self._start_btn.setFixedWidth(152)
        self._start_btn.clicked.connect(self._toggle)

        layout.addWidget(self._hint)
        layout.addStretch(1)
        layout.addWidget(self._copy_btn)
        layout.addWidget(self._clear_btn)
        layout.addWidget(self._start_btn)
        return foot

    def _wire_shortcuts(self) -> None:
        self._shortcut("Ctrl+Space", self._toggle)
        self._shortcut("Ctrl+Shift+C", self._copy)
        self._shortcut("Ctrl+K", self._clear)
        self._shortcut("Esc", self._escape)
        self._shortcut("Ctrl+=", lambda: self._bump_font(1))
        self._shortcut("Ctrl+-", lambda: self._bump_font(-1))

    def _shortcut(self, sequence: str, handler) -> None:
        shortcut = QShortcut(QKeySequence(sequence), self)
        shortcut.setContext(Qt.ShortcutContext.WindowShortcut)
        shortcut.activated.connect(handler)

    def _apply_settings(self) -> None:
        index = self._model_select.findData(self.settings.model)
        if index >= 0:
            self._model_select.blockSignals(True)
            self._model_select.setCurrentIndex(index)
            self._model_select.blockSignals(False)
        language_index = self._language_select.findData(self.settings.language)
        if language_index >= 0:
            self._language_select.blockSignals(True)
            self._language_select.setCurrentIndex(language_index)
            self._language_select.blockSignals(False)
        self.view.set_font_size(max(13, min(26, self.settings.font_size)))
        self.view.set_timestamps(self.settings.timestamps)

    # ----------------------------------------------------------------- devices
    def refresh_devices(self) -> None:
        if self._running:
            return
        previous = self._device_select.currentData() or self.settings.device_id
        self._devices = audio.list_devices()

        self._device_select.blockSignals(True)
        self._device_select.clear()
        for device in self._devices:
            self._device_select.addItem(device.name, device.id)
            index = self._device_select.count() - 1
            self._device_select.setItemData(index, device.name, Qt.ItemDataRole.ToolTipRole)
        if not self._devices:
            self._device_select.addItem("No output device found", None)
        match = self._device_select.findData(previous) if previous else -1
        self._device_select.setCurrentIndex(match if match >= 0 else 0)
        self._device_select.blockSignals(False)

        self._start_btn.setEnabled(bool(self._devices))
        if not self._devices:
            if self._state == "idle":
                self._set_state("error", "No output device found")
            self._hint.setText("Play something once so Windows activates the output, then refresh.")
        elif self._state == "error":
            self._set_state("idle")
            self._hint.setText("Audio is processed on this device and never uploaded.")

    def _on_device_changed(self, _index: int) -> None:
        device_id = self._device_select.currentData()
        if device_id:
            self.settings.device_id = device_id
            self.settings.save()
            if self._state == "error":
                self._set_state("idle")
                self._update_idle_hint()

    def _on_model_changed(self, _index: int) -> None:
        model = self._model_select.currentData()
        if model and model != self.settings.model:
            self.settings.model = model
            self.settings.save()
        if self._state == "idle":
            self._update_idle_hint()

    def _on_language_changed(self, _index: int) -> None:
        code = self._language_select.currentData()
        if not code:
            return
        self.settings.language = code
        self.settings.save()
        if self._state == "idle":
            self._update_idle_hint()
        if code == "fa" and self._model_select.currentData() in (
            "tiny",
            "base",
            "small",
        ):
            self._toast.show_message(
                "For Persian, Turbo or Large v3 is far more accurate.", 4200
            )

    def _update_idle_hint(self) -> None:
        weak = self._model_select.currentData() in ("tiny", "base", "small")
        if self.settings.language == "fa" and weak:
            self._hint.setText(
                "Persian: Turbo or Large v3 is recommended for accuracy."
            )
        else:
            self._hint.setText(
                "Audio is processed on this device and never uploaded."
            )

    # ----------------------------------------------------------------- session
    def _toggle(self) -> None:
        if self._running:
            # Ignore the second click of a double-click on "Start".
            if time.monotonic() - self._started_at < 0.5:
                return
            self._stop_session()
        else:
            self._start_session()

    def _start_session(self) -> None:
        if self._running:
            return
        device = self._device_select.currentData()
        if not device:
            self._toast.show_message("No output device available")
            return

        model = self._model_select.currentData() or config.DEFAULT_MODEL
        self.settings.model = model
        self.settings.device_id = device
        self.settings.save()

        self._running = True
        self._started_at = time.monotonic()
        self._clock_label.setText("00:00")
        self._set_state("starting", "Preparing model")
        self._set_running_ui(True)
        log(f"Session starting: model={model} device={device!r} language={self.settings.language}")

        try:
            self._engine = engine.Engine(
                model,
                self.settings.language,
                on_event=self._emit_event,
                on_status=lambda state, msg: self._bridge.status.emit(state, msg),
            )
            self._segmenter = engine.Segmenter(
                self._engine,
                silence_s=self.settings.silence_ms / 1000.0,
                max_s=self.settings.max_segment_s,
            )
            self._engine.start()

            self._capture = audio.LoopbackCapture(
                device,
                on_audio=self._segmenter.feed,
                on_level=self._bridge.level.emit,
                on_error=lambda msg: self._bridge.error.emit(msg),
            )
            self._capture.start()
        except Exception as exc:
            log("Could not start session", exc)
            self._toast.show_message("Could not start listening — see vox.log.", 4200)
            self._stop_session(keep_status=True)
            self._set_state("error", "Could not start")

    def _stop_session(self, keep_status: bool = False) -> None:
        """Stop everything and always restore the idle controls.

        The UI is reset before the worker threads are joined, so the button can
        never get stuck in the "Stop listening" state if a join or a render
        call fails.
        """
        was_running = self._running
        self._running = False

        # Immediate, unconditional visual reset.
        self._set_running_ui(False)
        if not keep_status:
            self._set_state("idle")

        capture, worker = self._capture, self._engine
        self._capture = None
        self._engine = None
        self._segmenter = None
        self._teardown(capture, worker)

        try:
            self.view.promote_partial()
        except Exception as exc:
            log("Could not commit the live line on stop", exc)

        self._update_stats()
        if was_running:
            log("Session stopped")

    def _teardown(self, capture, worker) -> None:
        if capture is not None:
            try:
                capture.stop()
            except Exception as exc:
                log("Capture stop failed", exc)
            try:
                capture.join(timeout=1.0)
            except Exception as exc:
                log("Capture join failed", exc)
        if worker is not None:
            try:
                worker.stop()
            except Exception as exc:
                log("Engine stop failed", exc)
            try:
                worker.join(timeout=0.6)
            except Exception as exc:
                log("Engine join failed", exc)

    def _set_running_ui(self, running: bool) -> None:
        """Single source of truth for the listening/stopped controls."""
        self._start_btn.setText("Stop listening" if running else "Start listening")
        self._start_btn.setProperty("state", "stop" if running else "idle")
        self._restyle(self._start_btn)
        self._start_btn.setEnabled(bool(self._devices))

        self._device_select.setEnabled(not running)
        self._model_select.setEnabled(not running)
        self._language_select.setEnabled(not running)
        self._refresh_btn.setEnabled(not running)
        self._meter.set_active(running)

        if running:
            self._hint.setText("Listening to system audio — pause to close a segment.")
            self._clock.start()
        else:
            self._clock.stop()
            self._update_idle_hint()

    def _watch_session(self) -> None:
        """Recover if a worker thread dies without reporting an error."""
        if not self._running:
            return
        if time.monotonic() - self._started_at < 4.0:
            return
        capture_alive = self._capture is not None and self._capture.is_alive()
        engine_alive = self._engine is not None and self._engine.is_alive()
        if capture_alive and engine_alive:
            return
        log(
            "Worker thread ended unexpectedly "
            f"(capture={capture_alive}, engine={engine_alive})"
        )
        self._toast.show_message("Session ended unexpectedly — press Start to retry.", 4200)
        self._stop_session(keep_status=True)
        self._set_state("error", "Session ended")

    # ------------------------------------------------------------------ events
    def _emit_event(self, kind: str, seg_id: int, text: str, start: float) -> None:
        if kind == "final":
            self._bridge.final.emit(seg_id, text, start)
        else:
            self._bridge.partial.emit(seg_id, text, start)

    def _on_partial(self, _seg_id: int, text: str, start: float) -> None:
        if not self._running:
            return
        self.view.set_partial(text, start)
        self._update_stats()

    def _on_final(self, _seg_id: int, text: str, start: float) -> None:
        if not self._running:
            return
        self.view.add_final(text, start)
        if self._segmenter is not None:
            self._segmenter.set_prompt(self.view.committed_text())
        self._update_stats()

    def _on_status(self, state: str, message: str) -> None:
        if state == "loading":
            if self._running:
                self._set_state("starting", message or "Preparing model")
        elif state == "ready":
            if self._running:
                self._set_state("listening")
        elif state == "error":
            if not self._running:
                self._set_running_ui(False)
                return
            log(f"Transcription error: {message}")
            self._toast.show_message(_friendly_error(message), 5200)
            self._stop_session(keep_status=True)
            self._set_state("error", message)

    def _on_level(self, value: float) -> None:
        self._meter.set_level(value)

    def _on_error(self, message: str) -> None:
        log(f"Capture error: {message}")
        if not self._running:
            self._set_running_ui(False)
            return
        self._toast.show_message(_friendly_error(message), 5200)
        self._stop_session(keep_status=True)
        self._set_state("error", message)

    # ------------------------------------------------------------------ states
    def _set_state(self, state: str, message: str = "") -> None:
        self._state = state
        self._card.setProperty(
            "live", "true" if state in ("listening", "starting") else "false"
        )
        self._restyle(self._card)
        if state == "idle":
            self._dot.set_color(theme.FAINT)
            self._status.setText("Idle")
            self._status.setStyleSheet(f"color:{theme.TEXT_DIM};")
            self._status.setToolTip("")
            self._set_empty_copy("Ready when you are", "Start listening, then play anything on this PC.")
        elif state == "starting":
            self._dot.set_color(theme.WARN)
            self._status.setText(_elide(message or "Starting", 22))
            self._status.setStyleSheet(f"color:{theme.TEXT_DIM};")
            self._status.setToolTip(message)
            self._set_empty_copy("Getting ready", "Loading the speech model — this can take a moment.")
        elif state == "listening":
            self._dot.set_color(theme.ACCENT)
            self._status.setText("Listening")
            self._status.setStyleSheet(f"color:{theme.TEXT};")
            self._status.setToolTip("Capturing system audio")
            self._set_empty_copy("Listening", "Play anything on this PC — words appear as they are spoken.")
        elif state == "error":
            self._dot.set_color(theme.DANGER)
            self._status.setText(_elide(message or "Error", 22))
            self._status.setStyleSheet(f"color:{theme.DANGER};")
            self._status.setToolTip(message)

    def _set_empty_copy(self, title: str, subtitle: str) -> None:
        self._empty_title.setText(title)
        self._empty_sub.setText(subtitle)

    def _tick_clock(self) -> None:
        if not self._running:
            return
        elapsed = time.monotonic() - self._started_at
        minutes, seconds = divmod(int(elapsed), 60)
        hours, minutes = divmod(minutes, 60)
        if hours:
            self._clock_label.setText(f"{hours}:{minutes:02d}:{seconds:02d}")
        else:
            self._clock_label.setText(f"{minutes:02d}:{seconds:02d}")

    def _update_stats(self) -> None:
        words = self.view.word_count()
        self._words_label.setText(f"{words:,} " + ("word" if words == 1 else "words"))
        empty = self.view.is_empty()
        self._empty.setVisible(empty)
        if empty:
            self._empty.raise_()
        has_text = words > 0
        self._copy_btn.setEnabled(has_text)
        self._clear_btn.setEnabled(has_text)

    # ----------------------------------------------------------------- actions
    def _copy(self) -> None:
        has_selection = self.view.textCursor().hasSelection()
        if has_selection:
            text = self.view.copy_selection()
            self._toast.show_message("Selection copied" if text else "Nothing selected")
        else:
            text = self.view.copy_all()
            self._toast.show_message("Transcript copied" if text else "Nothing to copy")
        self._update_stats()

    def _clear(self) -> None:
        if self.view.is_empty():
            return
        self.view.clear_transcript()
        if self._segmenter is not None:
            self._segmenter.set_prompt("")
        self._update_stats()
        self._toast.show_message("Transcript cleared")

    def _escape(self) -> None:
        if self._running:
            self._stop_session()

    def _bump_font(self, delta: int) -> None:
        size = max(13, min(26, self.settings.font_size + delta))
        if size == self.settings.font_size:
            return
        self.settings.font_size = size
        self.settings.save()
        self.view.set_font_size(size)

    def _restyle(self, widget: QWidget) -> None:
        widget.style().unpolish(widget)
        widget.style().polish(widget)
        widget.update()

    # ------------------------------------------------------------------ window
    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        if hasattr(self, "_grip"):
            self._grip.move(self._shell.width() - 18, self._shell.height() - 18)

    def closeEvent(self, event) -> None:  # noqa: N802
        try:
            self._running = False
            self.settings.save()
            self._stop_session(keep_status=True)
        except Exception as exc:
            log("Shutdown failed", exc)
        finally:
            super().closeEvent(event)


def _friendly_error(message: str) -> str:
    low = message.lower()
    if "partially initialized" in low or "numpy" in low or "dll load failed" in low:
        return (
            "The speech engine could not load. Extract Vox to a normal folder "
            "(not inside the ZIP) and run Vox.exe again. Details: vox.log"
        )
    if "no module named" in low:
        return "A component is missing from the build. Re-download and extract the full ZIP."
    return (message or "Transcription failed")[:240]


def _elide(text: str, limit: int) -> str:
    text = " ".join(str(text).split())
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"
