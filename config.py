"""Application-wide settings for Vocal Mixer."""
from __future__ import annotations

import os
import sys
from pathlib import Path

APP_NAME = "Vocal Mixer"
APP_ID = "VocalMixer"            # folder name used for cache / settings
APP_VERSION = "1.0.5"
GITHUB_REPO = "davitMartirosyan/Mixer"  # update checker reads this repo's Releases

# Audio
SAMPLE_RATE = 44100              # stems are stored and mixed at this rate
CHANNELS = 2
MAX_GAIN = 1.5                   # faders go 0 % .. 150 %
SOFT_CLIP_THRESHOLD = 0.85       # master soft-clipper knee (linear amplitude)
SEEK_STEP_SECONDS = 5.0
METER_FPS = 60

# Separation
DEMUCS_MODEL = "htdemucs"
STEM_NAMES = ("vocals", "drums", "bass", "other")   # order used for files, arrays and gains
AUDIO_EXTENSIONS = (".mp3", ".wav", ".m4a", ".flac", ".ogg")
RECENT_LIMIT = 30

# Network
UPDATE_CHECK_TIMEOUT = 6.0


def cache_dir() -> Path:
    """OS-standard per-user cache folder for separated stems."""
    if sys.platform.startswith("win"):
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
        path = base / APP_ID / "Cache"
    elif sys.platform == "darwin":
        path = Path.home() / "Library" / "Caches" / APP_ID
    else:
        base = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache")
        path = base / APP_ID.lower()
    path.mkdir(parents=True, exist_ok=True)
    return path


def resource_path(*parts: str) -> Path:
    """Path to a bundled resource, both from source and inside a PyInstaller build."""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return base.joinpath(*parts)
