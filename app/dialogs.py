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

from app import config, models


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


class ModelRow(QFrame):
    download = Signal(str)
    delete = Signal(str)
    cancel = Signal(str)

    def __init__(self, name: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.name = name
        self.setObjectName("modelRow")
        self._busy = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 12, 12)
        layout.setSpacing(8)

        top = QHBoxLayout()
        top.setSpacing(8)
        title = QLabel(models.label(name))
        title.setObjectName("modelName")
        self.meta = QLabel("")
        self.meta.setObjectName("modelMeta")

        self.badge = QLabel(
            "PERSIAN" if name == "shenava-koochik" else "BEST FOR PERSIAN"
        )
        self.badge.setObjectName("badge")
        self.badge.setFixedHeight(18)
        self.badge.setVisible(
            name in ("shenava-koochik", "large-v3-turbo", "large-v3")
        )

        self.action = QPushButton("Download")
        self.action.setObjectName("modelAction")
        self.action.setFixedHeight(30)
        self.action.setCursor(Qt.CursorShape.PointingHandCursor)
        self.action.clicked.connect(self._on_action)

        self.remove = QPushButton("Delete")
        self.remove.setObjectName("modelDelete")
        self.remove.setFixedHeight(30)
        self.remove.setCursor(Qt.CursorShape.PointingHandCursor)
        self.remove.setToolTip("Delete the downloaded model files")
        self.remove.clicked.connect(lambda: self.delete.emit(self.name))

        top.addWidget(title)
        top.addWidget(self.badge)
        top.addWidget(self.meta, 1)
        top.addWidget(self.remove)
        top.addWidget(self.action)

        self.progress = QProgressBar()
        self.progress.setObjectName("modelProgress")
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(6)
        self.progress.hide()

        layout.addLayout(top)
        layout.addWidget(self.progress)
        self.refresh()

    def refresh(self) -> None:
        ready = models.is_ready(self.name)
        size = models.human_size(models.SIZES.get(self.name, 0))
        if self._busy:
            self.meta.setText(f"Downloading · {size}")
            self.action.setText("Cancel")
            self.action.setToolTip("Cancel download")
            self.remove.setVisible(False)
            self.remove.setEnabled(False)
        elif ready:
            self.meta.setText(f"Downloaded · {size}")
            self.action.setText("Re-download")
            self.action.setToolTip("Download this model again")
            self.remove.setVisible(True)
            self.remove.setEnabled(True)
            self.progress.hide()
        else:
            partial = self._partial_size()
            self.meta.setText(
                f"{size}" + (f" · {models.human_size(partial)} paused" if partial else " · not downloaded")
            )
            self.action.setText("Resume" if partial else "Download")
            self.action.setToolTip(
                "Resume the interrupted download"
                if partial
                else f"Download this model ({size})"
            )
            self.remove.setVisible(False)
            self.remove.setEnabled(False)
            self.progress.hide()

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
            f"{models.human_size(done)} / {models.human_size(total)} · "
            f"{models.human_size(speed)}/s · {int(eta)}s left"
        )


class ModelDialog(QDialog):
    """Download, resume, or delete speech models without leaving the app."""

    ready_to_start = Signal(str)

    def __init__(self, parent: QWidget, auto_model: str | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Speech models")
        self.setModal(True)
        self.resize(600, 560)
        self.setObjectName("modelDialog")

        self._rows: dict[str, ModelRow] = {}
        self._task: DownloadTask | None = None
        self._auto_model = auto_model

        root = QVBoxLayout(self)
        root.setContentsMargins(22, 20, 22, 18)
        root.setSpacing(12)

        title = QLabel("Speech models")
        title.setObjectName("dialogTitle")
        subtitle = QLabel(
            "Downloaded once, then transcription runs fully offline. "
            "You can resume an interrupted download."
        )
        subtitle.setObjectName("dialogSubtitle")
        subtitle.setWordWrap(True)

        holder = QWidget()
        rows = QVBoxLayout(holder)
        rows.setContentsMargins(0, 0, 0, 0)
        rows.setSpacing(8)
        for name, _ in config.MODELS:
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
        scroll.setWidget(holder)

        footer = QHBoxLayout()
        self._disk = QLabel("")
        self._disk.setObjectName("modelMeta")
        close = QPushButton("Done")
        close.setObjectName("ghost")
        close.setFixedHeight(34)
        close.clicked.connect(self.accept)
        footer.addWidget(self._disk, 1)
        footer.addWidget(close)

        root.addWidget(title)
        root.addWidget(subtitle)
        root.addWidget(scroll, 1)
        root.addLayout(footer)
        self._update_disk()

        if auto_model and not models.is_ready(auto_model):
            self.start_download(auto_model)

    def _update_disk(self) -> None:
        self._disk.setText(
            f"On disk: {models.human_size(models.disk_usage())} · "
            f"Free: {models.human_size(models.free_space())}"
        )

    def start_download(self, name: str) -> None:
        if self._task is not None:
            return
        row = self._rows[name]
        needed = models.SIZES.get(name, 0)
        if needed and models.free_space() < needed * 1.05:
            row.meta.setText(
                f"Not enough disk space — need {models.human_size(needed)}"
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
        self._rows[name].meta.setText(f"Failed · {message[:60]}")

    def _delete(self, name: str) -> None:
        if self._task is not None:
            return
        models.delete(name)
        self._rows[name].refresh()
        self._update_disk()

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
        self.setWindowTitle("Edit paragraph")
        self.setModal(True)
        self.resize(520, 220)

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 18, 20, 16)
        root.setSpacing(10)

        title = QLabel("Edit paragraph")
        title.setObjectName("dialogTitle")
        self.edit = QTextEdit()
        self.edit.setObjectName("editArea")
        self.edit.setPlainText(text)

        row = QHBoxLayout()
        row.addStretch(1)
        cancel = QPushButton("Cancel")
        cancel.setObjectName("ghost")
        cancel.setFixedHeight(34)
        cancel.clicked.connect(self.reject)
        save = QPushButton("Save")
        save.setObjectName("primary")
        save.setFixedHeight(34)
        save.clicked.connect(self.accept)
        row.addWidget(cancel)
        row.addWidget(save)

        root.addWidget(title)
        root.addWidget(self.edit, 1)
        root.addLayout(row)

    def value(self) -> str:
        return self.edit.toPlainText().strip()