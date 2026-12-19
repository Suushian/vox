"""Visual system — palette, metrics and the application stylesheet."""

from __future__ import annotations

# --------------------------------------------------------------------- colour
BG = "#0A0B0D"
SURFACE = "#101216"
SURFACE_2 = "#16181D"
SURFACE_3 = "#1C1F25"
BORDER = "#1F2228"
BORDER_2 = "#2C3038"

TEXT = "#E9EBEE"
TEXT_DIM = "#8B9199"
MUTED = "#6A7078"
FAINT = "#464B53"

ACCENT = "#C9F26B"
ACCENT_HI = "#DCFF92"
ACCENT_LO = "#A9CD55"

DANGER = "#FF7A7A"
WARN = "#E6BE72"

FONT_STACK = (
    '"Inter Variable", "Inter", "Vazirmatn", "Segoe UI Variable Text", '
    '"Segoe UI", "Tahoma", "Helvetica Neue", Arial, sans-serif'
)

RADIUS = 14

# ------------------------------------------------------------------ stylesheet
_QSS = """
QWidget {
    color: @TEXT@;
    font-family: @FONT_STACK@;
    font-size: 13px;
    background: transparent;
}

QFrame#shell {
    background: @BG@;
    border: 1px solid @BORDER@;
    border-radius: @RADIUS@px;
}

QFrame#card {
    background: @SURFACE@;
    border: 1px solid @BORDER@;
    border-radius: 12px;
}
QFrame#card[live="true"] { border-color: #2B3420; }

QLabel { background: transparent; }
QLabel#wordmark { color: @TEXT@; }
QLabel#version { font-size: 11px; color: @FAINT@; }
QLabel#status { font-size: 12px; font-weight: 500; color: @TEXT_DIM@; }
QLabel#sectionLabel { color: @FAINT@; }
QLabel#stat { font-size: 12px; color: @MUTED@; }
QLabel#hint { font-size: 12px; color: @MUTED@; }

QFrame#hairline { background: @BORDER@; border: none; }

/* ------------------------------------------------------------- combo box */
QComboBox {
    background: @SURFACE_2@;
    border: 1px solid @BORDER@;
    border-radius: 9px;
    padding: 0 28px 0 12px;
    height: 34px;
    color: @TEXT_DIM@;
    font-size: 12px;
}
QComboBox:hover { border-color: @BORDER_2@; color: @TEXT@; }
QComboBox:focus { border-color: @BORDER_2@; }
QComboBox:on { border-color: @BORDER_2@; color: @TEXT@; }
QComboBox::drop-down { border: none; width: 22px; }
QComboBox:disabled { color: #4C525A; border-color: #191C21; background: #121418; }
QComboBox::down-arrow { image: none; width: 0px; height: 0px; }
QComboBox QAbstractItemView {
    background: @SURFACE_2@;
    border: 1px solid @BORDER_2@;
    border-radius: 10px;
    padding: 6px;
    color: @TEXT_DIM@;
    selection-background-color: @SURFACE_3@;
    selection-color: @TEXT@;
    outline: 0;
}
QComboBox QAbstractItemView::item {
    padding: 7px 10px;
    border-radius: 6px;
    min-height: 18px;
}

/* -------------------------------------------------------------- buttons */
QPushButton {
    border: none;
    border-radius: 9px;
    font-size: 12px;
    font-weight: 500;
    color: @TEXT_DIM@;
    padding: 0 14px;
    height: 34px;
}
QPushButton#ghost { background: transparent; border: 1px solid @BORDER@; }
QPushButton#ghost:hover { background: @SURFACE_2@; border-color: @BORDER_2@; color: @TEXT@; }
QPushButton#ghost:pressed { background: @SURFACE_3@; }
QPushButton#ghost:disabled { color: @FAINT@; border-color: @BORDER@; }

QPushButton#icon {
    background: transparent;
    border: none;
    border-radius: 8px;
    color: @FAINT@;
    font-size: 13px;
    padding: 0;
    width: 30px;
    height: 30px;
}
QPushButton#icon:hover { background: @SURFACE_2@; color: @TEXT@; }

QPushButton#chrome {
    background: transparent;
    border: none;
    border-radius: 7px;
    color: @FAINT@;
    font-size: 13px;
    padding: 0;
    width: 30px;
    height: 26px;
}
QPushButton#chrome:hover { background: @SURFACE_2@; color: @TEXT@; }
QPushButton#chromeClose:hover { background: #2A1416; color: @DANGER@; }

QPushButton#primary {
    background: @ACCENT@;
    color: #0A0B0D;
    border: 1px solid @ACCENT@;
    border-radius: 10px;
    font-size: 13px;
    font-weight: 600;
    height: 40px;
    padding: 0 24px;
}
QPushButton#primary:hover { background: @ACCENT_HI@; border-color: @ACCENT_HI@; }
QPushButton#primary:pressed { background: @ACCENT_LO@; border-color: @ACCENT_LO@; }
QPushButton#primary:disabled { background: @SURFACE_2@; border-color: @BORDER@; color: @FAINT@; }

QPushButton#primary[state="stop"] {
    background: @SURFACE_2@;
    border: 1px solid @BORDER_2@;
    color: @DANGER@;
}
QPushButton#primary[state="stop"]:hover { background: #1B1E24; border-color: #3A3F49; }

/* --------------------------------------------------------------- editor */
QTextEdit#transcript {
    background: transparent;
    border: none;
    padding: 0;
    color: @TEXT@;
    selection-background-color: #3B4A22;
    selection-color: #F2FFDA;
}

/* ------------------------------------------------------------ scrollbar */
QScrollBar:vertical {
    background: transparent;
    width: 10px;
    margin: 6px 2px 6px 0;
}
QScrollBar::handle:vertical {
    background: #2C3038;
    min-height: 36px;
    border-radius: 4px;
    margin: 0 3px;
}
QScrollBar::handle:vertical:hover { background: #3A3F49; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: none; }
QScrollBar:horizontal { height: 0px; }

/* ----------------------------------------------------------------- menu */
QMenu {
    background: @SURFACE_2@;
    border: 1px solid @BORDER_2@;
    border-radius: 10px;
    padding: 6px;
    color: @TEXT_DIM@;
}
QMenu::item { padding: 7px 26px 7px 12px; border-radius: 6px; }
QMenu::item:selected { background: @SURFACE_3@; color: @TEXT@; }
QMenu::separator { height: 1px; background: @BORDER@; margin: 5px 8px; }
QMenu::item:disabled { color: @FAINT@; }

QToolTip {
    background: @SURFACE_3@;
    color: @TEXT@;
    border: 1px solid @BORDER_2@;
    border-radius: 6px;
    padding: 5px 8px;
    font-size: 11px;
}

QSizeGrip { background: transparent; width: 14px; height: 14px; }

QLabel#toast {
    background: #1D2027;
    border: 1px solid #2E333C;
    border-radius: 8px;
    color: #DDE0E5;
    font-size: 12px;
    padding: 7px 14px;
}
"""


def stylesheet() -> str:
    tokens = {
        "BG": BG,
        "SURFACE": SURFACE,
        "SURFACE_2": SURFACE_2,
        "SURFACE_3": SURFACE_3,
        "BORDER": BORDER,
        "BORDER_2": BORDER_2,
        "TEXT": TEXT,
        "TEXT_DIM": TEXT_DIM,
        "MUTED": MUTED,
        "FAINT": FAINT,
        "ACCENT": ACCENT,
        "ACCENT_HI": ACCENT_HI,
        "ACCENT_LO": ACCENT_LO,
        "DANGER": DANGER,
        "FONT_STACK": FONT_STACK,
        "RADIUS": str(RADIUS),
    }
    css = _QSS
    for key, value in tokens.items():
        css = css.replace(f"@{key}@", value)
    return css