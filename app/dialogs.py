"""Modal surfaces: speech-model manager and paragraph editing."""

from __future__ import annotations

from PySide6.QtCore import Qt, QThread, QTimer, Signal
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from app import config, models, motion, widgets

SUMMARY = {
    "shenava-koochik": "Persian only. The best choice for Persian.",
    "tinyasr": "Fast, compact CPU model. Downloads the selected language pack.",
    "tiny": "Fastest, least accurate.",
    "base": "Fast, for light use.",
    "small": "Balanced speed and accuracy.",
    "medium": "More accurate, needs a strong CPU.",
    "large-v3-turbo": "Close to the best accuracy, and fast. Good for Persian.",
    "large-v3": "Most accurate, GPU recommended. Good for Persian.",
}


class DownloadTask(QThread):
    progress = Signal(str, int, int, float)
    finished_ok = Signal(str, str)
    cancelled = Signal(str)
    failed = Signal(str, str)

    def __init__(self, name: str, language: str | None = None, parent=None) -> None:
        super().__init__(parent)
        self.name = name
        self.language = language
        self._cancelled = False

    def cancel(self) -> None:
        self._cancelled = True

    def run(self) -> None:
        try:
            ok = models.download(
                self.name,
                lambda done, total, speed: self.progress.emit(self.name, done, total, speed),
                lambda: self._cancelled,
                language=self.language,
            )
        except Exception as exc:
            self.failed.emit(self.name, str(exc))
            return
        if ok:
            self.finished_ok.emit(self.name, models.human_size(models.size(self.name, self.language)))
        else:
            self.cancelled.emit(self.name)


class MotionDialog(QDialog):
    """Dialog that rises in over a dimmed window and leaves the same way."""

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setWindowTitle(config.APP_NAME)
        self.setModal(True)
        self._motion = motion.WindowMotion(self)
        self._scrim: widgets.Scrim | None = None
        self._leaving = False

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        widgets.native_frame(self)
        if event.spontaneous():
            return
        self._leaving = False
        self._motion.enter(240)
        if self._scrim is None:
            self._scrim = widgets.Scrim(self.parentWidget())

    def done(self, result: int) -> None:
        if self._leaving:
            return
        self._leaving = True
        if self._scrim is not None:
            self._scrim.leave()
            self._scrim = None
        self._motion.leave(lambda: self._closed(result))

    def _closed(self, result: int) -> None:
        super().done(result)
        self._motion.reset()


class ModelRow(QWidget):
    download = Signal(str)
    delete = Signal(str)
    cancel = Signal(str)

    def __init__(
        self, name: str, language: str | None = None, parent: QWidget | None = None
    ) -> None:
        super().__init__(parent)
        self.name = name
        self.language = language
        self._busy = False

        title = QLabel(models.label(name))
        title.setObjectName("modelName")
        summary = QLabel(SUMMARY.get(name, ""))
        summary.setObjectName("modelMeta")
        summary.setWordWrap(True)
        self.meta = QLabel()
        self.meta.setObjectName("modelMeta")
        self.meta.setWordWrap(True)
        self.meta.setMinimumWidth(0)

        self.action = widgets.Button("Download")
        self.action.clicked.connect(self._on_action)
        self.remove = widgets.Button("Delete", "quiet")
        self.remove.setToolTip("Delete the downloaded model files")
        self.remove.clicked.connect(lambda: self.delete.emit(self.name))

        self.progress = widgets.ProgressLine(padding=10)

        text = QVBoxLayout()
        text.setSpacing(3)
        text.addWidget(title)
        text.addWidget(summary)

        controls = QHBoxLayout()
        controls.setSpacing(8)
        controls.addWidget(self.meta, 1)
        controls.addWidget(self.remove)
        controls.addWidget(self.action)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 13, 0, 13)
        layout.setSpacing(0)
        layout.addLayout(text)
        layout.addSpacing(8)
        layout.addLayout(controls)
        layout.addWidget(self.progress)

        self._effect: QGraphicsOpacityEffect | None = None
        self._entered = motion.Value(self, 1.0, self._on_enter)
        self.refresh()

    def enter(self, delay: int) -> None:
        """Fade in as one step of the list's staggered entrance."""
        if not motion.enabled():
            return
        self._effect = QGraphicsOpacityEffect(self)
        self.setGraphicsEffect(self._effect)
        self._entered.set(0.0)
        self._entered.to(1.0, motion.SLOW, delay=delay, done=self._settle)

    def _on_enter(self) -> None:
        if self._effect is not None:
            self._effect.setOpacity(self._entered())

    def _settle(self) -> None:
        self._effect = None
        self.setGraphicsEffect(None)

    def refresh(self) -> None:
        ready = models.is_ready(self.name, self.language)
        size = models.human_size(models.size(self.name, self.language))
        self.action.setVisible(self._busy or not ready)
        self.remove.setVisible(ready and not self._busy)
        if self._busy:
            self.meta.setText(size)
            self.action.setText("Cancel")
            self.action.setToolTip("Cancel download")
            return
        self.progress.fold()
        partial = 0 if ready else self._partial_size()
        if partial:
            self.meta.setText(f"{models.human_size(partial)} of {size}")
        else:
            self.meta.setText(f"Installed, {size}" if ready else size)
        self.action.setText("Resume" if partial else "Download")
        self.action.setToolTip(
            "Resume the interrupted download" if partial else f"Download this model ({size})"
        )

    def _partial_size(self) -> int:
        folder = models.model_dir(self.name)
        return sum(p.stat().st_size for p in folder.glob("*.part")) if folder.exists() else 0

    def _on_action(self) -> None:
        if self._busy:
            self.cancel.emit(self.name)
        else:
            self.download.emit(self.name)

    def set_busy(self, busy: bool) -> None:
        self._busy = busy
        self.action.setEnabled(True)
        self.refresh()

    def set_progress(self, done: int, total: int, speed: float) -> None:
        self.progress.set_value(done * 100 / total if total else 0)
        eta = (total - done) / speed if speed > 1 else 0
        self.meta.setText(
            f"{models.human_size(done)} of {models.human_size(total)}, "
            f"{models.human_size(speed)}/s, {int(eta)} s left"
        )


class ModelDialog(MotionDialog):
    """Download, resume, or delete speech models without leaving the app."""

    ready_to_start = Signal(str)

    def __init__(
        self,
        parent: QWidget,
        auto_model: str | None = None,
        language: str | None = None,
    ) -> None:
        super().__init__(parent)
        self.resize(620, 610)
        self.setMinimumSize(360, 320)

        self._rows: dict[str, ModelRow] = {}
        self._task: DownloadTask | None = None
        self._pending_result: int | None = None
        self._auto_model = auto_model
        self._language = language

        root = QVBoxLayout(self)
        root.setContentsMargins(28, 22, 28, 20)
        root.setSpacing(6)

        title = QLabel("Speech models")
        title.setObjectName("dialogTitle")
        subtitle = QLabel(
            "Downloaded once, then used offline. Interrupted downloads can resume."
        )
        subtitle.setObjectName("dialogSubtitle")
        subtitle.setWordWrap(True)

        holder = QWidget()
        rows = QVBoxLayout(holder)
        rows.setContentsMargins(0, 0, 0, 0)
        rows.setSpacing(0)
        for name, _ in config.MODELS:
            if self._rows:
                line = QFrame()
                line.setObjectName("separator")
                line.setFixedHeight(1)
                rows.addWidget(line)
            row = ModelRow(name, language)
            row.download.connect(self.start_download)
            row.cancel.connect(self.cancel_download)
            row.delete.connect(self._delete)
            rows.addWidget(row)
            self._rows[name] = row
        rows.addStretch(1)

        scroll = QScrollArea()
        scroll.setObjectName("modelScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setWidget(holder)

        footer = QHBoxLayout()
        self._disk = widgets.RollingLabel(13, "MUTED")
        close = widgets.Button("Done")
        close.setDefault(True)
        close.clicked.connect(self.accept)
        footer.addWidget(self._disk, 1)
        footer.addWidget(close)

        root.addWidget(title)
        root.addWidget(subtitle)
        root.addSpacing(6)
        root.addWidget(scroll, 1)
        root.addLayout(footer)
        self._update_disk()

        if auto_model and not models.is_ready(auto_model, language):
            self.start_download(auto_model)

    def _update_disk(self) -> None:
        self._disk.setText(
            f"{models.human_size(models.disk_usage())} used, "
            f"{models.human_size(models.free_space())} free"
        )

    def start_download(self, name: str) -> None:
        if self._task is not None:
            return
        row = self._rows[name]
        needed = models.size(name, self._language)
        if needed and models.free_space() < needed * 1.05:
            row.meta.setText(
                f"Not enough disk space, needs {models.human_size(needed)}"
            )
            return
        row.set_busy(True)
        task = DownloadTask(name, self._language, self)
        task.progress.connect(self._on_progress)
        task.finished_ok.connect(self._on_done)
        task.cancelled.connect(self._on_cancelled)
        task.failed.connect(self._on_failed)
        self._task = task
        for other in self._rows.values():
            other.action.setEnabled(other.name == name)
        task.start()

    def cancel_download(self, name: str) -> None:
        if self._task is not None and self._task.name == name:
            self._task.cancel()
            self._rows[name].meta.setText("Stopping…")

    def _on_progress(self, name: str, done: int, total: int, speed: float) -> None:
        row = self._rows.get(name)
        if row:
            row.set_progress(done, total, speed)

    def _finish(self) -> bool:
        if self._task is not None:
            # Result signals are emitted immediately before run() returns.
            self._task.wait()
            self._task = None
        for row in self._rows.values():
            row.action.setEnabled(True)
        self._update_disk()
        if self._pending_result is not None:
            result, self._pending_result = self._pending_result, None
            QTimer.singleShot(0, lambda: self.done(result))
            return True
        return False

    def _on_done(self, name: str, _size: str) -> None:
        if self._finish():
            return
        self._rows[name].set_busy(False)
        if name == self._auto_model:
            self.ready_to_start.emit(name)

    def _on_cancelled(self, name: str) -> None:
        if self._finish():
            return
        self._rows[name].set_busy(False)

    def _on_failed(self, name: str, message: str) -> None:
        if self._finish():
            return
        self._rows[name].set_busy(False)
        self._rows[name].meta.setText(f"Failed: {message[:48]}")

    def _delete(self, name: str) -> None:
        if self._task is not None:
            return
        models.delete(name)
        self._rows[name].refresh()
        self._update_disk()

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        if not event.spontaneous():
            for index, row in enumerate(self._rows.values()):
                row.enter(60 + index * 35)

    def done(self, result: int) -> None:
        if self._task is not None:
            self._pending_result = result
            self._task.cancel()
            self._rows[self._task.name].meta.setText("Stopping…")
            return
        super().done(result)


class EditDialog(MotionDialog):
    """Correct one committed paragraph without touching the live stream."""

    def __init__(self, parent: QWidget, text: str) -> None:
        super().__init__(parent)
        self.resize(560, 280)

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 20)
        root.setSpacing(14)

        title = QLabel("Edit paragraph")
        title.setObjectName("dialogTitle")
        self.edit = QTextEdit()
        self.edit.setObjectName("editArea")
        self.edit.setPlainText(text)

        row = QHBoxLayout()
        row.addStretch(1)
        cancel = widgets.Button("Cancel", "quiet")
        cancel.clicked.connect(self.reject)
        save = widgets.Button("Save", "primary")
        save.clicked.connect(self.accept)
        row.addWidget(cancel)
        row.addWidget(save)

        root.addWidget(title)
        root.addWidget(self.edit, 1)
        root.addLayout(row)

    def value(self) -> str:
        return self.edit.toPlainText().strip()
