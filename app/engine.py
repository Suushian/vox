"""Streaming transcription: voice segmentation + faster-whisper decoding."""

from __future__ import annotations

import collections
import math
from pathlib import Path
import os
import re
import threading
from dataclasses import dataclass
from typing import Callable, Deque

import numpy as np

from app.config import models_dir
from app.log import log

SR = 16_000
FRAME = 480  # 30 ms

EventCallback = Callable[[str, int, str, float], None]
StatusCallback = Callable[[str, str], None]


# --------------------------------------------------------------------- helpers
_ANNOTATION = re.compile(
    r"^[\[\(](?:music|applause|laughter|silence|inaudible|sound effects)[\]\)]\s*",
    re.IGNORECASE,
)
_PERSIAN_MAP = str.maketrans(
    {
        "\u064A": "\u06CC",  # Arabic yeh -> Persian yeh
        "\u0649": "\u06CC",  # alef maksura -> Persian yeh
        "\u0643": "\u06A9",  # Arabic kaf -> Persian keheh
        "\u0660": "\u06F0",
        "\u0661": "\u06F1",
        "\u0662": "\u06F2",
        "\u0663": "\u06F3",
        "\u0664": "\u06F4",
        "\u0665": "\u06F5",
        "\u0666": "\u06F6",
        "\u0667": "\u06F7",
        "\u0668": "\u06F8",
        "\u0669": "\u06F9",
    }
)

_HALLUCINATIONS = {
    "thank you",
    "thanks for watching",
    "thank you for watching",
    "thank you so much",
    "please subscribe",
    "subscribe to my channel",
    "see you next time",
    "bye bye",
    "you",
}


def _clean(text: str) -> str:
    text = _ANNOTATION.sub("", text.strip())
    text = re.sub(r"\s+", " ", text).strip(" -–—")
    if text and text[0].islower():
        text = text[0].upper() + text[1:]
    return text


def _normalize_persian(text: str) -> str:
    """Normalise Arabic-script variants to standard Persian orthography."""
    text = text.translate(_PERSIAN_MAP)
    text = text.replace("\u0640", "")          # tatweel
    text = text.replace("\u200e", "").replace("\u200f", "")  # LRM / RLM
    text = text.replace("?", "؟").replace(";", "؛")
    text = re.sub(r"(?<=[\u0600-\u06FF])\s*,\s*", "، ", text)
    text = re.sub(r"\s+([.،؛؟!])", r"\1", text)
    # Join the common verbal prefixes that ASR often splits with a space.
    text = re.sub(r"(?<![\w\u200c])(نمی|می)\s+(?=[آ-ی])", "\\1\u200c", text)
    text = re.sub(r"([،؛])(?=\S)", r"\1 ", text)
    text = re.sub(r"[ \t]+", " ", text)
    return text.strip()


def _collapse_repeats(text: str) -> str:
    """Trim decoder loops such as “thank you thank you thank you”."""
    words = text.split()
    if len(words) < 8:
        return text
    for n in range(1, 6):
        if len(words) < n * 4:
            continue
        tail = words[-n:]
        index = len(words)
        repeats = 0
        while index - n >= 0 and words[index - n : index] == tail:
            repeats += 1
            index -= n
        if repeats >= 3:
            head = words[:index]
            return " ".join(head + tail).strip()
    return text


@dataclass
class Job:
    kind: str            # "partial" | "final"
    seg_id: int
    audio: np.ndarray
    start: float
    prompt: str


# ---------------------------------------------------------------------- engine
class Engine(threading.Thread):
    """Owns the Whisper model and decodes segments off the UI thread."""

    def __init__(
        self,
        model_name: str,
        language: str,
        on_event: EventCallback,
        on_status: StatusCallback,
        backend: str = "whisper",
    ) -> None:
        super().__init__(daemon=True, name="vox-engine")
        self._model_name = model_name
        self._language = language
        self._on_event = on_event
        self._on_status = on_status
        self.backend = backend

        self._cv = threading.Condition()
        self._finals: Deque[Job] = collections.deque()
        self._partial: Job | None = None
        self._stopping = False
        self._finishing = False
        self._detected_language: str | None = None
        self._last_partial: tuple[int, str] | None = None

        self._model = None
        self.device = "cpu"

    # ------------------------------------------------------------------ model
    def _load(self):
        if self.backend == "shenava":
            return self._load_shenava()
        if self.backend == "tinyasr":
            return self._load_tinyasr()

        from faster_whisper import WhisperModel

        os.environ.setdefault("HF_HUB_DISABLE_PROGRESS_BARS", "1")
        os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
        os.environ.setdefault("KMP_WARNINGS", "0")

        cached = Path(self._model_name).is_dir() or any(
            models_dir().glob(f"models--*faster-whisper-{self._model_name}*")
        )
        if not cached:
            self._on_status("loading", "Downloading model — first run only")

        cuda = False
        try:
            import ctranslate2

            cuda = ctranslate2.get_cuda_device_count() > 0
        except Exception:
            cuda = False

        attempts = [("cuda", "float16")] if cuda else []
        attempts.append(("cpu", "int8"))

        last_error: Exception | None = None
        for device, compute in attempts:
            try:
                model = WhisperModel(
                    self._model_name,
                    device=device,
                    compute_type=compute,
                    download_root=str(models_dir()),
                    cpu_threads=max(2, min(8, (os.cpu_count() or 4) // 2)),
                    num_workers=1,
                )
                self.device = device
                return model
            except Exception as exc:  # fall back from GPU to CPU
                last_error = exc
                if device == "cuda":
                    self._on_status("loading", "GPU unavailable — switching to CPU")
                continue
        raise RuntimeError(str(last_error) if last_error else "Model could not be loaded")

    def _load_tinyasr(self):
        from app.tinyasr import TinyASR

        self.device = "cpu"
        return TinyASR(self._model_name, self._language)

    def _load_shenava(self):
        import sherpa_onnx

        folder = Path(self._model_name)
        model_path = folder / "model.onnx"
        tokens_path = folder / "tokens.txt"
        if not model_path.exists() or not tokens_path.exists():
            raise RuntimeError("Shenava model files are missing")
        self.device = "cpu"
        return sherpa_onnx.OfflineRecognizer.from_nemo_ctc(
            model=str(model_path),
            tokens=str(tokens_path),
            num_threads=max(1, min(4, (os.cpu_count() or 2) // 2)),
            decoding_method="greedy_search",
        )

    # ------------------------------------------------------------------- loop
    def run(self) -> None:
        try:
            self._on_status("loading", "Preparing model")
            self._model = self._load()
        except Exception as exc:
            self._on_status("error", _short_error(exc))
            return

        self._on_status("ready", "")

        try:
            while True:
                job = self._next_job()
                if job is None:
                    return
                try:
                    text = self._transcribe(job)
                except Exception as exc:
                    log("Speech decoding failed", exc)
                    self._on_status("error", _short_error(exc))
                    return
                if self._stopping:
                    return
                if not text:
                    continue
                if job.kind == "partial":
                    # Skip unchanged previews so the UI thread is not woken up
                    # (and relaid out) when the decoder returns the same words.
                    if self._last_partial == (job.seg_id, text):
                        continue
                    self._last_partial = (job.seg_id, text)
                self._on_event(job.kind, job.seg_id, text, job.start)
        finally:
            if self.backend == "tinyasr" and self._model is not None:
                self._model.close()

    def _next_job(self) -> Job | None:
        with self._cv:
            while not self._stopping and not self._finishing and not self._finals and self._partial is None:
                self._cv.wait()
            if self._stopping:
                return None
            if self._finals:
                job = self._finals.popleft()
                if self._partial is not None and self._partial.seg_id <= job.seg_id:
                    self._partial = None
                return job
            if self._finishing:
                return None
            job, self._partial = self._partial, None
            return job

    # --------------------------------------------------------------- decoding
    def _transcribe(self, job: Job) -> str:
        if job.audio.size < int(SR * 0.15):
            return ""

        if self.backend == "shenava":
            stream = self._model.create_stream()
            stream.accept_waveform(
                SR, np.ascontiguousarray(job.audio, dtype=np.float32)
            )
            self._model.decode_stream(stream)
            text = _normalize_persian(_clean(getattr(stream.result, "text", "") or ""))
            return text

        if self.backend == "tinyasr":
            return self._transcribe_tinyasr(job)

        final = job.kind == "final"
        language = None if self._language in (None, "", "auto") else self._language
        if language is None and self._detected_language:
            language = self._detected_language

        prompt = (job.prompt or "").strip()
        if prompt:
            prompt = prompt[-220:]

        segments, info = self._model.transcribe(
            job.audio,
            language=language,
            beam_size=5 if final else 1,
            best_of=5 if final else 1,
            temperature=0.0,
            condition_on_previous_text=False,
            without_timestamps=True,
            vad_filter=False,
            initial_prompt=prompt or None,
            log_prob_threshold=-1.2,
            no_speech_threshold=0.6,
        )

        parts: list[str] = []
        probs: list[float] = []
        no_speech: list[float] = []
        for seg in segments:
            chunk = seg.text.strip()
            if chunk:
                parts.append(chunk)
                probs.append(float(seg.avg_logprob))
                no_speech.append(float(seg.no_speech_prob))

        if not parts:
            return ""

        text = _clean(" ".join(parts))
        effective_language = language or getattr(info, "language", None)
        if effective_language == "fa":
            text = _normalize_persian(text)
        text = _collapse_repeats(text)
        if not text:
            return ""

        duration = job.audio.size / SR
        confident = sum(probs) / len(probs) > -0.75
        speechy = max(no_speech) < 0.75
        if duration < 1.3 and not confident and not speechy:
            return ""
        if duration < 3.0 and text.lower().strip(" .!?") in _HALLUCINATIONS:
            return ""

        if (
            self._language in (None, "", "auto")
            and self._detected_language is None
            and final
            and getattr(info, "language_probability", 0.0) > 0.6
        ):
            self._detected_language = info.language

        return text

    # ------------------------------------------------------------- tinyasr
    def _transcribe_tinyasr(self, job: Job) -> str:
        """One TinyASR full-context pass over the segment.

        The model already adds punctuation and capitalization, and its own VAD
        ignores silence, so Whisper's hallucination filters do not apply.  A
        pack speaks fixed languages: with Auto, tinylid picks among them from
        the audio and the choice sticks once it is confident.
        """
        final = job.kind == "final"
        language = None if self._language in (None, "", "auto") else self._language
        if language is None:
            language = self._detected_language
        if language is None:
            if job.audio.size < int(SR * 0.5):
                return ""
            guess = self._model.detect_language(job.audio)
            if guess is None:
                return ""
            language, probability = guess
            if probability >= 0.6:
                self._detected_language = language

        text = self._model.transcribe(job.audio, language, beam=4 if final else 1)
        if not text.strip():
            return ""
        text = _clean(text)
        if language.split("-")[0].lower() == "fa":
            text = _normalize_persian(text)
        return text

    # ------------------------------------------------------------------- api
    def submit_partial(self, seg_id: int, audio: np.ndarray, start: float, prompt: str) -> None:
        with self._cv:
            if self._stopping or self._finishing or self._finals:
                return
            self._partial = Job("partial", seg_id, audio, start, prompt)
            self._cv.notify()

    def submit_final(self, seg_id: int, audio: np.ndarray, start: float, prompt: str) -> None:
        with self._cv:
            if self._stopping or self._finishing:
                return
            self._finals.append(Job("final", seg_id, audio, start, prompt))
            if self._partial is not None and self._partial.seg_id <= seg_id:
                self._partial = None
            self._cv.notify()

    def finish(self) -> None:
        """Drain all final jobs before exiting."""
        with self._cv:
            self._finishing = True
            self._partial = None
            self._cv.notify_all()

    def stop(self) -> None:
        with self._cv:
            self._stopping = True
            self._finals.clear()
            self._partial = None
            self._cv.notify_all()


def _short_error(exc: Exception) -> str:
    message = str(exc).strip().splitlines()[0] if str(exc).strip() else exc.__class__.__name__
    return message[:160]


# -------------------------------------------------------------------- segmenter
class Segmenter:
    """Energy-based VAD that groups audio into utterance-sized chunks."""

    def __init__(
        self,
        engine: Engine,
        silence_s: float = 0.6,
        max_s: float = 18.0,
        preroll_s: float = 0.3,
        tail_s: float = 0.2,
    ) -> None:
        self._engine = engine
        self.silence_s = silence_s
        self.max_s = max_s
        self.tail_s = tail_s

        self._carry = np.zeros(0, dtype=np.float32)
        self._buf: list[np.ndarray] = []
        self._voice_end = 0
        self._preroll: Deque[np.ndarray] = collections.deque(
            maxlen=max(1, int(preroll_s / (FRAME / SR)))
        )

        self._active = False
        self._seg_id = 0
        self._voiced = 0.0
        self._silence = 0.0
        self._next_partial = 1.0
        self._seg_start = 0.0
        self._pos = 0.0
        self._noise_db = -62.0
        self._prompt = ""

    def set_prompt(self, text: str) -> None:
        self._prompt = text.strip()[-220:]

    def flush(self) -> None:
        """Finalize the current utterance after capture has stopped."""
        if self._carry.size:
            frame = np.pad(self._carry, (0, FRAME - self._carry.size))
            self._carry = np.zeros(0, dtype=np.float32)
            self._process(frame)
        if self._active:
            self._finalize()

    def feed(self, samples: np.ndarray) -> None:
        if samples.size == 0:
            return
        data = np.concatenate((self._carry, samples)) if self._carry.size else samples
        frames = len(data) // FRAME
        for i in range(frames):
            self._process(data[i * FRAME : (i + 1) * FRAME])
        self._carry = np.array(data[frames * FRAME :], dtype=np.float32)

    # ------------------------------------------------------------------ frame
    def _process(self, frame: np.ndarray) -> None:
        self._pos += FRAME / SR
        flat = frame.reshape(-1)
        rms = math.sqrt(float(np.dot(flat, flat)) / flat.size)
        db = 20.0 * math.log10(rms + 1e-10)

        # Track the noise floor slowly, only while it is quiet.
        if db < self._noise_db + 4.0:
            self._noise_db = self._noise_db * 0.995 + db * 0.005
        self._noise_db = min(-32.0, max(-72.0, self._noise_db))

        threshold = max(self._noise_db + 9.0, -50.0)
        voiced = db > threshold

        if not self._active:
            if not voiced:
                self._preroll.append(frame.copy())
                return
            self._active = True
            self._seg_id += 1
            self._voiced = 0.0
            self._silence = 0.0
            # Keep a little audio from before the trigger so the first
            # phoneme is never clipped.
            self._buf = list(self._preroll)
            self._voice_end = 0
            self._seg_start = self._pos - len(self._buf) * FRAME / SR
            self._next_partial = 1.0
            self._preroll.clear()

        if voiced:
            self._silence = 0.0
            self._voiced += FRAME / SR
            self._buf.append(frame.copy())
            self._voice_end = len(self._buf)
        else:
            self._silence += FRAME / SR
            self._buf.append(frame.copy())

        if self._active and self._voiced >= self.max_s:
            self._finalize()
            return

        if self._silence >= self.silence_s:
            self._finalize()
            return

        if (
            self._voiced >= 1.0
            and self._voiced >= self._next_partial
            and self._silence < 0.3
        ):
            # Each preview decodes the whole utterance so far, so a fixed 0.9 s
            # cadence gets quadratically more expensive as the sentence grows.
            # Spread previews out with the segment length: the first few still
            # arrive every ~0.9 s, while an 18 s utterance issues ~8 decodes
            # instead of ~19. The final decode is untouched, so accuracy and
            # committed text are identical; only redundant preview work drops.
            spacing = max(0.9, min(3.0, self._voiced * 0.35))
            self._next_partial = self._voiced + spacing
            self._engine.submit_partial(
                self._seg_id,
                np.concatenate(self._buf),
                self._seg_start,
                self._prompt,
            )

    # ----------------------------------------------------------------- state
    def _finalize(self) -> None:
        audio = np.concatenate(self._buf) if self._buf else np.zeros(0, dtype=np.float32)
        if self._voiced >= 0.35 and self._voice_end > 0:
            audio = audio[: self._voice_end * FRAME + int(self.tail_s * SR)]
            self._engine.submit_final(
                self._seg_id, audio, self._seg_start, self._prompt
            )
        self._reset()

    def _reset(self) -> None:
        self._active = False
        self._buf = []
        self._voice_end = 0
        self._voiced = 0.0
        self._silence = 0.0
