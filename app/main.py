"""Vox — real-time transcription of Windows system audio."""

from __future__ import annotations

import ctypes
import sys

from PySide6.QtGui import QFontDatabase, QIcon
from PySide6.QtWidgets import QApplication

from app import config, motion, theme
from app.log import install_excepthook, log
from app.window import MainWindow


def _load_fonts() -> None:
    """Register the bundled Inter family so typography is identical everywhere."""
    for filename in (
        "InterVariable.ttf",
        "InterVariable-Italic.ttf",
        "Vazirmatn.ttf",
    ):
        path = config.asset_path("fonts", filename)
        if path.exists():
            QFontDatabase.addApplicationFont(str(path))


def _set_windows_app_id() -> None:
    if sys.platform != "win32":
        return
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
            "Vox.LiveTranscription.1"
        )
    except Exception:
        pass


def main() -> int:
    install_excepthook()
    _set_windows_app_id()

    app = QApplication(sys.argv)
    app.setApplicationName(config.APP_NAME)
    app.setApplicationDisplayName(config.APP_NAME)
    app.setApplicationVersion(config.VERSION)
    app.setOrganizationName(config.APP_NAME)
    app.setStyle("Fusion")
    _load_fonts()
    theme.apply(app, config.Settings.load().theme)

    icon_path = config.asset_path("icon.png")
    if icon_path.exists():
        app.setWindowIcon(QIcon(str(icon_path)))

    log(f"Starting Vox {config.VERSION}")
    window = MainWindow()
    screen = app.primaryScreen()
    if screen is not None:
        available = screen.availableGeometry()
        window.resize(
            min(window.width(), available.width()),
            min(window.height(), available.height()),
        )
    window.show()
    code = app.exec()
    motion.stop_all(app, app.topLevelWidgets())
    return code


if __name__ == "__main__":
    raise SystemExit(main())