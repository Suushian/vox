# Vox

**Real-time captions for anything your Windows PC is playing — local, private, and quiet enough to leave running all day.**

Vox listens to the audio your computer is already producing: calls, lectures, streams, voice notes, videos, or a meeting you are not hosting. It converts that audio to text as it is spoken and types it into a calm, copy-ready panel. There is no bot to invite, no cloud account, and no audio ever leaves the machine.

It is built around two ideas. First, **captions should feel like reading, not waiting** — words appear one at a time, sentences settle in place, and the view never jumps or restarts. Second, **Persian deserves first-class treatment** — a dedicated Persian model, true right-to-left layout, Persian typography, and orthography normalisation are part of the core, not an afterthought.

![Vox live transcription](docs/preview.png)

---

## Download

**Vox 1.0.0 — Windows 10/11 (x64)**
[Download the portable build](https://github.com/Suushian/vox/releases/latest) · `Vox-1.0.0-windows-x64.zip`

1. Unzip the archive into a normal folder such as `C:\Vox`. Keep `Vox.exe` and the `_internal` folder together.
2. Run `Vox.exe`. Do **not** launch it from inside the ZIP or from WinRAR’s temporary folder.
3. Choose the output device and spoken language, then press **Start listening**.

The build is unsigned, so Windows SmartScreen may show a warning: **More info → Run anyway**. Speech models are downloaded once on first use and then run fully offline.

## What makes Vox different

- **It hears the PC, not the room.** WASAPI loopback captures the exact stream going to your speakers or headphones, so a call sounds the same whether you are on speakers, USB headphones, or Bluetooth.
- **It is genuinely local.** Capture, resampling, voice detection, and inference all run on your machine. No accounts, keys, telemetry, or uploads. The only network request is the one-time model download.
- **Live text behaves like typing.** Partial results, finished lines, and backlogged segments are all revealed word by word, each word fading in — even when the app falls behind live audio. When the recogniser revises a word, only that span is patched; the sentence never restarts from the beginning. Finished lines warm from muted grey to full white **in place**, so the next line begins without a jump.
- **Persian is a first-class language.** Choosing **فارسی** switches to **Shenava Koochik**, a 114M FastConformer CTC model built for Persian. It is right-aligned while typing, uses the bundled Vazirmatn typeface, and normalises Arabic-script variants and Persian punctuation.
- **Telegram’s TinyASR is built in.** A third engine next to Whisper and Shenava: ~30–38 MB INT4 language packs, 75 languages, tens of times faster than real time on a laptop CPU, with punctuation, capitalization and Silero VAD included. Pick **TinyASR** in the model menu and Vox downloads just the pack for the spoken language, including a dedicated 36 MB Persian pack. On **Auto**, the bundled `tinylid` detector picks between the pack’s languages.
- **Everything is copy-ready.** Select text, copy a paragraph from its hover actions, copy the whole transcript, undo a clear, or export `.txt` / `.srt` — all in plain text.
- **It stays out of the way.** A strictly neutral interface in light and dark, built around the text: no sidebars, no cards, one row of controls. Plus a tray icon, a global hotkey, and an optional always-on-top overlay.

## The experience

![Search and live transcription](docs/preview-search.png)

- **Model manager** — download, pause, resume, or delete models inside the app, with live progress, speed, ETA, free-space checks, and a Persian-recommended badge. TinyASR shows the pack for the currently chosen language and fetches it on demand.
- **Always-on word-by-word typing** — ~60 ms cadence while live, speeding up to ~22 ms per word when catching up on a backlog, 300 ms word fade, in-place line commits, smooth follow scrolling. Finished text is available to copy/export immediately, while the view types it in.<br>**Reduce motion** disables the typewriter reveal and shows everything instantly.
- **Search** — `Ctrl+F` opens a find bar with match count, next/previous, and highlighted hits. `Esc` closes it.
- **Paragraph actions** — hover a finished paragraph and **Copy** and **Edit** appear in the margin beside it; corrections become part of the transcript you export.
- **Undo and export** — `Ctrl+Z` restores a cleared transcript; export plain text or `.srt` subtitles from the `⋯` menu.
- **Tray and global hotkey** — `Ctrl+Alt+Space` starts/stops from any app; the tray menu mirrors it.
- **Mini overlay** — a small always-on-top window that keeps the newest words in view while you work elsewhere.
- **Appearance** — follows the Windows light or dark setting, or stays on the one you pick in the More menu.
- **Window memory** — position, size, maximised state, always-on-top, and overlay preference persist.
- **Motion for every action** — windows and dialogs rise in and fade out, minimise and maximise use the Windows animations, buttons and icons respond to touch, values roll, cleared text drifts away, and themes dissolve. Nothing animates while Vox is idle, and **Reduce motion** turns all of it off.
- **Persistent errors** — an inline message with **Try again** and **Open log**; full tracebacks go to `%APPDATA%\Vox\vox.log`.
- **Comfort** — a reading column of about 70 characters, adjustable text size, visible focus rings, and keyboard access to every control.

![Model manager](docs/preview-models.png)

## Languages and models

The language menu pins the spoken language or leaves it on **Auto**. All Whisper languages are supported; the menu lists the common ones, and any other code can be set in `%APPDATA%\Vox\settings.json` (`"language": "xx"`).

Selecting **فارسی** automatically selects **Shenava Koochik** under the **Shenava — Persian** section of the model menu. Switching to another language returns to the last Whisper model. Shenava is Persian-only; choosing it manually sets the language to فارسی.

**TinyASR** (Telegram) lives under **TinyASR, ultra-light** in the model menu. It is one entry, but the real download is a small language pack chosen from the spoken language: `%APPDATA%\Vox\models\tinyasr` holds the unpacked `<pack>.tzf` plus three shared companions (Silero VAD, `tinypar` paragraphing, `tinylid` language detection, ~6 MB together). Choosing a language that needs another pack and pressing **Start listening** opens the model manager and downloads it. Packs are interchangeable — several can sit in the folder and TinyASR picks the one the language needs.

| Model | Size | Best for | CPU (typical) |
|---|---|---|---|
| `shenava-koochik` | **460 MB** | **Persian**, offline, CPU-only | ~0.25 s per 10 s of audio |
| `tinyasr` | **~37 MB** | **every menu language** (English, فارسی, العربية, …), fast on any CPU | ~40–150× real time |
| `tiny` | 78 MB | quick notes, low-end laptops | much faster than real time |
| `base` | 148 MB | light English use | faster than real time |
| `small` | 486 MB | default English, balanced | roughly real time |
| `medium` | 1.53 GB | high accuracy, strong CPU | slower than real time |
| `large-v3-turbo` | 1.62 GB | near-large accuracy, fast | close to real time |
| `large-v3` | 3.09 GB | best accuracy, GPU recommended | not real time |

Persian-specific handling:

- **Explicit `fa` decoding** removes language-flip errors on short or noisy segments.
- **RTL layout from the first word** — Persian paragraphs are right-aligned with a base RTL direction; Latin paragraphs stay left-aligned in the same transcript.
- **Vazirmatn typography** with increased leading for the Arabic script.
- **Orthography normalisation** — Arabic `ي`/`ك` → Persian `ی`/`ک`, Arabic-Indic digits → Persian digits, `, ? ;` → `، ؟ ؛`, and split verbal prefixes are joined (`می` + verb → `میکنیم`).
- **Persian-aware word counting** (ZWNJ is not a word break).

![Persian transcription, right to left](docs/preview-fa.png)

Whisper `small` is usable for English but weak for Persian. For Farsi, use Shenava (default), TinyASR’s **fa** pack, or Whisper `large-v3`. Vox warns when Persian is paired with a small Whisper model.

TinyASR language packs used by Vox:

| Spoken language | Pack | Spoken language | Pack |
|---|---|---|---|
| English / فارسی (Auto) | `en-fa` | Русский | `en-ru-uk` |
| فارسی | `fa` | Türkçe | `tr-az` |
| العربية | `ar` | हिन्दी / اردو | `hi-mr-ur` |
| Español, Italiano, Português | `en-es-it-pt` | 中文 | `zh` |
| Français, Deutsch | `fr-de` | 日本語 / 한국어 / עברית | `ja` / `ko` / `he` |

TinyASR is fixed to one language per recognition: with **Auto**, `tinylid` listens to the speech and picks among the pack’s languages (English or Persian for `en-fa`), then keeps that choice for the session. Choose the spoken language explicitly to get the right pack and skip the guess.

## Requirements

| | |
|---|---|
| OS | Windows 10 / 11 (x64) |
| Portable build | ~400 MB installed, no Python required |
| Python (source/build only) | 3.11 or 3.12; Rust (`cargo`) to build the TinyASR bridge |
| Disk for models | 37 MB (TinyASR) / 460 MB (Shenava) to 3.1 GB (Large v3), downloaded on demand |
| RAM | ~2 GB free with `small`; ~4 GB with Shenava; 5 GB+ with `large-v3` |
| GPU | Optional. NVIDIA + cuDNN is used automatically; otherwise CPU `int8` |

## Using Vox

1. Pick the output device Vox should listen to (default: the current speakers).
2. Pick a language — or leave **Auto**. For Persian choose **فارسی**.
3. Pick a model, or accept the automatic choice.
4. Press **Start listening** and play something.

The first Start shows **Preparing model** while the model loads. While Vox listens, a level meter confirms audio is arriving and a clock shows the session length; the word count sits next to the app name. Pausing closes the current segment and commits the line. Stopping mid-sentence keeps the live line as a final paragraph.

### Keyboard

| Shortcut | Action |
|---|---|
| `Ctrl+Space` | Start / stop listening |
| `Ctrl+Alt+Space` | Global start / stop (any app) |
| `Ctrl+F` | Search transcript |
| `Ctrl+Shift+C` | Copy the whole transcript |
| `Ctrl+C` | Copy the selection |
| `Ctrl+Z` | Undo a clear |
| `Ctrl+K` | Clear the transcript |
| `Ctrl+=` / `Ctrl+-` | Larger / smaller text |
| `Esc` | Close search, or stop listening |

Right-click the transcript for **Copy**, **Copy all**, **Select all**, and **Clear**. The **More** menu holds models, export, always-on-top, mini overlay, reduce motion, appearance, and the log.

## Build from source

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

TinyASR needs its native bridge (`vox_tinyasr.dll`). To enable it in a source checkout, install [Rust](https://rustup.rs) and run `cargo build --release` in `native\tinyasr_bridge`; the app looks for the DLL in `native\tinyasr_bridge\target\release`. Without it every other model still works and TinyASR reports a clear error.

### Build the portable executable

```bat
build_exe.bat
```

This creates a virtual environment, installs dependencies and PyInstaller, builds the TinyASR Rust bridge (it needs `cargo` on `PATH` — install it from [rustup.rs](https://rustup.rs)), and packages the app with `vox.spec`. Running `pyinstaller vox.spec` without that step also works: the spec runs `cargo build --release` itself when the bridge is missing.

```
dist\Vox\Vox.exe
```

Ship the **whole `dist\Vox` folder** — the runtime, Qt plugins, sherpa-onnx, CTranslate2, and native DLLs live in `_internal`. The ZIP is about 167 MB; the extracted app is roughly 400 MB.

### Build with GitHub Actions

Run **Actions → Build Windows executable → Run workflow** (or push the `v1.0.0` tag). The workflow builds on `windows-latest`: PyInstaller runs `vox.spec`, which builds the TinyASR Rust bridge with the Rust toolchain preinstalled on the runner and bundles `vox_tinyasr.dll`, then the job packages `Vox-1.0.0-windows-x64.zip` and publishes it to Releases.

> Models are intentionally not bundled. Vox downloads them once into `%APPDATA%\Vox\models`; after that it is fully offline. For a sealed deployment, copy the model folder there beforehand.

## How it works

```
WASAPI loopback ──► 48 kHz stereo ──► mono + 16 kHz (soxr)
      │
      ▼
energy VAD ──► utterance segmentation (0.6 s pause closes a segment)
      │
      ├── adaptive 0.9–3 s ──► partial decode (greedy) ──► word-by-word UI
      └── on silence   ──► final decode (beam 5, previous text as prompt)
                                  │
                                  ▼
                       Qt signal bridge ──► diff-patched transcript
```

- `app/audio.py` — device enumeration and the WASAPI loopback capture thread.
- `app/engine.py` — VAD segmentation, the Whisper worker, and the Shenava CTC backend.
- `app/tinyasr.py` — ctypes bridge to Telegram’s TinyASR: loads a language pack, transcribes segments, detects the spoken language with `tinylid`.
- `app/models.py` — model storage, resumable downloads, free-space checks, TinyASR pack unpacking.
- `app/dialogs.py` — model manager and paragraph editor.
- `app/hotkey.py` — Windows global hotkey.
- `app/widgets.py` — window parts, level meter, search, banner, mini overlay, transcript view with incremental typing.
- `app/window.py` — layout, state machine, shortcuts, tray, session lifecycle.
- `app/theme.py` — the light and dark neutral palettes, and the stylesheet.
- `app/motion.py` — the shared animation engine and its durations and easings.
- `native/tinyasr_bridge/` — small Rust `cdylib` around [`dkaraush/tinyasr`](https://github.com/dkaraush/tinyasr) (GPL-3.0-or-later) that exposes the C ABI `app/tinyasr.py` calls.

Capture, segmentation, and decoding run on their own threads and report back through queued Qt signals; the UI thread never blocks.

## Troubleshooting

**“No output device found”** — Windows may not expose a loopback endpoint until an output device has been used. Play a few seconds of audio, then open **Source** again; the list refreshes each time it opens.

**“The TinyASR engine is not available in this build”** — the native bridge (`vox_tinyasr.dll`) was not built. Install Rust and run `cargo build --release` in `native\tinyasr_bridge` (or use the released build, which bundles it), then restart Vox.

**“The speech engine could not load”** — the app was launched from inside the ZIP or a temporary folder. Extract the archive to a normal folder and run `Vox.exe` there. If it persists, check Windows Security → Protection history for a quarantined `.pyd` and add an exclusion.

**No text, but the meter moves** — the source is quieter than the VAD threshold or is mostly music. Raise the volume slightly; larger models handle soft speech better.

**First Start seems slow** — the model manager is downloading. Progress, speed, ETA, and a cancel/resume button are shown. Shenava is 460 MB; Large v3 is 3.1 GB.

**GPU is not used** — Vox tries CUDA and silently falls back to CPU. CTranslate2 needs a recent NVIDIA driver and cuDNN 9 DLLs on `PATH`. CPU `int8` is enough for `small` and Shenava.

**Antivirus flags the build** — unsigned PyInstaller executables are sometimes quarantined heuristically. Add an exclusion or sign the build.

**Bluetooth headphones** — some stacks expose loopback only while audio is playing. Start playback first, then press Start.

## Privacy

Vox records only the audio your machine is already playing, converts it in memory, and transcribes it locally. No audio, text, or usage data is transmitted. The single network access is the one-time model download from Hugging Face.

## License

Application code: MIT. Bundled **Inter** and **Vazirmatn** typefaces: SIL Open Font License 1.1 (`assets/fonts/`). Whisper and Shenava model weights are downloaded separately under their own licences (Shenava Koochik is Apache-2.0).

**TinyASR** is different: the library ([`dkaraush/tinyasr`](https://github.com/dkaraush/tinyasr)), the bridge in `native/tinyasr_bridge`, and the TinyASR model files are licensed **GPL-3.0-or-later**. A build that bundles `vox_tinyasr.dll` is a combined work with GPL code, so redistributing that build (and its `Vox-1.0.0-windows-x64.zip`) comes with the GPL’s source-availability obligations — this repository is public, which is the point of the upstream licence. If you need a permissively licensed build, remove the bridge; the TinyASR entry then reports that the engine is not included.
