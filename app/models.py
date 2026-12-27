"""Model storage and a resumable Hugging Face downloader.

Vox keeps each model in its own folder under %APPDATA%/Vox/models so it can be
listed, resumed, or deleted without touching the HF cache internals.  TinyASR
stores the unpacked language pack and its shared companion files (Silero VAD,
tinypar, tinylid) together in ``models/tinyasr``.
"""

from __future__ import annotations

import gzip
import re
import shutil
import time
from pathlib import Path
from typing import Callable

from app import config
from app.config import MODELS, models_dir

REPOS = {
    "shenava-koochik": "Reza2kn/Shenava-Koochik-v1.0-sherpa-onnx",
    "tinyasr": config.TINYASR_REPO,
    "tiny": "Systran/faster-whisper-tiny",
    "base": "Systran/faster-whisper-base",
    "small": "Systran/faster-whisper-small",
    "medium": "Systran/faster-whisper-medium",
    "large-v3-turbo": "mobiuslabsgmbh/faster-whisper-large-v3-turbo",
    "large-v3": "Systran/faster-whisper-large-v3",
}

# Approximate download size in bytes (used for the progress denominator).
SIZES = {
    "shenava-koochik": 460_000_000,
    "tinyasr": config.tinyasr_size(),
    "tiny": 78_200_000,
    "base": 147_900_000,
    "small": 486_200_000,
    "medium": 1_530_600_000,
    "large-v3-turbo": 1_621_700_000,
    "large-v3": 3_090_800_000,
}

# At least one vocabulary file exists in every converted Whisper repo.
FILES = (
    "config.json",
    "model.bin",
    "tokenizer.json",
    "vocabulary.txt",
    "vocabulary.json",
    "preprocessor_config.json",
)

SHENAVA_FILES = (
    "model.onnx",
    "tokens.txt",
    "persian_itn.py",
    "hotwords_fa.txt",
)

FILE_SETS = {"shenava-koochik": SHENAVA_FILES}

ProgressFn = Callable[[int, int, float], None]
StopFn = Callable[[], bool]


def label(name: str) -> str:
    for key, text in MODELS:
        if key == name:
            return text
    return name


def human_size(num: float) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if num < 1000 or unit == "GB":
            return f"{num:.0f} {unit}" if unit != "GB" else f"{num:.2f} GB"
        num /= 1000
    return f"{num:.0f} GB"


def model_dir(name: str) -> Path:
    return models_dir() / name


def tinyasr_files(language: str | None = None) -> list[tuple[str, str, int]]:
    """(remote path, local file, gzipped size) for one TinyASR language pack."""
    pack = config.tinyasr_pack(language)
    files = [
        (
            f"models/{pack}.tzf.gz",
            f"{pack}.tzf",
            config.TINYASR_PACK_BYTES.get(pack, 0),
        )
    ]
    files += list(config.TINYASR_SHARED)
    return files


def size(name: str, language: str | None = None) -> int:
    """Approximate download size for ``name``; TinyASR depends on the language."""
    if name == "tinyasr":
        return config.tinyasr_size(language)
    return SIZES.get(name, 0)


def is_ready(name: str, language: str | None = None) -> bool:
    """True when every required file is present locally."""
    folder = model_dir(name)
    if name == "shenava-koochik":
        return (folder / "model.onnx").exists() and (folder / "tokens.txt").exists()
    if name == "tinyasr":
        return all((folder / local).exists() for _, local, _ in tinyasr_files(language))
    if not (folder / "model.bin").exists():
        return False
    if not (folder / "config.json").exists():
        return False
    if not (folder / "tokenizer.json").exists():
        return False
    if not ((folder / "vocabulary.txt").exists() or (folder / "vocabulary.json").exists()):
        return False
    return True


def local_path(name: str, language: str | None = None) -> str | None:
    """Return a loadable local directory, including older HF-cache downloads."""
    if name == "tinyasr":
        return str(model_dir(name)) if is_ready(name, language) else None
    if is_ready(name):
        return str(model_dir(name))

    repo = REPOS.get(name, "")
    slug = "models--" + repo.replace("/", "--")
    for candidate in models_dir().glob(f"{slug}/snapshots/*/model.bin"):
        folder = candidate.parent
        if (folder / "config.json").exists():
            return str(folder)
    return None


def delete(name: str) -> None:
    folder = model_dir(name)
    if folder.exists():
        shutil.rmtree(folder, ignore_errors=True)


def free_space() -> int:
    try:
        return shutil.disk_usage(models_dir()).free
    except OSError:
        return 0


def disk_usage() -> int:
    total = 0
    root = models_dir()
    for folder in root.iterdir() if root.exists() else []:
        if (
            folder.is_dir()
            and not folder.name.startswith(".")
            and not folder.name.startswith("models--")
            and folder.name != "blobs"
        ):
            for path in folder.rglob("*"):
                if path.is_file():
                    total += path.stat().st_size
    return total


def _url(repo: str, filename: str, revision: str = "main") -> str:
    return f"https://huggingface.co/{repo}/resolve/{revision}/{filename}?download=true"


def _finish_part(part: Path, target: Path, compressed: bool) -> None:
    """Move a finished download into place, unpacking gzip models first."""
    if not compressed:
        part.replace(target)
        return
    unpack = target.with_name(target.name + ".unpack")
    with gzip.open(part, "rb") as source, unpack.open("wb") as handle:
        shutil.copyfileobj(source, handle, length=1 << 20)
    unpack.replace(target)
    part.unlink(missing_ok=True)


def _plan(name: str, language: str | None) -> tuple[str, str, list[tuple[str, str, int, bool]], int]:
    """Repo, revision, files to fetch, and the expected total size of one model."""
    if name == "tinyasr":
        files = [(remote, local, approx, True) for remote, local, approx in tinyasr_files(language)]
        return config.TINYASR_REPO, config.TINYASR_REVISION, files, config.tinyasr_size(language)
    repo = REPOS.get(name)
    if not repo:
        raise RuntimeError(f"Unknown model: {name}")
    files = [(filename, filename, 0, False) for filename in FILE_SETS.get(name, FILES)]
    return repo, "main", files, SIZES.get(name, 0)


def download(
    name: str,
    on_progress: ProgressFn | None = None,
    should_stop: StopFn | None = None,
    language: str | None = None,
) -> bool:
    """Download one model, resuming any ``.part`` files.

    Returns True on success, False when cancelled. Raises RuntimeError on a
    network/size error.  ``language`` selects the TinyASR pack to fetch.
    """
    # Imported lazily: startup never needs the HTTP stack until a download is
    # actually requested, which keeps idle memory and launch time lower.
    import requests

    repo, revision, plan, total_hint = _plan(name, language)

    folder = model_dir(name)
    folder.mkdir(parents=True, exist_ok=True)

    done_total = 0
    started = time.monotonic()
    last_report = 0.0

    def report(force: bool = False) -> None:
        nonlocal last_report
        now = time.monotonic()
        if on_progress and (force or now - last_report > 0.15):
            elapsed = max(0.001, now - started)
            speed = done_total / elapsed
            on_progress(done_total, max(total_hint, done_total), speed)
            last_report = now

    for remote, local, approx, compressed in plan:
        target = folder / local
        part = folder / (Path(remote).name + ".part")
        if target.exists() and target.stat().st_size > 0:
            done_total += approx
            continue

        have = part.stat().st_size if part.exists() else 0
        done_total += have
        headers = {"User-Agent": "Vox/1.1", "Accept-Encoding": "identity"}
        if have:
            headers["Range"] = f"bytes={have}-"

        try:
            response = requests.get(
                _url(repo, remote, revision), headers=headers, stream=True, timeout=30
            )
            if response.status_code == 416 and have:
                # The local partial may be stale. Never promote it on 416.
                response.close()
                part.unlink(missing_ok=True)
                done_total -= have
                have = 0
                headers.pop("Range", None)
                response = requests.get(
                    _url(repo, remote, revision), headers=headers, stream=True, timeout=30
                )
        except requests.RequestException as exc:
            raise RuntimeError(f"Network error: {exc}") from exc

        with response:
            if response.status_code == 404:
                # File is optional for this repository variant.
                done_total -= have
                continue
            if response.status_code not in (200, 206):
                raise RuntimeError(f"HTTP {response.status_code} for {remote}")

            append = response.status_code == 206
            expected_total = None
            if append:
                match = re.fullmatch(
                    r"bytes (\d+)-(\d+)/(\d+|\*)",
                    response.headers.get("Content-Range", ""),
                )
                if not match or int(match[1]) != have or int(match[2]) < have:
                    raise RuntimeError(f"Invalid resume response for {remote}")
                if match[3] != "*":
                    expected_total = int(match[3])
            if not append:
                have = 0
                done_total -= part.stat().st_size if part.exists() else 0

            length = response.headers.get("Content-Length")
            received = 0
            with part.open("ab" if append else "wb") as handle:
                for chunk in response.iter_content(chunk_size=1 << 20):
                    if should_stop and should_stop():
                        report(force=True)
                        return False
                    if not chunk:
                        continue
                    handle.write(chunk)
                    received += len(chunk)
                    done_total += len(chunk)
                    report()
            if (length is not None and received != int(length)) or (
                expected_total is not None and have + received != expected_total
            ):
                raise RuntimeError(f"Incomplete download for {remote}; resume to retry")
        _finish_part(part, target, compressed)
        report(force=True)

    if not is_ready(name, language):
        raise RuntimeError("Download finished but the model files are incomplete")
    return True

