# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller build definition for Vox (Windows, one-directory).

    pyinstaller --noconfirm --clean vox.spec

The result is dist/Vox/Vox.exe. Models are *not* bundled: they are downloaded
once into %APPDATA%/Vox/models on first use, which keeps the build small and
lets the model be swapped from the UI.
"""

import subprocess
from pathlib import Path

from PyInstaller.utils.hooks import collect_all

datas = [("assets", "assets")]
binaries = []

# The TinyASR engine is a small Rust cdylib in native/tinyasr_bridge. If it has
# not been built yet, build it here with cargo (build_exe.bat does this too,
# and the GitHub Actions runner ships a Rust toolchain), so every packaged
# build carries vox_tinyasr.dll.
_bridge_src = Path("native") / "tinyasr_bridge"
_bridge_out = _bridge_src / "target" / "release"
_bridge_names = ("vox_tinyasr.dll", "libvox_tinyasr.so", "libvox_tinyasr.dylib")
if not any((_bridge_out / name).exists() for name in _bridge_names):
    print("[vox.spec] TinyASR bridge not built yet; running cargo build --release")
    try:
        subprocess.run(["cargo", "build", "--release"], cwd=str(_bridge_src), check=False)
    except OSError as exc:
        print(f"[vox.spec] could not run cargo: {exc}")
for _name in _bridge_names:
    _bridge = _bridge_out / _name
    if _bridge.exists():
        binaries.append((str(_bridge), "tinyasr"))
        print(f"[vox.spec] bundling {_bridge}")
        break
else:
    print("[vox.spec] TinyASR bridge not built; the TinyASR model will be unavailable")
# Imports that happen lazily inside functions must be declared so a missing
# collect_all() cannot silently drop the audio or inference stack.
hiddenimports = [
    "app", "app.main", "app.window", "app.widgets", "app.engine", "app.audio",
    "app.log", "app.models", "app.dialogs", "app.hotkey", "app.motion", "app.tinyasr",
    "soundcard", "faster_whisper", "ctranslate2", "tokenizers", "sherpa_onnx",
    "huggingface_hub", "soxr", "av", "onnxruntime", "requests",
]

# Native / data-heavy dependencies must ship complete.
for package in (
    "faster_whisper",
    "ctranslate2",
    "tokenizers",
    "huggingface_hub",
    "soundcard",
    "soxr",
    "sherpa_onnx",
    "av",
    "onnxruntime",
):
    try:
        pkg_datas, pkg_binaries, pkg_hidden = collect_all(package)
        datas += pkg_datas
        binaries += pkg_binaries
        hiddenimports += pkg_hidden
    except Exception as exc:  # optional dependency, e.g. onnxruntime on some builds
        print(f"[vox.spec] skipping {package}: {exc}")

a = Analysis(
    ["run.py"],
    pathex=[],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tkinter", "pytest", "IPython", "notebook", "matplotlib"],
    noarchive=False,
    optimize=0,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="Vox",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon="assets/icon.ico",
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="Vox",
)