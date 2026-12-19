"""Main application window and session orchestration."""

from __future__ import annotations

import time

from PySide6.QtCore import (
    QEasingCurve,
    QEvent,
    QObject,
    QPoint,
    QPropertyAnimation,
    QTimer,
    QUrl,
    Qt,
    Signal,
)
from PySide6.QtGui import (
    QColor,
    QFontMetrics,
    QDesktopServices,
    QFont,
    QIcon,
    QKeySequence,
    QShortcut,
    QTextCharFormat,
    QTextCursor,
)
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QFrame,
    QGraphicsOpacityEffect,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizeGrip,
    QSystemTrayIcon,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from app import audio, config, dialogs, engine, models, theme, widgets
from app.log import log, log_path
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

    def mouseDoubleClickEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            window = self.window()
            if hasattr(window, "_toggle_max"):
                window._toggle_max()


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
        self._undo_snapshot = None
        self._search_matches: list = []
        self._search_index = -1
        self._mini: widgets.MiniOverlay | None = None
        self._tray: QSystemTrayIcon | None = None
        self._hotkey = None
        self._ui_running = False
        self._closing = False
        self._shown_once = False
        self._window_anim = None
        self._button_anims: dict = {}
        self._search_anim = None
        self._last_whisper_model = (
            self.settings.model
            if self.settings.model != "shenava-koochik"
            else config.DEFAULT_MODEL
        )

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
        self.setMinimumSize(880, 560)
        self.resize(1000, 720)
        self._last_word_count = -1
        self._last_is_empty: bool | None = None

        self._build()
        self.view.changed.connect(self._update_stats)
        self.view.block_copied.connect(self._copy_block)
        self.view.block_edit_requested.connect(self._edit_block)
        self._wire_shortcuts()
        self._apply_settings()
        self._set_state("idle")
        self.refresh_devices()
        self._update_idle_hint()
        self._update_stats()
        self._watchdog.start()
        self._build_tray()
        app = QApplication.instance()
        if app is not None:
            app.installEventFilter(self)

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
        self._search_holder = QWidget()
        self._search_holder.setMinimumHeight(0)
        self._search_holder.setMaximumHeight(0)
        holder_layout = QVBoxLayout(self._search_holder)
        holder_layout.setContentsMargins(0, 0, 0, 0)
        self._search = widgets.SearchBar(self._search_holder)
        self._search.query_changed.connect(self._search_text)
        self._search.next_requested.connect(lambda: self._search_step(1))
        self._search.previous_requested.connect(lambda: self._search_step(-1))
        self._search.closed.connect(self._close_search)
        holder_layout.addWidget(self._search)
        body.addWidget(self._search_holder)
        body.addWidget(self._build_card(), 1)
        self._banner = widgets.Banner(content)
        self._banner.retry_requested.connect(self._banner_retry)
        self._banner.details_requested.connect(self._open_log)
        body.addWidget(self._banner)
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
        version = QLabel(
            f"v{config.VERSION}" + (f" · {config.BUILD}" if config.BUILD else "")
        )
        version.setObjectName("version")
        layout.addWidget(version)
        layout.addStretch(1)

        menu = widgets.ChromeButton("menu", tooltip="Menu")
        self._menu_btn = menu
        menu.clicked.connect(self._open_menu)

        self._max_btn = widgets.ChromeButton("max", tooltip="Maximise")
        self._max_btn.clicked.connect(self._toggle_max)

        minimize = widgets.ChromeButton("min", tooltip="Minimise")
        minimize.clicked.connect(self.showMinimized)

        close = widgets.ChromeButton("close", tooltip="Close")
        close.clicked.connect(self.close)

        layout.addWidget(menu)
        layout.addWidget(self._max_btn)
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

        self._refresh_btn = widgets.RefreshButton()
        self._refresh_btn.setToolTip("Refresh output devices")
        self._refresh_btn.setAccessibleName("Refresh output devices")
        self._refresh_btn.clicked.connect(self.refresh_devices)

        self._device_select = widgets.Select()
        self._device_select.setFixedWidth(210)
        self._device_select.setFixedHeight(34)
        self._device_select.setToolTip("System output to listen to")
        self._device_select.currentIndexChanged.connect(self._on_device_changed)

        self._model_select = widgets.ModelPicker()
        self._model_select.setFixedWidth(124)
        self._model_select.setToolTip(
            "Speech model. Shenava is Persian-only and selected automatically "
            "when you choose فارسی. Whisper handles all other languages."
        )
        self._model_select.currentIndexChanged.connect(self._on_model_changed)

        self._language_select = widgets.Select()
        self._language_select.setFixedWidth(118)
        self._language_select.setFixedHeight(34)
        self._language_select.setToolTip(
            "Spoken language. Auto detects it from the audio.\n"
            "Choosing فارسی switches to the Shenava Persian model."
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
        card = widgets.CardFrame()
        self._card = card

        grid = QGridLayout(card)
        grid.setContentsMargins(0, 0, 0, 0)

        self.view = widgets.TranscriptView()
        grid.addWidget(self.view, 0, 0)

        self._empty = QWidget()
        self._empty.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self._empty_effect = QGraphicsOpacityEffect(self._empty)
        self._empty_effect.setOpacity(1.0)
        self._empty.setGraphicsEffect(self._empty_effect)
        empty_layout = QVBoxLayout(self._empty)
        empty_layout.setContentsMargins(24, 24, 24, 24)
        empty_layout.setSpacing(0)
        empty_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        badge = QFrame()
        badge.setObjectName("emptyBadge")
        badge.setFixedSize(74, 74)
        badge_layout = QVBoxLayout(badge)
        badge_layout.setContentsMargins(0, 0, 0, 0)
        badge_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._empty_mark = widgets.Mark(32, animated=False, interval=95)
        badge_layout.addWidget(self._empty_mark, 0, Qt.AlignmentFlag.AlignCenter)

        empty_title = QLabel("Ready when you are")
        empty_title.setObjectName("emptyTitle")
        empty_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._empty_title = empty_title

        empty_sub = QLabel("Start listening, then play anything on this PC.")
        empty_sub.setObjectName("emptySub")
        empty_sub.setAlignment(Qt.AlignmentFlag.AlignCenter)
        empty_sub.setWordWrap(True)
        empty_sub.setMaximumWidth(430)
        self._empty_sub = empty_sub

        key_row = QHBoxLayout()
        key_row.setContentsMargins(0, 0, 0, 0)
        key_row.setSpacing(6)
        key_ctrl = QLabel("Ctrl")
        key_ctrl.setObjectName("keycap")
        key_ctrl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        key_ctrl.setFixedHeight(24)
        key_plus = QLabel("+")
        key_plus.setObjectName("keyPlus")
        key_plus.setAlignment(Qt.AlignmentFlag.AlignCenter)
        key_space = QLabel("Space")
        key_space.setObjectName("keycap")
        key_space.setAlignment(Qt.AlignmentFlag.AlignCenter)
        key_space.setFixedHeight(24)
        key_hint = QLabel("toggle listening")
        key_hint.setObjectName("keyHint")
        key_row.addStretch(1)
        key_row.addWidget(key_ctrl)
        key_row.addWidget(key_plus)
        key_row.addWidget(key_space)
        key_row.addSpacing(4)
        key_row.addWidget(key_hint)
        key_row.addStretch(1)

        empty_layout.addWidget(badge, 0, Qt.AlignmentFlag.AlignCenter)
        empty_layout.addSpacing(16)
        empty_layout.addWidget(empty_title)
        empty_layout.addSpacing(7)
        empty_layout.addWidget(empty_sub, 0, Qt.AlignmentFlag.AlignCenter)
        empty_layout.addSpacing(18)
        empty_layout.addLayout(key_row)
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
        self._copy_btn.setToolTip("Copy transcript or selection (Ctrl+Shift+C)")
        self._copy_btn.clicked.connect(self._copy)

        self._clear_btn = QPushButton("Clear")
        self._clear_btn.setObjectName("ghost")
        self._clear_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._clear_btn.setFixedHeight(38)
        self._clear_btn.setToolTip("Clear transcript (Ctrl+K, Ctrl+Z to undo)")
        self._clear_btn.clicked.connect(self._clear)

        self._start_btn = widgets.StartButton("Start listening")
        self._start_btn.setFixedHeight(42)
        self._start_btn.setFixedWidth(158)
        self._start_btn.setToolTip("Start or stop listening (Ctrl+Space)")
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
        self._shortcut("Ctrl+F", self._open_search)
        self._shortcut("Ctrl+Z", self._undo_clear)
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
        self._apply_motion()
        self._restore_geometry()

    # ----------------------------------------------------------------- devices
    def refresh_devices(self) -> None:
        if self._running:
            return
        previous = self._device_select.currentData() or self.settings.device_id
        self._devices = audio.list_devices()

        self._device_select.blockSignals(True)
        self._device_select.clear()
        metrics = QFontMetrics(self._device_select.font())
        width = max(90, self._device_select.width() - 34)
        for device in self._devices:
            label = metrics.elidedText(device.name, Qt.TextElideMode.ElideRight, width)
            self._device_select.addItem(label, device.id)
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
        if not model:
            return
        if model != "shenava-koochik":
            self._last_whisper_model = model
        if model != self.settings.model:
            self.settings.model = model
            self.settings.save()

        if model == "shenava-koochik" and self.settings.language != "fa":
            index = self._language_select.findData("fa")
            if index >= 0:
                self._language_select.blockSignals(True)
                self._language_select.setCurrentIndex(index)
                self._language_select.blockSignals(False)
            self.settings.language = "fa"
            self.settings.save()
            self._toast.show_message(
                "Shenava is Persian-only — language set to فارسی.", 3600
            )

        if self._state == "idle":
            self._update_idle_hint()

    def _on_language_changed(self, _index: int) -> None:
        code = self._language_select.currentData()
        if not code:
            return
        self.settings.language = code
        self.settings.save()

        current = self._model_select.currentData()
        if code == "fa" and current != "shenava-koochik":
            if current and current != "shenava-koochik":
                self._last_whisper_model = current
            index = self._model_select.findData("shenava-koochik")
            if index >= 0:
                self._model_select.setCurrentIndex(index)
                self._toast.show_message(
                    "Shenava Koochik selected for Persian.", 3200
                )
        elif code != "fa" and current == "shenava-koochik":
            index = self._model_select.findData(self._last_whisper_model)
            if index >= 0:
                self._model_select.setCurrentIndex(index)

        if self._state == "idle":
            self._update_idle_hint()

    def _update_idle_hint(self) -> None:
        if self._model_select.currentData() == "shenava-koochik":
            self._hint.setText(
                "Shenava Koochik — Persian ASR, 460 MB, runs offline."
            )
            return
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
        local = models.local_path(model)
        if local is None:
            self._open_models(auto_model=model, start_after=True)
            return
        self._begin_session(model, local, device)

    def _begin_session(self, model: str, local_path: str, device: str) -> None:
        self.settings.model = model
        self.settings.device_id = device
        self.settings.save()
        self._banner.hide_banner()

        self._running = True
        self._started_at = time.monotonic()
        self._clock_label.setText("00:00")
        self._set_state("starting", "Preparing model")
        self._set_running_ui(True)
        log(f"Session starting: model={model} device={device!r} language={self.settings.language}")

        try:
            backend = "shenava" if model == "shenava-koochik" else "whisper"
            language = "fa" if backend == "shenava" else self.settings.language
            self._engine = engine.Engine(
                local_path,
                language,
                on_event=self._emit_event,
                on_status=lambda state, msg: self._bridge.status.emit(state, msg),
                backend=backend,
            )
            shenava = backend == "shenava"
            self._segmenter = engine.Segmenter(
                self._engine,
                silence_s=0.9 if shenava else self.settings.silence_ms / 1000.0,
                max_s=self.settings.max_segment_s,
                preroll_s=0.5 if shenava else 0.3,
                tail_s=0.35 if shenava else 0.2,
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

    def _stop_session(self, keep_status: bool = False, worker_timeout: float = 0.6) -> None:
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
        self._teardown(capture, worker, worker_timeout)

        try:
            self.view.promote_partial()
        except Exception as exc:
            log("Could not commit the live line on stop", exc)

        self._update_stats()
        if was_running:
            log("Session stopped")

    def _teardown(self, capture, worker, worker_timeout: float = 0.6) -> None:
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
                worker.join(timeout=worker_timeout)
            except Exception as exc:
                log("Engine join failed", exc)

    def _set_running_ui(self, running: bool) -> None:
        """Single source of truth for the listening/stopped controls."""
        changed = running != getattr(self, "_ui_running", False)
        self._ui_running = running

        self._start_btn.setText("Stop listening" if running else "Start listening")
        self._start_btn.setProperty("state", "stop" if running else "idle")
        self._start_btn.set_listening(running, animated=not self.settings.reduced_motion)
        self._start_btn.setEnabled(bool(self._devices))

        self._device_select.setEnabled(not running)
        self._model_select.setEnabled(not running)
        self._language_select.setEnabled(not running)
        self._refresh_btn.setEnabled(not running)
        self._meter.set_active(running)

        animated = not self.settings.reduced_motion
        self._dot.set_pulsing(running, animated=animated)
        self._card.set_live(running, animated=animated)
        if hasattr(self, "_tray_toggle"):
            self._tray_toggle.setText(
                "Stop listening" if running else "Start listening"
            )
        if changed:
            self._pulse_button()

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
        self._undo_snapshot = None
        self.view.set_partial(text, start)

    def _on_final(self, _seg_id: int, text: str, start: float) -> None:
        if not self._running:
            return
        self._undo_snapshot = None
        self.view.add_final(text, start)
        if self._segmenter is not None:
            prompt = self.view.committed_text()
            pending = self.view.pending_final_text()
            if pending:
                prompt = f"{prompt} {pending}".strip()
            self._segmenter.set_prompt(prompt)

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
            self._show_error(message)
            self._stop_session(keep_status=True)
            self._set_state("error", message)

    def _on_level(self, value: float) -> None:
        self._meter.set_level(value)

    def _on_error(self, message: str) -> None:
        log(f"Capture error: {message}")
        if not self._running:
            self._set_running_ui(False)
            return
        self._show_error(message)
        self._stop_session(keep_status=True)
        self._set_state("error", message)

    # ------------------------------------------------------------------ states
    def _set_state(self, state: str, message: str = "") -> None:
        self._state = state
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
            self._set_empty_copy(
                "Something needs attention",
                "Check the message below — the log has the full details.",
            )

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
        empty = self.view.is_empty()
        if words == self._last_word_count and empty == self._last_is_empty:
            return
        self._last_word_count = words
        self._last_is_empty = empty
        self._words_label.setText(f"{words:,} " + ("word" if words == 1 else "words"))
        self._set_empty_visible(empty)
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
        self._undo_snapshot = (self.view.blocks(), self.view.partial_state())
        self.view.clear_transcript()
        if self._segmenter is not None:
            self._segmenter.set_prompt("")
        self._update_stats()
        if hasattr(self, "_undo_timer"):
            self._undo_timer.stop()
        self._undo_timer = QTimer(self)
        self._undo_timer.setSingleShot(True)
        self._undo_timer.timeout.connect(self._expire_undo)
        self._undo_timer.start(12000)
        self._toast.show_message("Cleared — Ctrl+Z to undo", 2600)

    def _expire_undo(self) -> None:
        self._undo_snapshot = None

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

    # ------------------------------------------------------------------- chrome
    def _open_menu(self) -> None:
        menu = widgets.FadeMenu(self)
        menu.set_animated(not self.settings.reduced_motion)
        menu.addAction("Speech models…", lambda: self._open_models())
        act_search = menu.addAction("Search transcript", lambda: self._open_search())
        act_search.setShortcut(QKeySequence("Ctrl+F"))
        menu.addSeparator()
        export = menu.addMenu("Export transcript")
        export.addAction("Plain text (.txt)", lambda: self._export("txt"))
        export.addAction("Subtitles (.srt)", lambda: self._export("srt"))
        menu.addSeparator()

        top = menu.addAction("Always on top")
        top.setCheckable(True)
        top.setChecked(self.settings.always_on_top)
        top.toggled.connect(self._set_always_on_top)

        mini = menu.addAction("Mini overlay")
        mini.setCheckable(True)
        mini.setChecked(bool(self._mini and self._mini.isVisible()))
        mini.toggled.connect(self._toggle_mini)

        motion = menu.addAction("Reduce motion")
        motion.setCheckable(True)
        motion.setChecked(self.settings.reduced_motion)
        motion.toggled.connect(self._set_reduced_motion)

        menu.addSeparator()
        menu.addAction("Open log", self._open_log)
        menu.addAction("Quit", self.close)
        menu.exec(self._menu_btn.mapToGlobal(QPoint(0, self._menu_btn.height())))

    def _toggle_max(self) -> None:
        if self.isMaximized():
            self.showNormal()
        else:
            self.showMaximized()

    def changeEvent(self, event) -> None:  # noqa: N802
        super().changeEvent(event)
        if event.type() == QEvent.Type.WindowStateChange and hasattr(self, "_max_btn"):
            maximized = self.isMaximized()
            self._max_btn.set_kind("restore" if maximized else "max")
            self._max_btn.setToolTip("Restore" if maximized else "Maximise")
            self._shell.setProperty("maximized", "true" if maximized else "false")
            self._restyle(self._shell)

    def _set_always_on_top(self, enabled: bool) -> None:
        self.settings.always_on_top = bool(enabled)
        self.settings.save()
        geometry = self.geometry()
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, bool(enabled))
        self.show()
        self.setGeometry(geometry)

    def _restore_geometry(self) -> None:
        settings = self.settings
        width = max(880, min(settings.window_w, 2400))
        height = max(560, min(settings.window_h, 1600))
        self.resize(width, height)
        if settings.window_x >= 0 and settings.window_y >= 0:
            self.move(settings.window_x, settings.window_y)
        screen = QApplication.primaryScreen()
        if screen is not None:
            available = screen.availableGeometry()
            if not available.contains(self.frameGeometry().topLeft()):
                self.move(
                    available.center().x() - width // 2,
                    available.center().y() - height // 2,
                )
        if settings.always_on_top:
            self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
        if settings.maximized:
            QTimer.singleShot(0, self.showMaximized)
        if settings.mini_overlay:
            QTimer.singleShot(0, lambda: self._toggle_mini(True))

    def _save_geometry(self) -> None:
        geometry = self.normalGeometry()
        self.settings.window_x = geometry.x()
        self.settings.window_y = geometry.y()
        self.settings.window_w = geometry.width()
        self.settings.window_h = geometry.height()
        self.settings.maximized = self.isMaximized()
        self.settings.save()

    def _apply_motion(self) -> None:
        animated = not self.settings.reduced_motion
        self.view.set_animated(animated)
        self._toast.set_animated(animated)
        self._banner.set_animated(animated)
        self._model_select.set_animated(animated)
        self._device_select.set_animated(animated)
        self._language_select.set_animated(animated)
        self._refresh_btn.set_animated(animated)
        self._start_btn.set_animated(animated)
        self._empty_mark.set_animated(animated)
        if self._mini is not None:
            self._mini.set_animated(animated)

    def _set_reduced_motion(self, enabled: bool) -> None:
        self.settings.reduced_motion = bool(enabled)
        self.settings.save()
        self._apply_motion()
        self._dot.set_pulsing(self._running, animated=not enabled)
        self._card.set_live(self._running, animated=not enabled)
        if enabled:
            self.setWindowOpacity(1.0)
            for button in list(self._button_anims):
                effect = button.graphicsEffect()
                if isinstance(effect, QGraphicsOpacityEffect):
                    effect.setOpacity(1.0)

    # --------------------------------------------------------------------- tray
    def _build_tray(self) -> None:
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return
        icon_path = config.asset_path("icon.png")
        icon = QIcon(str(icon_path)) if icon_path.exists() else self.windowIcon()
        self._tray = QSystemTrayIcon(icon, self)
        menu = widgets.FadeMenu()
        menu.set_animated(not self.settings.reduced_motion)
        self._tray_toggle = menu.addAction("Start listening", self._toggle)
        menu.addAction("Show Vox", self._show_window)
        self._tray_mini = menu.addAction("Mini overlay")
        self._tray_mini.setCheckable(True)
        self._tray_mini.toggled.connect(self._toggle_mini)
        menu.addSeparator()
        menu.addAction("Quit", self.close)
        self._tray.setContextMenu(menu)
        self._tray.setToolTip("Vox — live transcription")
        self._tray.activated.connect(self._tray_activated)
        self._tray.show()

    def _tray_activated(self, reason) -> None:
        if reason in (
            QSystemTrayIcon.ActivationReason.DoubleClick,
            QSystemTrayIcon.ActivationReason.Trigger,
        ):
            self._show_window()

    def _show_window(self) -> None:
        if self.isMinimized():
            self.showNormal()
        self.show()
        self.raise_()
        self.activateWindow()

    def _toggle_mini(self, enabled: bool | None = None) -> None:
        if enabled is None:
            enabled = not (self._mini is not None and self._mini.isVisible())
        if enabled:
            if self._mini is None:
                self._mini = widgets.MiniOverlay()
                self._mini.set_animated(not self.settings.reduced_motion)
                self._mini.closed.connect(self._mini_closed)
                self.view.changed.connect(self._update_mini)
            self._mini.set_animated(not self.settings.reduced_motion)
            self._mini.show()
            self._mini.raise_()
            self._update_mini()
        elif self._mini is not None:
            self._mini.hide()
        self.settings.mini_overlay = bool(enabled)
        self.settings.save()
        if hasattr(self, "_tray_mini"):
            self._tray_mini.blockSignals(True)
            self._tray_mini.setChecked(bool(enabled))
            self._tray_mini.blockSignals(False)

    def _mini_closed(self) -> None:
        self._toggle_mini(False)

    def _update_mini(self) -> None:
        if self._mini is None or not self._mini.isVisible():
            return
        final = self.view.last_final_text()
        partial = self.view.partial_state()
        self._mini.update_text(final[-240:], (partial[0] if partial else "")[-240:])

    # ------------------------------------------------------------------- models
    def _open_models(self, auto_model: str | None = None, start_after: bool = False) -> None:
        dialog = dialogs.ModelDialog(self, auto_model=auto_model)
        if start_after:
            def start_now(name: str) -> None:
                dialog.accept()
                QTimer.singleShot(0, lambda: self._start_after_download(name))

            dialog.ready_to_start.connect(start_now)
        dialog.exec()
        if hasattr(self, "_banner"):
            self._banner.hide_banner()

    def _start_after_download(self, name: str) -> None:
        device = self._device_select.currentData()
        local = models.local_path(name)
        if not device or not local:
            self._toast.show_message("Model downloaded — press Start listening.")
            return
        self._begin_session(name, local, device)

    # ------------------------------------------------------------------- search
    def _open_search(self) -> None:
        self._search.show()
        if self.settings.reduced_motion:
            self._search_holder.setMaximumHeight(42)
        else:
            if self._search_anim is not None:
                self._search_anim.stop()
            animation = QPropertyAnimation(
                self._search_holder, b"maximumHeight", self
            )
            animation.setDuration(170)
            animation.setEasingCurve(QEasingCurve.Type.OutCubic)
            animation.setStartValue(self._search_holder.maximumHeight())
            animation.setEndValue(42)
            self._search_anim = animation
            animation.start()
        self._search.open()

    def _close_search(self) -> None:
        self._clear_search()
        if self.settings.reduced_motion:
            self._search.hide()
            self._search_holder.setMaximumHeight(0)
            return
        if self._search_anim is not None:
            self._search_anim.stop()
        animation = QPropertyAnimation(self._search_holder, b"maximumHeight", self)
        animation.setDuration(150)
        animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        animation.setStartValue(self._search_holder.maximumHeight())
        animation.setEndValue(0)
        animation.finished.connect(self._search.hide)
        self._search_anim = animation
        animation.start()

    def _search_text(self, text: str) -> None:
        self._search_matches = []
        self._search_index = -1
        if not text:
            self._clear_search()
            return
        document = self.view.document()
        cursor = QTextCursor(document)
        while True:
            cursor = document.find(text, cursor)
            if cursor.isNull():
                break
            self._search_matches.append(QTextCursor(cursor))
            if len(self._search_matches) >= 500:
                break
        if self._search_matches:
            self._search_index = 0
            self._apply_search()
            self.view.setTextCursor(self._search_matches[0])
            self.view.ensureCursorVisible()
        else:
            self._apply_search()

    def _apply_search(self) -> None:
        total = len(self._search_matches)
        selections = []
        for index, cursor in enumerate(self._search_matches):
            selection = QTextEdit.ExtraSelection()
            selection.cursor = cursor
            fmt = QTextCharFormat()
            fmt.setBackground(
                QColor("#6B5A24") if index == self._search_index else QColor("#3E371F")
            )
            fmt.setForeground(QColor(theme.TEXT))
            selection.format = fmt
            selections.append(selection)
        self.view.setExtraSelections(selections)
        self._search.set_count(
            self._search_index + 1 if total and self._search_index >= 0 else 0, total
        )

    def _search_step(self, delta: int) -> None:
        if not self._search_matches:
            return
        self._search_index = (self._search_index + delta) % len(self._search_matches)
        self._apply_search()
        self.view.setTextCursor(self._search_matches[self._search_index])
        self.view.ensureCursorVisible()

    def _clear_search(self) -> None:
        self._search_matches = []
        self._search_index = -1
        self.view.setExtraSelections([])
        self._search.set_count(0, 0)

    # ------------------------------------------------------------------ export
    def _export(self, kind: str) -> None:
        text = self.view.plain_text()
        if not text:
            self._toast.show_message("Nothing to export")
            return
        suffix = "txt" if kind == "txt" else "srt"
        path, _ = QFileDialog.getSaveFileName(
            self,
            "Export transcript",
            f"Vox transcript.{suffix}",
            "Plain text (*.txt)" if suffix == "txt" else "Subtitles (*.srt)",
        )
        if not path:
            return
        if not path.lower().endswith("." + suffix):
            path += "." + suffix
        try:
            if suffix == "txt":
                content = text + "\n"
            else:
                content = self._as_srt()
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(content)
            self._toast.show_message("Transcript exported")
        except OSError as exc:
            self._show_error(f"Export failed: {exc}")

    def _as_srt(self) -> str:
        blocks = self.view.blocks()
        lines: list[str] = []
        for index, (text, start) in enumerate(blocks, 1):
            if index < len(blocks):
                end = blocks[index][1]
            else:
                end = start + max(2.0, min(6.0, len(text) / 12.0))
            if end <= start:
                end = start + 2.0
            lines.append(
                f"{index}\n{self._srt_time(start)} --> {self._srt_time(end)}\n{text}\n"
            )
        return "\n".join(lines)

    @staticmethod
    def _srt_time(seconds: float) -> str:
        millis = int(round(max(0.0, seconds) * 1000))
        hours, millis = divmod(millis, 3_600_000)
        minutes, millis = divmod(millis, 60_000)
        secs, millis = divmod(millis, 1000)
        return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"

    # ------------------------------------------------------------- block actions
    def _copy_block(self, text: str) -> None:
        QApplication.clipboard().setText(text)
        self._toast.show_message("Paragraph copied")

    def _edit_block(self, index: int, text: str) -> None:
        dialog = dialogs.EditDialog(self, text)
        if dialog.exec():
            value = dialog.value()
            if value:
                self.view.update_block(index, value)
                self._toast.show_message("Paragraph updated")

    # -------------------------------------------------------------------- undo
    def _undo_clear(self) -> None:
        if self._search.isVisible() and self._search.edit.hasFocus():
            return
        if not self._undo_snapshot:
            return
        blocks, partial = self._undo_snapshot
        self._undo_snapshot = None
        if hasattr(self, "_undo_timer"):
            self._undo_timer.stop()
        self.view.restore(blocks, partial)
        self._toast.show_message("Transcript restored")

    # ------------------------------------------------------------------ errors
    def _show_error(self, message: str) -> None:
        self._banner.show_error(_friendly_error(message))

    def _banner_retry(self) -> None:
        self._banner.hide_banner()
        self._toggle()

    def _open_log(self) -> None:
        path = log_path()
        if path.exists():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))
        else:
            self._toast.show_message("No log yet")

    # ------------------------------------------------------------------- motion
    def _button_effect(self, button: QPushButton) -> QGraphicsOpacityEffect:
        effect = button.graphicsEffect()
        if not isinstance(effect, QGraphicsOpacityEffect):
            effect = QGraphicsOpacityEffect(button)
            button.setGraphicsEffect(effect)
        return effect

    def _animate_button(self, button: QPushButton, target: float, duration: int) -> None:
        if self.settings.reduced_motion:
            return
        effect = self._button_effect(button)
        previous = self._button_anims.get(button)
        if previous is not None:
            previous.stop()
        animation = QPropertyAnimation(effect, b"opacity", self)
        animation.setDuration(duration)
        animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        animation.setStartValue(effect.opacity())
        animation.setEndValue(target)
        self._button_anims[button] = animation
        animation.start()

    def _pulse_button(self) -> None:
        if self.settings.reduced_motion:
            return
        effect = self._button_effect(self._start_btn)
        previous = self._button_anims.get(self._start_btn)
        if previous is not None:
            previous.stop()
        animation = QPropertyAnimation(effect, b"opacity", self)
        animation.setDuration(240)
        animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        animation.setKeyValueAt(0.0, effect.opacity())
        animation.setKeyValueAt(0.45, 0.7)
        animation.setKeyValueAt(1.0, 1.0)
        self._button_anims[self._start_btn] = animation
        animation.start()

    def eventFilter(self, obj, event) -> bool:  # noqa: N802
        if (
            isinstance(obj, QPushButton)
            and not self.settings.reduced_motion
            and obj.window() is self
        ):
            if event.type() == QEvent.Type.MouseButtonPress:
                self._animate_button(obj, 0.8, 80)
            elif event.type() == QEvent.Type.MouseButtonRelease:
                self._animate_button(obj, 1.0, 180)
        return super().eventFilter(obj, event)

    def _set_empty_visible(self, visible: bool) -> None:
        if not hasattr(self, "_empty"):
            return
        if self.settings.reduced_motion:
            self._empty_effect.setOpacity(1.0 if visible else 0.0)
            self._empty.setVisible(visible)
            if visible:
                self._empty.raise_()
            return
        if not visible:
            # Never let the empty state sit on top of live text.
            if hasattr(self, "_empty_animation"):
                self._empty_animation.stop()
            self._empty_effect.setOpacity(0.0)
            self._empty.hide()
            return
        if self._empty.isVisible() and self._empty_effect.opacity() > 0.99:
            return
        if hasattr(self, "_empty_animation"):
            self._empty_animation.stop()
        self._empty.show()
        self._empty.raise_()
        start = self._empty_effect.opacity()
        target = 1.0 if visible else 0.0
        if abs(start - target) < 0.01 and self._empty.isVisible():
            return
        animation = QPropertyAnimation(self._empty_effect, b"opacity", self)
        animation.setDuration(180)
        animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        animation.setStartValue(start)
        animation.setEndValue(target)
        if not visible:
            animation.finished.connect(self._empty.hide)
        self._empty_animation = animation
        animation.start()

    # ------------------------------------------------------------------ window
    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        if not self._shown_once:
            self._shown_once = True
            if not self.settings.reduced_motion:
                self.setWindowOpacity(0.0)
                animation = QPropertyAnimation(self, b"windowOpacity", self)
                animation.setDuration(200)
                animation.setEasingCurve(QEasingCurve.Type.OutCubic)
                animation.setStartValue(0.0)
                animation.setEndValue(1.0)
                animation.finished.connect(lambda: self.setWindowOpacity(1.0))
                self._window_anim = animation
                animation.start()
        if self._hotkey is None:
            try:
                from app.hotkey import GlobalHotkey

                self._hotkey = GlobalHotkey(self._toggle)
                self._hotkey.register()
            except Exception as exc:
                log("Global hotkey unavailable", exc)
                self._hotkey = None

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        if hasattr(self, "_grip"):
            self._grip.move(self._shell.width() - 18, self._shell.height() - 18)

    def closeEvent(self, event) -> None:  # noqa: N802
        if self._closing:
            super().closeEvent(event)
            return
        self._closing = True
        try:
            self._running = False
            self._stop_session(keep_status=True, worker_timeout=2.5)
            self._save_geometry()
            if self._mini is not None:
                self._mini.hide()
            if self._tray is not None:
                self._tray.hide()
            if self._hotkey is not None:
                self._hotkey.unregister()
            app = QApplication.instance()
            if app is not None:
                app.removeEventFilter(self)
        except Exception as exc:
            log("Shutdown failed", exc)

        if self.settings.reduced_motion or not self.isVisible():
            super().closeEvent(event)
            return
        event.ignore()
        animation = QPropertyAnimation(self, b"windowOpacity", self)
        animation.setDuration(150)
        animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        animation.setStartValue(self.windowOpacity())
        animation.setEndValue(0.0)
        animation.finished.connect(self.close)
        self._window_anim = animation
        animation.start()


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
