"""Visual system — neutral palettes, type sizes and the application stylesheet.

The interface is strictly neutral: every colour is a pure grey. State is
carried by contrast, weight and wording instead of hue. Each token has one job
(surface, element, border, text or solid), and both palettes share the same
names, so widgets can read ``theme.TEXT`` while painting and follow a theme
change without extra work.
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPalette

_DARK = {
    "CHROME": "#101010",         # title bar and control bar
    "SHEET": "#171717",          # reading surface
    "POPUP": "#1E1E1E",          # menus, dialogs, floating surfaces
    "ELEMENT": "#242424",        # resting control
    "ELEMENT_HOVER": "#2C2C2C",
    "ELEMENT_ACTIVE": "#353535",
    "BORDER": "#262626",         # separators
    "BORDER_STRONG": "#3A3A3A",  # outlines of floating or interactive things
    "TEXT": "#EDEDED",
    "TEXT_DIM": "#B4B4B4",
    "MUTED": "#8F8F8F",
    "FAINT": "#6A6A6A",          # disabled only
    "SOLID": "#EDEDED",          # primary action
    "SOLID_HOVER": "#FFFFFF",
    "SOLID_ACTIVE": "#D0D0D0",
    "SOLID_INK": "#141414",
    "SELECTION": "#404040",
}

_LIGHT = {
    "CHROME": "#F3F3F3",
    "SHEET": "#FFFFFF",
    "POPUP": "#FFFFFF",
    "ELEMENT": "#F0F0F0",
    "ELEMENT_HOVER": "#E8E8E8",
    "ELEMENT_ACTIVE": "#DEDEDE",
    "BORDER": "#E6E6E6",
    "BORDER_STRONG": "#D2D2D2",
    "TEXT": "#1B1B1B",
    "TEXT_DIM": "#525252",
    "MUTED": "#6B6B6B",
    "FAINT": "#A3A3A3",
    "SOLID": "#1B1B1B",
    "SOLID_HOVER": "#333333",
    "SOLID_ACTIVE": "#000000",
    "SOLID_INK": "#FFFFFF",
    "SELECTION": "#D6D6D6",
}

# Active palette. ``use()`` replaces these module attributes at runtime.
CHROME = SHEET = POPUP = ""
ELEMENT = ELEMENT_HOVER = ELEMENT_ACTIVE = ""
BORDER = BORDER_STRONG = ""
TEXT = TEXT_DIM = MUTED = FAINT = ""
SOLID = SOLID_HOVER = SOLID_ACTIVE = SOLID_INK = ""
SELECTION = ""
IS_DARK = True

FONT_STACK = (
    '"Inter Variable", "Inter", "Vazirmatn", "Segoe UI Variable Text", '
    '"Segoe UI", "Tahoma", "Helvetica Neue", Arial, sans-serif'
)

MODES: list[tuple[str, str]] = [
    ("system", "Match system"),
    ("light", "Light"),
    ("dark", "Dark"),
]

# ------------------------------------------------------------------ stylesheet
_QSS = """
QWidget {
    color: @TEXT@;
    font-family: @FONT_STACK@;
    font-size: 13px;
    background: transparent;
}

/* ---------------------------------------------------------------- window */
QFrame#shell { background: @CHROME@; border: none; }
QFrame#sheet {
    background: @SHEET@;
    border: 1px solid @BORDER@;
    border-radius: 10px;
}
QFrame#separator { background: @BORDER@; border: none; }

QLabel#wordmark { font-size: 13px; font-weight: 600; }
QLabel#words { color: @MUTED@; font-size: 12px; }
QLabel#status { color: @MUTED@; font-size: 13px; }
QLabel#status[strong="true"] { color: @TEXT@; font-weight: 500; }
QLabel#clock { color: @TEXT_DIM@; font-size: 13px; }

QLabel#emptyTitle { font-size: 20px; font-weight: 600; }
QLabel#emptySub { color: @TEXT_DIM@; font-size: 14px; }
QLabel#emptyHint { color: @MUTED@; font-size: 12px; }

QTextEdit#transcript {
    background: transparent;
    border: none;
    padding: 0;
    selection-background-color: @SELECTION@;
    selection-color: @TEXT@;
}

/* --------------------------------------------------------------- buttons */
QPushButton {
    background: @ELEMENT@;
    border: none;
    border-radius: 7px;
    color: @TEXT@;
    font-size: 13px;
    font-weight: 500;
    padding: 0 14px;
    height: 32px;
}
QPushButton:hover { background: @ELEMENT_HOVER@; }
QPushButton:pressed { background: @ELEMENT_ACTIVE@; }
QPushButton:disabled { color: @FAINT@; }
QPushButton:focus { border: 1px solid @MUTED@; }

QPushButton#primary { background: @SOLID@; color: @SOLID_INK@; }
QPushButton#primary:hover { background: @SOLID_HOVER@; }
QPushButton#primary:pressed { background: @SOLID_ACTIVE@; }

QPushButton#quiet { background: transparent; color: @MUTED@; padding: 0 10px; }
QPushButton#quiet:hover { background: @ELEMENT_HOVER@; color: @TEXT@; }
QPushButton#quiet:pressed { background: @ELEMENT_ACTIVE@; }
QPushButton#quiet:disabled { color: @FAINT@; }

QPushButton#jumpButton {
    background: @POPUP@;
    border: 1px solid @BORDER_STRONG@;
    border-radius: 8px;
    font-size: 12px;
    padding: 0 12px;
}
QPushButton#jumpButton:hover { background: @ELEMENT_HOVER@; }

/* ------------------------------------------------------------- scrollbar */
QScrollBar:vertical { background: transparent; width: 12px; margin: 6px 0; }
QScrollBar::handle:vertical {
    background: @ELEMENT_ACTIVE@;
    min-height: 40px;
    border-radius: 3px;
    margin: 0 3px;
}
QScrollBar::handle:vertical:hover { background: @FAINT@; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: none; }
QScrollBar:horizontal { height: 0; }

/* ------------------------------------------------------------------ menu */
QMenu {
    background: @POPUP@;
    border: 1px solid @BORDER_STRONG@;
    border-radius: 9px;
    padding: 5px;
}
QMenu::item { padding: 7px 24px 7px 8px; border-radius: 6px; color: @TEXT@; }
QMenu::item:selected { background: @ELEMENT_HOVER@; }
QMenu::item:disabled { color: @MUTED@; background: transparent; }
QMenu::icon { padding-left: 6px; }
QMenu::icon:checked { background: transparent; border: none; }
QMenu::separator { height: 1px; background: @BORDER@; margin: 5px 8px; }

QToolTip {
    background: @POPUP@;
    color: @TEXT@;
    border: 1px solid @BORDER_STRONG@;
    padding: 5px 8px;
    font-size: 12px;
}
QSizeGrip { background: transparent; image: none; width: 14px; height: 14px; }

/* ---------------------------------------------------------------- search */
QLineEdit#searchEdit {
    background: transparent;
    border: none;
    font-size: 14px;
    selection-background-color: @SELECTION@;
    selection-color: @TEXT@;
}
QLabel#searchCount { color: @MUTED@; font-size: 12px; }

/* ---------------------------------------------------------------- notice */
QFrame#banner { background: transparent; border: none; border-top: 1px solid @BORDER@; }
QLabel#bannerText { font-size: 13px; }
QProgressBar {
    background: @ELEMENT_ACTIVE@;
    border: none;
    border-radius: 2px;
}
QProgressBar::chunk { background: @TEXT@; border-radius: 2px; }
QLabel#toast {
    background: @SOLID@;
    color: @SOLID_INK@;
    border-radius: 8px;
    font-size: 13px;
    padding: 9px 14px;
}

/* ---------------------------------------------------------- mini overlay */
QFrame#miniShell { background: @POPUP@; border: none; }
QLabel#miniFinal { color: @MUTED@; font-size: 13px; }
QLabel#miniPartial { color: @TEXT@; font-size: 15px; }

/* --------------------------------------------------------------- dialogs */
QDialog { background: @SHEET@; }
QLabel#dialogTitle { font-size: 18px; font-weight: 600; }
QLabel#dialogSubtitle, QLabel#modelMeta { color: @MUTED@; font-size: 13px; }
QLabel#modelName { font-size: 14px; font-weight: 500; }
QScrollArea#modelScroll, QScrollArea#modelScroll > QWidget > QWidget {
    background: transparent;
    border: none;
}
QTextEdit#editArea {
    background: transparent;
    border: 1px solid @BORDER_STRONG@;
    border-radius: 8px;
    padding: 10px;
    font-size: 15px;
    selection-background-color: @SELECTION@;
    selection-color: @TEXT@;
}
QTextEdit#editArea:focus { border-color: @MUTED@; }
"""


def use(dark: bool) -> None:
    """Make one of the two palettes current."""
    globals().update(_DARK if dark else _LIGHT)
    globals()["IS_DARK"] = bool(dark)


def stylesheet() -> str:
    css = _QSS.replace("@FONT_STACK@", FONT_STACK)
    for key in _DARK:
        css = css.replace(f"@{key}@", globals()[key])
    return css


def palette() -> QPalette:
    """Complete palette so native-drawn parts match the stylesheet."""
    role = QPalette.ColorRole
    result = QPalette()
    for key, value in (
        (role.Window, CHROME),
        (role.WindowText, TEXT),
        (role.Base, SHEET),
        (role.AlternateBase, ELEMENT),
        (role.Text, TEXT),
        (role.PlaceholderText, MUTED),
        (role.Button, ELEMENT),
        (role.ButtonText, TEXT),
        (role.BrightText, TEXT),
        (role.Link, TEXT),
        (role.LinkVisited, TEXT_DIM),
        (role.Highlight, SELECTION),
        (role.HighlightedText, TEXT),
        (role.ToolTipBase, POPUP),
        (role.ToolTipText, TEXT),
        (role.Light, BORDER_STRONG),
        (role.Midlight, BORDER_STRONG),
        (role.Mid, BORDER),
        (role.Dark, BORDER),
        (role.Shadow, "#000000"),
    ):
        result.setColor(key, QColor(value))
    for key in (role.WindowText, role.Text, role.ButtonText, role.PlaceholderText):
        result.setColor(QPalette.ColorGroup.Disabled, key, QColor(FAINT))
    return result


def apply(app, mode: str = "system") -> None:
    """Resolve ``mode`` and restyle the whole application."""
    if mode == "system":
        dark = app.styleHints().colorScheme() != Qt.ColorScheme.Light
    else:
        dark = mode != "light"
    use(dark)
    app.setPalette(palette())
    app.setStyleSheet(stylesheet())


use(True)
