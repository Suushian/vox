"""Telegram's TinyASR speech engine: the native bridge plus one loaded pack.

tinyasr (https://github.com/dkaraush/tinyasr) is a compact quantized speech
recognizer: ~30-38 MB INT4 language packs, fast on CPU, with punctuation,
capitalization and Silero VAD built in.  Vox talks to it through
``native/tinyasr_bridge`` (a small Rust cdylib exposing a flat C API); the
worker in ``app/engine.py`` drives this module from its own thread.

Only one thread touches a ``TinyASR`` instance.  Model files live in
``models/tinyasr`` (see ``app/models.py``): the unpacked ``<pack>.tzf``,
``silero_vad.onnx``, ``tinypar.tpar`` and ``tinylid.bin``.
"""

from __future__ import annotations

import ctypes
import os
import sys
from functools import lru_cache
from pathlib import Path

import numpy as np

from app import config
from app.log import log

ERROR_LEN = 512
_LIB_NAMES = ("vox_tinyasr.dll", "libvox_tinyasr.so", "libvox_tinyasr.dylib")


class TinyASRUnavailable(RuntimeError):
    """The native TinyASR bridge is missing from this build."""


@lru_cache(maxsize=1)
def _library() -> ctypes.CDLL:
    """Load the native bridge once: bundled, or from a local cargo build."""
    candidates: list[Path] = []
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        candidates += [Path(meipass) / "tinyasr" / name for name in _LIB_NAMES]
    root = Path(__file__).resolve().parent.parent
    candidates += [
        root / "native" / "tinyasr_bridge" / "target" / "release" / name
        for name in _LIB_NAMES
    ]
    exe_dir = Path(sys.executable).resolve().parent
    candidates += [exe_dir / name for name in _LIB_NAMES]
    candidates += [exe_dir / "_internal" / "tinyasr" / name for name in _LIB_NAMES]
    for path in candidates:
        if not path.exists():
            continue
        try:
            lib = ctypes.CDLL(str(path))
        except OSError as exc:
            raise TinyASRUnavailable(f"Could not load {path.name}: {exc}") from exc
        _declare(lib)
        log(f"TinyASR bridge loaded: {path}")
        return lib
    raise TinyASRUnavailable(
        "The TinyASR engine is not available in this build (missing vox_tinyasr)."
    )


def _declare(lib: ctypes.CDLL) -> None:
    c = ctypes
    pointer = c.POINTER(c.c_float)
    lib.vox_tinyasr_version.restype = c.c_uint32
    lib.vox_tinyasr_version.argtypes = []
    lib.vox_tinyasr_string_free.restype = None
    lib.vox_tinyasr_string_free.argtypes = [c.c_void_p]
    lib.vox_tinyasr_models_load.restype = c.c_void_p
    lib.vox_tinyasr_models_load.argtypes = [
        c.c_char_p, c.c_char_p, c.c_char_p, c.c_uint32, c.c_char_p, c.c_size_t,
    ]
    lib.vox_tinyasr_models_free.restype = None
    lib.vox_tinyasr_models_free.argtypes = [c.c_void_p]
    lib.vox_tinyasr_models_chunk_ms.restype = c.c_uint32
    lib.vox_tinyasr_models_chunk_ms.argtypes = [c.c_void_p]
    lib.vox_tinyasr_models_langs.restype = c.c_void_p
    lib.vox_tinyasr_models_langs.argtypes = [c.c_void_p]
    lib.vox_tinyasr_transcribe.restype = c.c_void_p
    lib.vox_tinyasr_transcribe.argtypes = [
        c.c_void_p, c.c_char_p, pointer, c.c_size_t, c.c_uint32, c.c_char_p, c.c_size_t,
    ]
    lib.vox_tinyasr_lid_load.restype = c.c_void_p
    lib.vox_tinyasr_lid_load.argtypes = [
        c.c_char_p, c.c_char_p, c.c_uint32, c.c_char_p, c.c_size_t,
    ]
    lib.vox_tinyasr_lid_free.restype = None
    lib.vox_tinyasr_lid_free.argtypes = [c.c_void_p]
    lib.vox_tinyasr_lid_detect.restype = c.c_int
    lib.vox_tinyasr_lid_detect.argtypes = [
        c.c_void_p, pointer, c.c_size_t, c.c_char_p, c.c_char_p, c.c_size_t, pointer,
    ]


def _err_text(err) -> str:
    return err.value.decode("utf-8", "replace").strip()


def default_threads() -> int:
    """Worker threads tinyasr may use for its big matrix steps."""
    return max(1, min(4, (os.cpu_count() or 2) // 2))


def language_in_pack(language: str, langs: list[str]) -> bool:
    """True when ``language`` (e.g. "zh" or "uz-Cyrl") is one the pack knows."""
    code = (language or "").strip().lower()
    if not code:
        return False
    base = code.split("-")[0]
    for candidate in langs:
        other = candidate.lower()
        if other == code or other.split("-")[0] == base:
            return True
    return False


class TinyASR:
    """One loaded TinyASR pack, ready to transcribe 16 kHz mono float audio."""

    def __init__(
        self,
        folder: str | Path,
        language: str | None = None,
        threads: int | None = None,
    ) -> None:
        self._lib = _library()
        self.folder = Path(folder)
        self.pack = config.tinyasr_pack(language)
        self._threads = max(1, int(threads or default_threads()))
        self._handle: int | None = None
        self._lid: int | None = None
        self._lid_ready = False
        self.langs: list[str] = []
        self._load(language)

    # ------------------------------------------------------------------ load
    def _load(self, language: str | None) -> None:
        asr = self.folder / f"{self.pack}.tzf"
        vad = self.folder / "silero_vad.onnx"
        para = self.folder / "tinypar.tpar"
        for path in (asr, vad):
            if not path.exists():
                raise RuntimeError(f"TinyASR model file is missing: {path.name}")
        err = ctypes.create_string_buffer(ERROR_LEN)
        handle = self._lib.vox_tinyasr_models_load(
            str(asr).encode("utf-8"),
            str(vad).encode("utf-8"),
            str(para).encode("utf-8") if para.exists() else None,
            self._threads,
            err,
            ERROR_LEN,
        )
        if not handle:
            raise RuntimeError(_err_text(err) or "TinyASR model could not be loaded")
        self._handle = handle
        self.langs = self._read_langs()

        requested = (language or "").strip()
        if requested and requested.lower() != "auto":
            if not language_in_pack(requested, self.langs):
                known = ", ".join(self.langs) or "none"
                self.close()
                raise RuntimeError(
                    f"TinyASR pack '{self.pack}' does not speak '{requested}' "
                    f"(it has: {known})"
                )

    def _read_langs(self) -> list[str]:
        raw = self._lib.vox_tinyasr_models_langs(self._handle)
        if not raw:
            return []
        try:
            text = ctypes.string_at(raw).decode("utf-8", "replace")
        finally:
            self._lib.vox_tinyasr_string_free(raw)
        return [code.strip() for code in text.split(",") if code.strip()]

    @property
    def chunk_ms(self) -> int:
        if not self._handle:
            return 0
        return int(self._lib.vox_tinyasr_models_chunk_ms(self._handle))

    def close(self) -> None:
        if self._lid:
            self._lib.vox_tinyasr_lid_free(self._lid)
            self._lid = None
        self._lid_ready = False
        if self._handle:
            self._lib.vox_tinyasr_models_free(self._handle)
            self._handle = None

    # ----------------------------------------------------------- recognition
    def transcribe(self, audio: np.ndarray, language: str, beam: int = 4) -> str:
        """Full-context transcription of one finished piece of audio."""
        if not self._handle:
            return ""
        samples = np.ascontiguousarray(audio, dtype=np.float32)
        if samples.size == 0:
            return ""
        err = ctypes.create_string_buffer(ERROR_LEN)
        pointer = self._lib.vox_tinyasr_transcribe(
            self._handle,
            language.encode("utf-8"),
            samples.ctypes.data_as(ctypes.POINTER(ctypes.c_float)),
            samples.size,
            max(1, int(beam)),
            err,
            ERROR_LEN,
        )
        if not pointer:
            raise RuntimeError(_err_text(err) or "TinyASR transcription failed")
        try:
            return ctypes.string_at(pointer).decode("utf-8", "replace")
        finally:
            self._lib.vox_tinyasr_string_free(pointer)

    # -------------------------------------------------------- language guess
    def detect_language(
        self, audio: np.ndarray, candidates: list[str] | None = None
    ) -> tuple[str, float] | None:
        """Spoken language of ``audio`` among the pack's languages (tinylid)."""
        handle = self._ensure_lid()
        if not handle:
            return None
        samples = np.ascontiguousarray(audio, dtype=np.float32)
        if samples.size == 0:
            return None
        codes = [code for code in (candidates or self.langs) if code]
        if not codes:
            return None
        out = ctypes.create_string_buffer(32)
        probability = ctypes.c_float(0.0)
        found = self._lib.vox_tinyasr_lid_detect(
            handle,
            samples.ctypes.data_as(ctypes.POINTER(ctypes.c_float)),
            samples.size,
            ",".join(codes).encode("utf-8"),
            out,
            32,
            ctypes.byref(probability),
        )
        if not found:
            return None
        return out.value.decode("utf-8", "replace"), float(probability.value)

    def _ensure_lid(self) -> int | None:
        if not self._lid_ready:
            self._lid_ready = True
            path = self.folder / "tinylid.bin"
            if path.exists():
                vad = self.folder / "silero_vad.onnx"
                err = ctypes.create_string_buffer(ERROR_LEN)
                handle = self._lib.vox_tinyasr_lid_load(
                    str(path).encode("utf-8"),
                    str(vad).encode("utf-8") if vad.exists() else None,
                    self._threads,
                    err,
                    ERROR_LEN,
                )
                if handle:
                    self._lid = handle
                else:
                    log(f"TinyASR language detection unavailable: {_err_text(err)}")
        return self._lid
