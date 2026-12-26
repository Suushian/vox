"""Application paths, defaults and persisted user settings."""

from __future__ import annotations

import json
import os
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

APP_NAME = "Vox"
APP_TITLE = "Vox — Live transcription"
VERSION = "1.0.0"
BUILD = ""

# Model choices surfaced in the UI. Bigger = more accurate, slower.
MODELS: list[tuple[str, str]] = [
    ("shenava-koochik", "Shenava Koochik"),
    ("tiny", "Tiny"),
    ("base", "Base"),
    ("small", "Small"),
    ("medium", "Medium"),
    ("large-v3-turbo", "Turbo"),
    ("large-v3", "Large v3"),
]
DEFAULT_MODEL = "small"

# Groups shown as sections in the model menu.
MODEL_GROUPS: list[tuple[str, str]] = [
    ("shenava", "Shenava, Persian only"),
    ("whisper", "Whisper, multilingual"),
]
MODEL_GROUP = {
    "shenava-koochik": "shenava",
}

# Spoken language. "auto" leaves detection to Whisper.
LANGUAGES: list[tuple[str, str, str]] = [
    ("auto", "Auto", "Detect the spoken language automatically"),
    ("en", "English", "English"),
    ("fa", "فارسی", "Persian"),
    ("ar", "العربية", "Arabic"),
    ("es", "Español", "Spanish"),
    ("fr", "Français", "French"),
    ("de", "Deutsch", "German"),
    ("it", "Italiano", "Italian"),
    ("pt", "Português", "Portuguese"),
    ("ru", "Русский", "Russian"),
    ("tr", "Türkçe", "Turkish"),
    ("hi", "हिन्दी", "Hindi"),
    ("zh", "中文", "Chinese"),
    ("ja", "日本語", "Japanese"),
    ("ko", "한국어", "Korean"),
    ("he", "עברית", "Hebrew"),
    ("ur", "اردو", "Urdu"),
]


def app_dir() -> Path:
    """Per-user writable directory (config, cached models, exports)."""
    if sys.platform == "win32":
        base = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
    elif sys.platform == "darwin":
        base = str(Path.home() / "Library" / "Application Support")
    else:
        base = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    path = Path(base) / APP_NAME
    path.mkdir(parents=True, exist_ok=True)
    return path


def models_dir() -> Path:
    path = app_dir() / "models"
    path.mkdir(parents=True, exist_ok=True)
    return path


def asset_path(*parts: str) -> Path:
    """Resolve a bundled asset both in development and in a frozen build."""
    base = getattr(sys, "_MEIPASS", None)
    root = Path(base) if base else Path(__file__).resolve().parent.parent
    return root.joinpath("assets", *parts)


@dataclass
class Settings:
    model: str = DEFAULT_MODEL
    language: str = "auto"          # "auto" or a Whisper language code
    device_id: str | None = None    # loopback speaker id
    timestamps: bool = False
    font_size: int = 17
    auto_scroll: bool = True
    silence_ms: int = 600           # pause that closes a segment
    max_segment_s: float = 18.0     # hard cut for continuous speech

    window_x: int = -1
    window_y: int = -1
    window_w: int = 1000
    window_h: int = 720
    maximized: bool = False
    always_on_top: bool = False
    mini_overlay: bool = False
    reduced_motion: bool = False
    theme: str = "system"           # "system", "light" or "dark"

    # ---------------------------------------------------------------- storage
    @classmethod
    def _path(cls) -> Path:
        return app_dir() / "settings.json"

    @classmethod
    def load(cls) -> "Settings":
        try:
            raw = json.loads(cls._path().read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return cls()
        known = {f for f in cls.__dataclass_fields__}
        return cls(**{k: v for k, v in raw.items() if k in known})

    def save(self) -> None:
        try:
            self._path().write_text(
                json.dumps(asdict(self), indent=2), encoding="utf-8"
            )
        except OSError:
            pass