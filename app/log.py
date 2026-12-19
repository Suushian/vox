"""Minimal file logging, so windowed builds leave a trace when something fails."""

from __future__ import annotations

import traceback
from datetime import datetime
from pathlib import Path

from app.config import app_dir

MAX_BYTES = 512 * 1024


def log_path() -> Path:
    return app_dir() / "vox.log"


def log(message: str, exc: BaseException | None = None) -> None:
    """Append a timestamped line (and optional traceback) to the log file."""
    try:
        path = log_path()
        if path.exists() and path.stat().st_size > MAX_BYTES:
            path.write_text("", encoding="utf-8")
        with path.open("a", encoding="utf-8") as handle:
            handle.write(f"[{datetime.now():%Y-%m-%d %H:%M:%S}] {message}\n")
            if exc is not None:
                handle.write("".join(traceback.format_exception(exc)))
            handle.write("\n")
    except Exception:
        # Logging must never take the app down.
        pass


def install_excepthook() -> None:
    import sys

    def _hook(exc_type, exc_value, exc_tb):
        log(f"Unhandled exception: {exc_type.__name__}", exc_value)
        sys.__excepthook__(exc_type, exc_value, exc_tb)

    sys.excepthook = _hook