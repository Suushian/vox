"""Windows system-audio capture (WASAPI loopback) with 16 kHz resampling."""

from __future__ import annotations

import threading
from dataclasses import dataclass
from typing import Callable, List

import numpy as np

TARGET_SR = 16_000
CAPTURE_SR = 48_000
BLOCK_FRAMES = 2400  # 50 ms at 48 kHz

try:  # high quality, fast polyphase resampler
    import soxr as _soxr
except Exception:  # pragma: no cover - optional on dev machines
    _soxr = None


@dataclass(frozen=True)
class Device:
    """A speaker whose output can be captured as a loopback stream."""

    id: str
    name: str


def _pretty(name: str) -> str:
    for suffix in (" [Loopback]", " (Loopback)", "[Loopback]"):
        name = name.replace(suffix, "")
    return " ".join(name.split())


def list_devices() -> List[Device]:
    """Enumerate output devices that expose a loopback endpoint."""
    try:
        import soundcard as sc
    except Exception:
        return []

    devices: list[Device] = []
    seen: set[str] = set()
    try:
        speakers = list(sc.all_speakers())
    except Exception:
        speakers = []

    for speaker in speakers:
        name = str(getattr(speaker, "name", "")).strip()
        if not name or name in seen:
            continue
        seen.add(name)
        devices.append(Device(id=name, name=_pretty(name)))

    if not devices:
        try:
            speaker = sc.default_speaker()
            if speaker is not None:
                name = str(speaker.name)
                devices.append(Device(id=name, name=_pretty(name)))
        except Exception:
            pass

    return devices


class _StreamResampler:
    """Stateful resampler so block boundaries never produce clicks."""

    def __init__(self, src: int, dst: int) -> None:
        self._src = src
        self._dst = dst
        self._stream = None
        if _soxr is not None:
            self._stream = _soxr.ResampleStream(
                src, dst, 1, dtype="float32", quality="HQ"
            )

    def process(self, block: np.ndarray) -> np.ndarray:
        if self._stream is not None:
            out = self._stream.resample_chunk(block)
            return out if out.flags.c_contiguous else np.ascontiguousarray(out)
        return _resample(block, self._src, self._dst)


def _resample(samples: np.ndarray, src: int, dst: int) -> np.ndarray:
    if src == dst or samples.size == 0:
        return samples.astype(np.float32, copy=False)
    if _soxr is not None:
        return np.ascontiguousarray(_soxr.resample(samples, src, dst, quality="HQ"))
    # Linear fallback — only used when libsoxr is unavailable.
    count = int(round(len(samples) * dst / src))
    xp = np.linspace(0.0, 1.0, len(samples), endpoint=False)
    xq = np.linspace(0.0, 1.0, count, endpoint=False)
    return np.interp(xq, xp, samples).astype(np.float32)


class LoopbackCapture(threading.Thread):
    """Streams the default (or selected) speaker output as 16 kHz mono float32."""

    def __init__(
        self,
        device_id: str,
        on_audio: Callable[[np.ndarray], None],
        on_level: Callable[[float], None],
        on_error: Callable[[str], None],
    ) -> None:
        super().__init__(daemon=True, name="vox-capture")
        self.device_id = device_id
        self._on_audio = on_audio
        self._on_level = on_level
        self._on_error = on_error
        # NB: do not name this ``_stop`` — that would shadow Thread._stop(),
        # which threading relies on internally and join() calls.
        self._stop_event = threading.Event()

    def stop(self) -> None:
        self._stop_event.set()

    @property
    def stopped(self) -> bool:
        return self._stop_event.is_set()

    def run(self) -> None:  # noqa: C901 - single linear capture loop
        try:
            import soundcard as sc
        except Exception as exc:  # pragma: no cover
            self._on_error(f"Audio backend unavailable — {exc}")
            return

        try:
            microphone = sc.get_microphone(id=self.device_id, include_loopback=True)
        except Exception as exc:
            self._on_error(f"Could not open “{self.device_id}” — {exc}")
            return

        try:
            resampler = _StreamResampler(CAPTURE_SR, TARGET_SR)
            with microphone.recorder(
                samplerate=CAPTURE_SR, channels=2, blocksize=BLOCK_FRAMES
            ) as recorder:
                while not self._stop_event.is_set():
                    block = recorder.record(numframes=BLOCK_FRAMES)
                    if block is None or len(block) == 0:
                        continue
                    data = np.asarray(block, dtype=np.float32)
                    if data.ndim > 1:
                        mono = data.mean(axis=1, dtype=np.float32)
                    else:
                        mono = data
                    mono = np.ascontiguousarray(mono, dtype=np.float32).reshape(-1)
                    if mono.size == 0:
                        continue
                    mono -= mono.mean(dtype=np.float32)  # remove DC offset

                    rms = float(np.sqrt(np.mean(np.square(mono), dtype=np.float32)))
                    try:
                        self._on_level(min(1.0, rms))
                    except Exception:
                        pass

                    self._on_audio(resampler.process(mono))
        except Exception as exc:  # device removed, session locked, etc.
            if not self._stop_event.is_set():
                self._on_error(f"Capture stopped — {exc}")