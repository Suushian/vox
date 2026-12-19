"""Vox — real-time transcription of Windows system audio."""

from __future__ import annotations

import ctypes
import sys

from PySide6.QtGui import QColor, QFontDatabase, QIcon, QPalette
from PySide6.QtWidgets import QApplication

from app import config, theme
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


def _palette() -> QPalette:
    """Complete dark palette so native-drawn bits never fall back to light."""
    palette = QPalette()
    palette.setColor(QPalette.ColorRole.Window, QColor(theme.BG))
    palette.setColor(QPalette.ColorRole.WindowText, QColor(theme.TEXT))
    palette.setColor(QPalette.ColorRole.Base, QColor(theme.SURFACE))
    palette.setColor(QPalette.ColorRole.AlternateBase, QColor(theme.SURFACE_2))
    palette.setColor(QPalette.ColorRole.Text, QColor(theme.TEXT))
    palette.setColor(QPalette.ColorRole.PlaceholderText, QColor(theme.FAINT))
    palette.setColor(QPalette.ColorRole.Button, QColor(theme.SURFACE_2))
    palette.setColor(QPalette.ColorRole.ButtonText, QColor(theme.TEXT))
    palette.setColor(QPalette.ColorRole.BrightText, QColor(theme.TEXT))
    palette.setColor(QPalette.ColorRole.Link, QColor(theme.ACCENT))
    palette.setColor(QPalette.ColorRole.LinkVisited, QColor(theme.ACCENT_LO))
    palette.setColor(QPalette.ColorRole.Highlight, QColor(theme.ACCENT))
    palette.setColor(QPalette.ColorRole.HighlightedText, QColor(theme.ACCENT_INK))
    palette.setColor(QPalette.ColorRole.ToolTipBase, QColor(theme.SURFACE_4))
    palette.setColor(QPalette.ColorRole.ToolTipText, QColor(theme.TEXT))
    disabled = QPalette.ColorGroup.Disabled
    palette.setColor(disabled, QPalette.ColorRole.WindowText, QColor(theme.FAINT))
    palette.setColor(disabled, QPalette.ColorRole.Text, QColor(theme.FAINT))
    palette.setColor(disabled, QPalette.ColorRole.ButtonText, QColor(theme.FAINT))
    palette.setColor(disabled, QPalette.ColorRole.PlaceholderText, QColor(theme.FAINT))
    palette.setColor(disabled, QPalette.ColorRole.Highlight, QColor(theme.ACCENT_DIM))
    palette.setColor(disabled, QPalette.ColorRole.HighlightedText, QColor(theme.TEXT_DIM))
    palette.setColor(QPalette.ColorRole.Light, QColor(theme.BORDER_HI))
    palette.setColor(QPalette.ColorRole.Midlight, QColor(theme.BORDER_2))
    palette.setColor(QPalette.ColorRole.Mid, QColor(theme.BORDER))
    palette.setColor(QPalette.ColorRole.Dark, QColor("#050607"))
    palette.setColor(QPalette.ColorRole.Shadow, QColor("#000000"))
    return palette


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
    app.setPalette(_palette())
    app.setStyleSheet(theme.stylesheet())

    icon_path = config.asset_path("icon.png")
    if icon_path.exists():
        app.setWindowIcon(QIcon(str(icon_path)))

    log(f"Starting Vox {config.VERSION}")
    window = MainWindow()
    screen = app.primaryScreen()
    if screen is not None:
        available = screen.availableGeometry()
        window.resize(
            min(1000, available.width() - 80),
            min(720, available.height() - 80),
        )
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())