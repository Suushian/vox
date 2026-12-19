# Vox

**Real-time transcription of anything playing on your Windows PC — on-device, with a deliberately quiet interface.**

Vox taps the Windows audio engine directly (WASAPI loopback), so it hears exactly what your speakers hear: calls, videos, streams, voice notes, anything. Speech is transcribed locally by [faster-whisper](https://github.com/SYSTRAN/faster-whisper) and types itself into a clean, copy-ready panel. Nothing leaves the machine.

![Vox interface](docs/preview.png)

---

## Highlights

- **System audio, not microphone** — WASAPI loopback capture; works with headphones and speakers alike.
- **Live, not after-the-fact** — text appears as you speak (~1 s behind), then settles into a committed paragraph when the speaker pauses.
- **Language control** — auto-detect, or pin English, Persian, Arabic, Spanish and ten more. Persian and Arabic render right-to-left with correct shaping and leading. Choosing **فارسی** switches to the bundled **Shenava Koochik** Persian model automatically.
- **Accurate by default** — Whisper `small` with beam search on committed segments, contextual prompting from the previous sentence, hallucination and repetition filtering.
- **Runs offline** — model weights download once, then transcription is fully local. No accounts, no API keys, no telemetry.
- **Copy-paste throughout** — select any text with the mouse (`Ctrl+C`), copy everything (`Ctrl+Shift+C`), or use the Copy button and right-click menu. Plain text lands on the clipboard, ready for any editor.
- **Ultra-minimal UI** — frameless dark window, one accent colour, no menus to learn. Model and output device are the only two choices you ever make.
- **Ships as a folder-build `.exe`** — one `build_exe.bat` run produces `dist\Vox\Vox.exe`.

## Desktop experience (r3)

![Search and live transcription](docs/preview-search.png)

- **Model manager** — download, pause/cancel, resume and delete models from inside the app, with real progress, speed, ETA and a free-space check. Persian-recommended models are marked.
- **Search** — `Ctrl+F` opens an in-line find bar with match count, next/previous and highlighted hits.
- **Paragraph actions** — hover a committed paragraph for Copy and Edit. Corrections are what you export.
- **Undo & export** — `Ctrl+Z` restores a cleared transcript; export plain text or `.srt` subtitles from the menu.
- **Tray + global hotkey** — `Ctrl+Alt+Space` starts/stops from any app; the tray menu mirrors it.
- **Mini overlay** — an always-on-top two-line window for watching a call while you work elsewhere.
- **Window memory** — position, size, maximised state, always-on-top and overlay preference persist.
- **Quiet motion** — window fades in/out, menus and combo popups fade, buttons dip on press, and the transcript scrolls smoothly. Live captions now type **one word at a time** (60 ms cadence, faster only when the ASR backlog grows); each word fades in over 300 ms, and a finished line warms from muted grey to full white **in place** instead of being replaced. When the recogniser revises a word, only that span is patched — the line never restarts from the beginning. **Reduce motion** disables every effect.
- **Persistent errors** — an inline banner with Retry, Details and Open log instead of a vanishing toast. Full tracebacks go to `%APPDATA%\Vox\vox.log`.
- **Comfort** — higher-contrast secondary text, visible focus rings, and a Reduce motion switch in the menu.

![Model manager](docs/preview-models.png)

## Requirements

| | |
|---|---|
| OS | Windows 10 / 11 (x64) |
| Python (build only) | 3.11 or 3.12 |
| Disk | ~350 MB for the app, plus 75 MB–3 GB per Whisper model |
| RAM | 2 GB free with `small`; 5 GB+ with `large-v3` |
| GPU | Optional. NVIDIA + cuDNN works automatically; otherwise CPU `int8` |

## Run from source

```bat
run_dev.bat
```

or manually:

```bat
py -3.11 -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python run.py
```

## Build the executable

```bat
build_exe.bat
```

The script creates a virtual environment, installs dependencies and PyInstaller, then packages everything with `vox.spec`.

```
dist\Vox\Vox.exe
```

Ship the **whole `dist\Vox` folder**, not the `.exe` alone — the runtime, Qt plugins and native DLLs live beside it. Total size is roughly 300–400 MB because Qt and CTranslate2 are included.

### Build on CI (no local Python)

Push the repository to GitHub and run the **Build Windows executable** workflow (`.github/workflows/build-windows.yml`). It produces a `Vox-windows-x64` artifact containing the same `dist\Vox` folder.

> Models are intentionally **not** bundled. On first use Vox downloads the selected model from Hugging Face into `%APPDATA%\Vox\models`. After that the app is fully offline. If you need a truly offline installer, copy a model folder into `%APPDATA%\Vox\models` on the target machine beforehand.

## Using it

1. Pick the output device Vox should listen to (default: your current speakers).
2. Pick a model. `Small` is the sweet spot; `Medium`/`Large v3` are more accurate but need real compute.
3. Pick the spoken language — or leave **Auto**. For Persian choose **فارسی**, then Turbo or Large v3.
4. Press **Start listening** (or `Ctrl+Space`) and play something.

The status line tells you what is happening: **Idle → Preparing model → Listening**. A running clock and word count sit above the transcript; the level meter shows that audio is actually arriving.

When you stop mid-sentence, the in-progress line is kept as a final paragraph — no words are thrown away.

### Keyboard

| Shortcut | Action |
|---|---|
| `Ctrl+Space` | Start / stop listening |
| `Ctrl+Shift+C` | Copy the whole transcript |
| `Ctrl+C` | Copy the current selection |
| `Ctrl+K` | Clear the transcript |
| `Ctrl+=` / `Ctrl+-` | Larger / smaller transcript text |
| `Esc` | Stop listening |

Right-click the transcript for **Copy**, **Copy all**, **Select all** and **Clear**.

## Languages, including Persian

The language menu pins the spoken language or leaves it on **Auto**. Selecting **فارسی** also selects **Shenava Koochik** — a 114M FastConformer CTC model trained for Persian — because it is both faster and more accurate than Whisper `small` for Farsi. Whisper models remain available in the model menu under their own section if you prefer multilingual behaviour. All Whisper languages are available; the menu lists the most common ones, and any other language can be set in `%APPDATA%\Vox\settings.json` (`"language": "xx"`).

Persian (فارسی) is a first-class target:

- **Explicit `fa` decoding** instead of relying on detection, which removes language-flip errors on short or noisy segments.
- **Right-to-left layout** — Persian paragraphs are right-aligned with a base RTL direction, so punctuation and mixed Latin words land in the correct place. Latin paragraphs stay left-aligned in the same transcript.
- **Persian typography** — the bundled [Vazirmatn](https://github.com/rastikerdar/vazirmatn) typeface renders Persian glyphs correctly, with increased leading for the Arabic script.
- **Orthography normalisation** — Arabic `ي`/`ك` become Persian `ی`/`ک`, Arabic-Indic digits become Persian digits, and `,` `?` `;` become `،` `؟` `؛` with correct spacing.
- **Persian-aware word counting** (ZWNJ is not treated as a word break).

![Persian transcription with right-to-left layout](docs/preview-fa.png)

Accuracy is model-bound. Whisper `small` is usable for English but **weak for Persian**; for serious Persian transcription choose **Turbo** or **Large v3**. Vox warns you when Persian is paired with a small model.

| Persian use case | Recommended model |
|---|---|
| Any Persian, CPU-only | `Shenava Koochik` (auto-selected) |
| Best accuracy, accents, technical terms | `large-v3` (Whisper) |
| Quick notes on a weak laptop | `small` (expect errors) |

## Models and speed

| Model | Size | Typical use | CPU (8 cores) |
|---|---|---|---|
| `tiny` | 75 MB | quick notes, low-end laptops | much faster than real time |
| `base` | 145 MB | light use | faster than real time |
| `small` | 480 MB | **default**, good for English | roughly real time |
| `medium` | 1.5 GB | high accuracy, strong CPU | slower than real time |
| `large-v3-turbo` | 1.6 GB | near-large accuracy at ~3–5× the speed | close to real time |
| `large-v3` | 3 GB | best accuracy, GPU recommended | not real time |
| `shenava-koochik` | **460 MB** | **Persian only**, Shenava 114M CTC | ~0.25 s per 10 s of audio |

Accuracy comes from three things working together: the model size, beam search on committed segments (partial lines use a fast greedy pass), and a short `initial_prompt` built from recent text so names and punctuation stay consistent across pauses.

## How it works

```
WASAPI loopback ──► 48 kHz stereo ──► mono + 16 kHz (soxr)
      │
      ▼
energy VAD  ──►  utterance segmentation (0.6 s pause closes a segment)
      │
      ├── every ~0.8 s ──► partial decode (greedy, replaces the live line)
      └── on silence   ──► final decode (beam 5, previous text as prompt)
                                  │
                                  ▼
                          Qt signal bridge ──► transcript panel
```

- `app/audio.py` — device enumeration and the loopback capture thread.
- `app/engine.py` — segmenter (VAD + chunking), the Whisper worker and the Shenava CTC backend.
- `app/models.py` — model storage, resumable downloads, free-space checks.
- `app/dialogs.py` — model manager and paragraph editor.
- `app/hotkey.py` — Windows global hotkey (Ctrl+Alt+Space).
- `app/widgets.py` — framed window parts, level meter, search, banner, overlay, transcript view.
- `app/window.py` — layout, state machine, shortcuts, session lifecycle.
- `app/theme.py` — palette and stylesheet.

The UI thread never blocks: capture, segmentation and decoding run on their own threads and report back through queued Qt signals.

## Troubleshooting

**"No output device found"**
Windows may not expose a loopback endpoint until an output device has been used at least once. Play a few seconds of audio, then press the refresh (⟳) button.

**No text appears, but the meter moves**
Speech is quieter than the VAD threshold or the source is mostly music. Raise the system volume slightly. For very quiet sources, `small` or larger handles soft speech better than `tiny`.

**First start seems frozen**
That is the model downloading. `Small` is ~480 MB. The status line reads “Downloading model — first run only”; later launches are instant.

**GPU is not used**
Vox tries CUDA first and silently falls back to CPU. CTranslate2 needs a recent NVIDIA driver plus cuDNN 9 DLLs on `PATH`. CPU `int8` is usually enough for `small`.

**Antivirus flags the build**
Unsigned PyInstaller executables are sometimes quarantined heuristically. Add an exclusion, or sign the build with your own certificate.

**Bluetooth headphones**
Some Bluetooth stacks expose loopback only while audio is actively playing. Start playback first, then press Start.

## Privacy

Vox records the audio your machine is already playing, converts it in memory, and transcribes it locally. No audio, text or usage data is transmitted. The only network access is the one-time model download from Hugging Face.

## License

Application code: MIT. Bundled **Inter** and **Vazirmatn** typefaces: SIL Open Font License 1.1 (`assets/fonts/Inter-LICENSE.txt`, `assets/fonts/Vazirmatn-LICENSE.txt`). Whisper model weights are downloaded separately under their own licences.