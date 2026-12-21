# -*- mode: python ; coding: utf-8 -*-
# PyInstaller spec for Vocal Mixer:  pyinstaller --noconfirm build.spec
# Produces a one-folder build (fast startup with PyTorch) in dist/VocalMixer,
# and dist/VocalMixer.app on macOS.
import glob
import os
import sys

from PyInstaller.utils.hooks import collect_all, collect_data_files, collect_submodules

APP_NAME = "VocalMixer"
block_cipher = None

datas, binaries, hiddenimports = [], [], []

# Packages that load files / submodules dynamically
for pkg in ("demucs", "julius", "openunmix", "einops", "omegaconf", "yt_dlp", "imageio_ffmpeg", "pedalboard"):
    d, b, h = collect_all(pkg)
    datas += d
    binaries += b
    hiddenimports += h

datas += collect_data_files("certifi")
hiddenimports += collect_submodules("demucs")
# The Demucs checkpoints were pickled with NumPy 1.x and reference the legacy
# `numpy.core.*` paths. NumPy 2 keeps them as shim modules that nothing imports
# statically, so PyInstaller would drop them and torch.load would fail.
hiddenimports += collect_submodules("numpy.core") + collect_submodules("numpy._core")
hiddenimports += ["sounddevice", "soundfile", "_sounddevice_data", "_soundfile_data", "yaml", "certifi", "dora", "dora.log", "exporter", "transpose"]

# imageio-ffmpeg ships a static ffmpeg executable: make sure it is bundled
try:
    import imageio_ffmpeg

    ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()
    binaries.append((ffmpeg_exe, "imageio_ffmpeg/binaries"))
except Exception as exc:  # pragma: no cover
    print("WARNING: imageio-ffmpeg binary not found:", exc)

# Linux: sounddevice uses the system PortAudio, so bundle it next to the exe
if sys.platform.startswith("linux"):
    for pattern in ("/usr/lib/x86_64-linux-gnu/libportaudio.so.2*", "/usr/lib/aarch64-linux-gnu/libportaudio.so.2*",
                    "/usr/lib64/libportaudio.so.2*", "/usr/lib/libportaudio.so.2*"):
        found = sorted(glob.glob(pattern))  # "libportaudio.so.2" (the soname link) sorts first
        if found:
            binaries.append((found[0], "."))  # audio_engine.py points sounddevice at this copy
            break

if os.path.isdir("assets"):
    datas.append(("assets", "assets"))

icon = None
if sys.platform == "darwin" and os.path.exists("assets/icon.icns"):
    icon = "assets/icon.icns"
elif os.path.exists("assets/icon.ico"):
    icon = "assets/icon.ico"
elif os.path.exists("assets/icon.png"):
    icon = "assets/icon.png"  # PyInstaller converts it when Pillow is installed

a = Analysis(
    ["main.py"],
    pathex=["."],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    runtime_hooks=[],
    excludes=[
        "tkinter", "matplotlib", "IPython", "jupyter", "notebook", "pytest",
        "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.Qt3DCore",
        "PySide6.QtQuick", "PySide6.QtQml", "PySide6.QtCharts", "PySide6.QtDataVisualization",
        "PySide6.QtMultimedia", "PySide6.QtPdf", "PySide6.QtDesigner",
    ],
    cipher=block_cipher,
    noarchive=False,
)
pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name=APP_NAME,
    debug=False,
    strip=False,
    upx=False,
    console=False,
    icon=icon,
)

coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name=APP_NAME)

if sys.platform == "darwin":
    app = BUNDLE(
        coll,
        name=f"{APP_NAME}.app",
        icon=icon,
        bundle_identifier="io.github.vocalmixer",
        info_plist={
            "CFBundleDisplayName": "Vocal Mixer",
            "NSHighResolutionCapable": True,
            "NSMicrophoneUsageDescription": "Vocal Mixer only plays audio; it never records.",
            "CFBundleDocumentTypes": [{
                "CFBundleTypeName": "Audio",
                "CFBundleTypeRole": "Viewer",
                "LSItemContentTypes": ["public.audio"],
            }],
        },
    )
