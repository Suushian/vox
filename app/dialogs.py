"""Modal surfaces: speech-model manager and paragraph editing."""

from __future__ import annotations

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from app import config, models, widgets

SUMMARY = {
    "shenava-koochik": "Persian only. The best choice for Persian.",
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

    def __init__(self, name: str, parent=None) -> None:
        super().__init__(parent)
        self.name = name
        self._cancelled = False

    def cancel(self) -> None:
        self._cancelled = True

    def run(self) -> None:
        try:
            ok = models.download(
                self.name,
                lambda done, total, speed: self.progress.emit(self.name, done, total, speed),
                lambda: self._cancelled,
            )
        except Exception as exc:
            self.failed.emit(self.name, str(exc))
            return
        if ok:
            self.finished_ok.emit(self.name, models.human_size(models.SIZES.get(self.name, 0)))
        else:
            self.cancelled.emit(self.name)


class ModelRow(QWidget):
    download = Signal(str)
    delete = Signal(str)
    cancel = Signal(str)

    def __init__(self, name: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.name = name
        self._busy = False

        title = QLabel(models.label(name))
        title.setObjectName("modelName")
        summary = QLabel(SUMMARY.get(name, ""))
        summary.setObjectName("modelMeta")
        self.meta = QLabel("")
        self.meta.setObjectName("modelMeta")

        self.action = QPushButton("Download")
        self.action.clicked.connect(self._on_action)
        self.remove = QPushButton("Delete")
        self.remove.setObjectName("quiet")
        self.remove.setToolTip("Delete the downloaded model files")
        self.remove.clicked.connect(lambda: self.delete.emit(self.name))

        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(4)
        self.progress.hide()

        text = QVBoxLayout()
        text.setSpacing(3)
        text.addWidget(title)
        text.addWidget(summary)

        top = QHBoxLayout()
        top.setSpacing(12)
        top.addLayout(text, 1)
        top.addWidget(self.meta)
        top.addWidget(self.remove)
        top.addWidget(self.action)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 13, 0, 13)
        layout.setSpacing(10)
        layout.addLayout(top)
        layout.addWidget(self.progress)
        self.refresh()

    def refresh(self) -> None:
        ready = models.is_ready(self.name)
        size = models.human_size(models.SIZES.get(self.name, 0))
        self.action.setVisible(self._busy or not ready)
        self.remove.setVisible(ready and not self._busy)
        if self._busy:
            self.meta.setText(size)
            self.action.setText("Cancel")
            self.action.setToolTip("Cancel download")
            return
        self.progress.hide()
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
        percent = int(done * 100 / total) if total else 0
        self.progress.show()
        self.progress.setValue(percent)
        eta = (total - done) / speed if speed > 1 else 0
        self.meta.setText(
            f"{models.human_size(done)} of {models.human_size(total)}, "
            f"{models.human_size(speed)}/s, {int(eta)} s left"
        )


class ModelDialog(QDialog):
    """Download, resume, or delete speech models without leaving the app."""

    ready_to_start = Signal(str)

    def __init__(self, parent: QWidget, auto_model: str | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(config.APP_NAME)
        self.setModal(True)
        self.resize(620, 610)

        self._rows: dict[str, ModelRow] = {}
        self._task: DownloadTask | None = None
        self._auto_model = auto_model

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
            row = ModelRow(name)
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
        self._disk = QLabel("")
        self._disk.setObjectName("modelMeta")
        close = QPushButton("Done")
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

        if auto_model and not models.is_ready(auto_model):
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
        needed = models.SIZES.get(name, 0)
        if needed and models.free_space() < needed * 1.05:
            row.meta.setText(
                f"Not enough disk space, needs {models.human_size(needed)}"
            )
            return
        row.set_busy(True)
        task = DownloadTask(name, self)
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

    def _finish(self) -> None:
        if self._task is not None:
            self._task.wait(3000)
            self._task = None
        for row in self._rows.values():
            row.action.setEnabled(True)
        self._update_disk()

    def _on_done(self, name: str, _size: str) -> None:
        self._finish()
        self._rows[name].set_busy(False)
        if name == self._auto_model:
            self.ready_to_start.emit(name)

    def _on_cancelled(self, name: str) -> None:
        self._finish()
        self._rows[name].set_busy(False)

    def _on_failed(self, name: str, message: str) -> None:
        self._finish()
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
        widgets.native_frame(self)

    def closeEvent(self, event) -> None:  # noqa: N802
        if self._task is not None:
            self._task.cancel()
            self._task.wait(3000)
            self._task = None
        super().closeEvent(event)


class EditDialog(QDialog):
    """Correct one committed paragraph without touching the live stream."""

    def __init__(self, parent: QWidget, text: str) -> None:
        super().__init__(parent)
        self.setWindowTitle(config.APP_NAME)
        self.setModal(True)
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
        cancel = QPushButton("Cancel")
        cancel.setObjectName("quiet")
        cancel.clicked.connect(self.reject)
        save = QPushButton("Save")
        save.setObjectName("primary")
        save.clicked.connect(self.accept)
        row.addWidget(cancel)
        row.addWidget(save)

        root.addWidget(title)
        root.addWidget(self.edit, 1)
        root.addLayout(row)

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        widgets.native_frame(self)

    def value(self) -> str:
        return self.edit.toPlainText().strip()