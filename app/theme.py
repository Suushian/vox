"""Visual system — palette, metrics and the application stylesheet."""

from __future__ import annotations

# --------------------------------------------------------------------- colour
BG = "#08090B"
BG_TOP = "#0B0D10"
SURFACE = "#0F1115"
SURFACE_2 = "#15181D"
SURFACE_3 = "#1C2027"
SURFACE_4 = "#232932"
BORDER = "#1E222A"
BORDER_2 = "#2D333E"
BORDER_HI = "#3D4552"

TEXT = "#F0F2F5"
TEXT_DIM = "#ADB4BE"
MUTED = "#8A929E"
FAINT = "#606875"

ACCENT = "#C9F26B"
ACCENT_HI = "#DEFF97"
ACCENT_LO = "#A7CD54"
ACCENT_INK = "#0A0D06"
ACCENT_DIM = "#3B4B21"

DANGER = "#FF7C7C"
DANGER_HI = "#FFA0A0"
DANGER_BG = "#2B1619"
DANGER_BORDER = "#4A252A"
WARN = "#E9C17C"
WARN_BG = "#1B1610"
WARN_BORDER = "#332A1D"

FONT_STACK = (
    '"Inter Variable", "Inter", "Vazirmatn", "Segoe UI Variable Text", '
    '"Segoe UI", "Tahoma", "Helvetica Neue", Arial, sans-serif'
)

RADIUS = 16

# ------------------------------------------------------------------ stylesheet
_QSS = """
QWidget {
    color: @TEXT@;
    font-family: @FONT_STACK@;
    font-size: 13px;
    background: transparent;
}

QFrame#shell {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 @BG_TOP@, stop:0.45 @BG@, stop:1 #060708);
    border: 1px solid @BORDER@;
    border-radius: @RADIUS@px;
}
QFrame#shell[maximized="true"] { border-radius: 0px; }

QFrame#card {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 #111318, stop:1 #0C0E12);
    border: 1px solid @BORDER@;
    border-radius: 14px;
}

QLabel { background: transparent; }
QLabel#wordmark { color: @TEXT@; }
QLabel#version {
    font-size: 10px;
    font-weight: 500;
    color: @MUTED@;
    background: rgba(255, 255, 255, 7);
    border: 1px solid @BORDER@;
    border-radius: 6px;
    padding: 2px 7px;
}
QLabel#status { font-size: 12px; font-weight: 600; color: @TEXT_DIM@; }
QLabel#sectionLabel { color: @FAINT@; }
QLabel#stat { font-size: 11px; font-weight: 500; color: @MUTED@; }
QLabel#hint { font-size: 12px; color: @TEXT_DIM@; }

QFrame#hairline { background: @BORDER@; border: none; }
QFrame#statusPill {
    background: @SURFACE_2@;
    border: 1px solid @BORDER@;
    border-radius: 10px;
}
QFrame#statPill {
    background: transparent;
    border: 1px solid @BORDER@;
    border-radius: 7px;
}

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
QComboBox:hover { background: #181C22; border-color: @BORDER_2@; color: @TEXT@; }
QComboBox:focus, QComboBox:on {
    border-color: @ACCENT_LO@;
    color: @TEXT@;
    background: #171B21;
}
QComboBox:disabled { color: @FAINT@; border-color: #191C22; background: #101216; }
QComboBox::drop-down { border: none; width: 24px; }
QComboBox::down-arrow { image: none; width: 0px; height: 0px; }
QComboBox QAbstractItemView {
    background: @SURFACE_2@;
    border: 1px solid @BORDER_2@;
    border-radius: 10px;
    padding: 6px;
    color: @TEXT_DIM@;
    selection-background-color: @SURFACE_4@;
    selection-color: @TEXT@;
    outline: 0;
}
QComboBox QAbstractItemView::item {
    padding: 7px 10px;
    border-radius: 6px;
    min-height: 20px;
}

QPushButton#modelPicker {
    background: @SURFACE_2@;
    border: 1px solid @BORDER@;
    border-radius: 9px;
    padding: 0 28px 0 12px;
    color: @TEXT_DIM@;
    font-size: 12px;
    text-align: left;
}
QPushButton#modelPicker:hover { background: #181C22; border-color: @BORDER_2@; color: @TEXT@; }
QPushButton#modelPicker:focus { border-color: @ACCENT_LO@; color: @TEXT@; }
QPushButton#modelPicker:on { border-color: @ACCENT_LO@; color: @TEXT@; background: #171B21; }
QPushButton#modelPicker:disabled { color: @FAINT@; border-color: #191C22; background: #101216; }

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
QPushButton#ghost {
    background: rgba(255, 255, 255, 4);
    border: 1px solid @BORDER@;
}
QPushButton#ghost:hover { background: @SURFACE_3@; border-color: @BORDER_2@; color: @TEXT@; }
QPushButton#ghost:pressed { background: @SURFACE_4@; }
QPushButton#ghost:disabled { color: @FAINT@; border-color: #191C22; background: transparent; }
QPushButton#ghost:focus { border-color: @ACCENT_LO@; color: @TEXT@; }

/* Custom-painted controls handle their own backgrounds. */
QPushButton#startButton, QPushButton#icon, QPushButton#chrome, QPushButton#chromeClose {
    background: transparent;
    border: none;
    padding: 0;
}

QPushButton#primary {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 @ACCENT_HI@, stop:0.48 @ACCENT@, stop:1 @ACCENT_LO@);
    color: @ACCENT_INK@;
    border: 1px solid @ACCENT@;
    border-radius: 9px;
    font-size: 12px;
    font-weight: 700;
    height: 34px;
    padding: 0 22px;
}
QPushButton#primary:hover {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 #EBFFB5, stop:0.48 @ACCENT_HI@, stop:1 @ACCENT@);
    border-color: @ACCENT_HI@;
}
QPushButton#primary:pressed { background: @ACCENT_LO@; border-color: @ACCENT_LO@; }
QPushButton#primary:disabled {
    background: @SURFACE_2@;
    border-color: @BORDER@;
    color: @FAINT@;
}
QPushButton#primary:focus { border-color: #FFFFFF; }

/* --------------------------------------------------------------- editor */
QTextEdit#transcript {
    background: transparent;
    border: none;
    padding: 0;
    color: @TEXT@;
    selection-background-color: #3F5024;
    selection-color: #F5FFE4;
}

/* ------------------------------------------------------------ scrollbar */
QScrollBar:vertical {
    background: transparent;
    width: 10px;
    margin: 8px 2px 8px 0;
}
QScrollBar::handle:vertical {
    background: #2A3039;
    min-height: 38px;
    border-radius: 4px;
    margin: 0 3px;
}
QScrollBar::handle:vertical:hover { background: #3C4450; }
QScrollBar::handle:vertical:pressed { background: #4B5563; }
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
QMenu::item { padding: 7px 26px 7px 10px; border-radius: 6px; }
QMenu::item:selected { background: @SURFACE_4@; color: @TEXT@; }
QMenu::icon { padding-left: 8px; }
QMenu::separator { height: 1px; background: @BORDER@; margin: 5px 8px; }
QMenu::item:disabled { color: @FAINT@; }

QToolTip {
    background: @SURFACE_4@;
    color: @TEXT@;
    border: 1px solid @BORDER_HI@;
    border-radius: 6px;
    padding: 5px 9px;
    font-size: 11px;
}

QSizeGrip { background: transparent; width: 16px; height: 16px; }

/* ------------------------------------------------------------ focus rings */
QComboBox:focus { border-color: @ACCENT_LO@; }
QPushButton#ghost:focus { border-color: @ACCENT_LO@; color: @TEXT@; }
QPushButton#primary:focus { border-color: #FFFFFF; }
QLineEdit:focus { border-color: @ACCENT_LO@; }

/* ------------------------------------------------------------- hover acts */
QPushButton#hoverAction {
    background: rgba(26, 30, 37, 240);
    border: 1px solid @BORDER_2@;
    border-radius: 7px;
    color: @TEXT_DIM@;
    font-size: 10px;
    font-weight: 500;
    padding: 0;
}
QPushButton#hoverAction:hover {
    color: @TEXT@;
    border-color: @ACCENT_DIM@;
    background: #242A33;
}

/* ----------------------------------------------------------- jump latest */
QPushButton#jumpButton {
    background: rgba(29, 34, 42, 248);
    border: 1px solid @BORDER_2@;
    border-radius: 13px;
    color: @TEXT@;
    font-size: 11px;
    font-weight: 600;
    padding: 0 14px;
    height: 26px;
}
QPushButton#jumpButton:hover { border-color: @ACCENT_LO@; background: #262C35; }
QPushButton#jumpButton:pressed { background: @SURFACE_4@; }

/* ----------------------------------------------------------------- search */
QFrame#searchBar {
    background: @SURFACE_2@;
    border: 1px solid @BORDER_2@;
    border-radius: 11px;
}
QFrame#searchBar[focused="true"] { background: #171B21; border-color: @ACCENT_LO@; }
QLineEdit#searchEdit {
    background: transparent;
    border: none;
    color: @TEXT@;
    font-size: 12px;
    padding: 0 2px;
    selection-background-color: #3F5024;
    selection-color: #F5FFE4;
}
QLabel#searchCount { color: @MUTED@; font-size: 11px; font-weight: 500; }
QPushButton#searchButton {
    background: transparent;
    border: none;
    border-radius: 8px;
    color: @MUTED@;
    font-size: 13px;
    padding: 0;
}
QPushButton#searchButton:hover { background: @SURFACE_4@; color: @TEXT@; }
QPushButton#searchButton:pressed { background: @SURFACE_3@; }
QPushButton#searchButton:focus { background: @SURFACE_4@; color: @TEXT@; }

/* ----------------------------------------------------------------- banner */
QFrame#banner {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 #1E1810, stop:1 #16120D);
    border-top: 1px solid @WARN_BORDER@;
    border-bottom: 1px solid @WARN_BORDER@;
}
QLabel#bannerText { color: #ECD9BE; font-size: 12px; }
QProgressBar#bannerProgress {
    background: #2B2318;
    border: none;
    border-radius: 3px;
    height: 5px;
}
QProgressBar#bannerProgress::chunk { background: @ACCENT@; border-radius: 3px; }
QPushButton#bannerAction {
    background: rgba(255, 255, 255, 5);
    border: 1px solid #403526;
    border-radius: 7px;
    color: #F0DFC8;
    font-size: 11px;
    padding: 0 11px;
    height: 26px;
}
QPushButton#bannerAction:hover { background: #2C2319; border-color: #56462F; color: #FFF3E2; }
QPushButton#bannerClose {
    background: transparent;
    border: none;
    border-radius: 6px;
    color: #8A7660;
    font-size: 15px;
    padding: 0;
}
QPushButton#bannerClose:hover { background: #2C2319; color: #F0DFC8; }

/* ------------------------------------------------------------- mini window */
QFrame#miniShell {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 rgba(21, 24, 30, 246), stop:1 rgba(12, 14, 18, 242));
    border: 1px solid #363D49;
    border-radius: 15px;
}
QLabel#miniTitle { color: @MUTED@; font-size: 9px; font-weight: 700; }
QLabel#miniFinal { color: @TEXT@; font-size: 13px; }
QLabel#miniPartial { color: #AEB5C0; font-size: 12px; font-style: italic; }
QPushButton#miniClose {
    background: transparent;
    border: none;
    border-radius: 6px;
    color: @FAINT@;
    font-size: 15px;
    padding: 0;
}
QPushButton#miniClose:hover { background: @SURFACE_3@; color: @TEXT@; }

/* --------------------------------------------------------------- dialogs */
QDialog {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 #0D0F13, stop:1 @BG@);
}
QLabel#dialogTitle { color: @TEXT@; font-size: 18px; font-weight: 700; }
QLabel#dialogSubtitle { color: @MUTED@; font-size: 12px; }
QFrame#modelRow {
    background: @SURFACE@;
    border: 1px solid @BORDER@;
    border-radius: 11px;
}
QFrame#modelRow:hover { background: #12151A; border-color: @BORDER_2@; }
QLabel#modelName { color: @TEXT@; font-size: 13px; font-weight: 600; }
QLabel#modelMeta { color: @MUTED@; font-size: 11px; }
QLabel#badge {
    color: @ACCENT@;
    background: rgba(201, 242, 107, 20);
    border: 1px solid #36451E;
    border-radius: 5px;
    font-size: 9px;
    font-weight: 700;
    padding: 2px 6px;
}
QLabel#badgeReady {
    color: @ACCENT_HI@;
    background: rgba(201, 242, 107, 24);
    border: 1px solid #3D4E23;
    border-radius: 5px;
    font-size: 9px;
    font-weight: 700;
    padding: 2px 6px;
}
QPushButton#modelAction {
    background: rgba(255, 255, 255, 5);
    border: 1px solid @BORDER_2@;
    border-radius: 7px;
    color: @TEXT@;
    font-size: 11px;
    font-weight: 600;
    padding: 0 12px;
    height: 28px;
    min-width: 78px;
}
QPushButton#modelAction:hover { background: @SURFACE_4@; border-color: @BORDER_HI@; }
QPushButton#modelAction:pressed { background: @SURFACE_3@; }
QPushButton#modelAction:focus { border-color: @ACCENT_LO@; }
QPushButton#modelAction[busy="true"] {
    color: @WARN@;
    border-color: #4A3D29;
    background: #1A1610;
}
QPushButton#modelDelete {
    background: transparent;
    border: 1px solid transparent;
    border-radius: 7px;
    color: @MUTED@;
    font-size: 11px;
    font-weight: 500;
    padding: 0 10px;
    height: 28px;
}
QPushButton#modelDelete:hover {
    color: @DANGER@;
    background: @DANGER_BG@;
    border-color: @DANGER_BORDER@;
}
QPushButton#modelDelete:disabled { color: @FAINT@; }
QProgressBar#modelProgress {
    background: #22262E;
    border: none;
    border-radius: 3px;
}
QProgressBar#modelProgress::chunk {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 @ACCENT_LO@, stop:1 @ACCENT_HI@);
    border-radius: 3px;
}
QScrollArea#modelScroll { background: transparent; border: none; }
QScrollArea#modelScroll > QWidget > QWidget { background: transparent; }
QTextEdit#editArea {
    background: @SURFACE@;
    border: 1px solid @BORDER_2@;
    border-radius: 11px;
    color: @TEXT@;
    padding: 12px;
    font-size: 14px;
    selection-background-color: #3F5024;
    selection-color: #F5FFE4;
}
QTextEdit#editArea:focus { border-color: @ACCENT_LO@; background: #111419; }

QLabel#toast {
    background: #20252E;
    border: 1px solid #39414D;
    border-radius: 10px;
    color: #F2F4F7;
    font-size: 12px;
    font-weight: 500;
    padding: 8px 16px;
}

/* ------------------------------------------------------------- empty state */
QFrame#emptyBadge {
    background: qradialgradient(cx:0.5, cy:0.42, radius:0.62, fx:0.5, fy:0.42,
        stop:0 #1D2415, stop:0.6 #12160F, stop:1 #0C0E12);
    border: 1px solid @ACCENT_DIM@;
    border-radius: 37px;
}
QLabel#emptyTitle { color: #E8EBF0; font-size: 18px; font-weight: 600; }
QLabel#emptySub { color: @MUTED@; font-size: 12px; }
QLabel#keycap {
    color: @TEXT_DIM@;
    background: #14171D;
    border: 1px solid @BORDER_2@;
    border-bottom: 2px solid #232932;
    border-radius: 6px;
    font-size: 11px;
    font-weight: 600;
    padding: 3px 9px;
}
QLabel#keyPlus { color: @FAINT@; font-size: 11px; font-weight: 600; }
QLabel#keyHint { color: @FAINT@; font-size: 11px; }
"""


def stylesheet() -> str:
    tokens = {
        "BG": BG,
        "BG_TOP": BG_TOP,
        "SURFACE": SURFACE,
        "SURFACE_2": SURFACE_2,
        "SURFACE_3": SURFACE_3,
        "SURFACE_4": SURFACE_4,
        "BORDER": BORDER,
        "BORDER_2": BORDER_2,
        "BORDER_HI": BORDER_HI,
        "TEXT": TEXT,
        "TEXT_DIM": TEXT_DIM,
        "MUTED": MUTED,
        "FAINT": FAINT,
        "ACCENT": ACCENT,
        "ACCENT_HI": ACCENT_HI,
        "ACCENT_LO": ACCENT_LO,
        "ACCENT_INK": ACCENT_INK,
        "ACCENT_DIM": ACCENT_DIM,
        "DANGER": DANGER,
        "DANGER_BG": DANGER_BG,
        "DANGER_BORDER": DANGER_BORDER,
        "WARN": WARN,
        "WARN_BORDER": WARN_BORDER,
        "FONT_STACK": FONT_STACK,
        "RADIUS": str(RADIUS),
    }
    css = _QSS
    for key, value in tokens.items():
        css = css.replace(f"@{key}@", value)
    return css
