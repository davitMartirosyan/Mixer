"""Offline "Export Mix": render the current mixer state to WAV or MP3.

The render runs on a QThread and works on its own copy of the mixer state, so
playback and the UI are never touched. It uses exactly what the user hears:
the per-stem gains and mutes (already folded for Simple mode), the master
fader, and the current key (pitch-shifted with pedalboard, skipped at 0).

WAV is written directly as 16-bit / 44.1 kHz. MP3 goes through a temporary WAV
and the bundled imageio-ffmpeg executable (libmp3lame, 320 kbps), which also
works inside the frozen PyInstaller builds.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from PySide6.QtCore import QThread, Signal

import config
from i18n import tr

FORMAT_MP3, FORMAT_WAV = "mp3", "wav"
EXPORT_RATE = 44100
MP3_BITRATE = "320k"
LIMIT_CEILING = 0.98          # peak ceiling after the limiter (≈ −0.2 dBFS)


@dataclass
class ExportSettings:
    stems: tuple                      # original stems (frames, 2) float32, STEM_NAMES order
    gains: np.ndarray                 # effective [vocals, drums, bass, other, master]
    semitones: int
    samplerate: int
    path: str                         # final output path
    fmt: str = FORMAT_MP3
    shifted: tuple | None = None      # already pitch-shifted stems, if the transposer has them
    extra: dict = field(default_factory=dict)


class ExportCancelled(Exception):
    pass


# ------------------------------------------------------------------ helpers
_BAD_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]+')
_RESERVED = {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10))}


def sanitize_filename(name: str | None, fallback: str = "song") -> str:
    """Safe on Windows, macOS and Linux; keeps Unicode (Armenian titles stay readable)."""
    text = _BAD_CHARS.sub(" ", name or "")
    text = re.sub(r"\s+", " ", text).strip(" .")
    if text.upper() in _RESERVED:
        text = f"{text}_"
    return text[:120].strip(" .") or fallback


def default_export_name(title: str | None, vocals_silent: bool) -> str:
    return f"{sanitize_filename(title)}_{'minus' if vocals_silent else 'mix'}"


def limit(mix: np.ndarray, ceiling: float = LIMIT_CEILING) -> np.ndarray:
    """Gentle limiting: the same soft knee as playback, then a hard clamp to [-1, 1].

    Using the playback curve keeps the export identical to what was heard. If the
    result still peaks above the ceiling (only possible at very hot settings) the
    whole mix is scaled down a little instead of being squashed further.
    """
    from audio_engine import soft_clip

    mix = soft_clip(mix)
    peak = float(np.max(np.abs(mix))) if mix.size else 0.0
    if peak > ceiling:
        mix *= np.float32(ceiling / peak)
    return np.clip(mix, -1.0, 1.0, out=mix)


def to_int16(mix: np.ndarray) -> np.ndarray:
    return np.round(np.clip(mix, -1.0, 1.0) * 32767.0).astype(np.int16)


def render_mix(settings: ExportSettings, progress=None, cancelled=None) -> np.ndarray:
    """Return the limited float32 stereo mix at EXPORT_RATE."""
    from audio_engine import N_STEMS, resample
    from transpose import pitch_shift

    def check():
        if cancelled is not None and cancelled():
            raise ExportCancelled()

    def report(value: float):
        if progress is not None:
            progress(value)

    gains = np.asarray(settings.gains, dtype=np.float32)
    stems = settings.stems
    n = len(stems[0])
    mix = np.zeros((n, 2), dtype=np.float32)
    active = [k for k in range(N_STEMS) if gains[k] > 0.0]
    master = float(gains[N_STEMS])
    need_shift = settings.semitones != 0 and settings.shifted is None
    pool = ThreadPoolExecutor(max_workers=4) if need_shift else None
    try:
        futures = {k: pool.submit(pitch_shift, stems[k], settings.samplerate, settings.semitones)
                   for k in active} if pool else {}
        for i, k in enumerate(active):
            check()
            if settings.semitones == 0:
                data = stems[k]
            elif settings.shifted is not None:
                data = settings.shifted[k]
            else:
                data = futures[k].result()     # pedalboard releases the GIL
            mix += data[:n] * np.float32(gains[k])
            report(0.75 * (i + 1) / max(1, len(active)))
    finally:
        if pool is not None:
            pool.shutdown(wait=False, cancel_futures=True)
    check()
    mix *= np.float32(master)
    mix = limit(mix)
    if settings.samplerate != EXPORT_RATE:
        mix = np.clip(resample(mix, settings.samplerate, EXPORT_RATE), -1.0, 1.0)
    report(0.8)
    return mix


def write_wav(path: str | os.PathLike, mix: np.ndarray) -> None:
    import soundfile as sf

    sf.write(str(path), to_int16(mix), EXPORT_RATE, subtype="PCM_16", format="WAV")


def _no_window_flags() -> int:
    return getattr(subprocess, "CREATE_NO_WINDOW", 0) if sys.platform.startswith("win") else 0


def encode_mp3(wav_path: str | os.PathLike, mp3_path: str | os.PathLike, title: str | None = None) -> None:
    from splitter import find_ffmpeg

    ffmpeg = find_ffmpeg()
    if ffmpeg is None:
        raise RuntimeError(tr("export_no_ffmpeg"))
    cmd = [ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-i", str(wav_path),
           "-vn", "-codec:a", "libmp3lame", "-b:a", MP3_BITRATE, "-ar", str(EXPORT_RATE),
           "-id3v2_version", "3"]
    if title:
        cmd += ["-metadata", f"title={title}"]
    cmd += ["-metadata", f"encoded_by={config.APP_NAME} {config.APP_VERSION}", str(mp3_path)]
    proc = subprocess.run(cmd, capture_output=True, creationflags=_no_window_flags())
    if proc.returncode != 0 or not Path(mp3_path).exists():
        err = proc.stderr.decode("utf-8", "replace").strip().splitlines()
        raise RuntimeError(err[-1] if err else f"ffmpeg exit code {proc.returncode}")


def export_mix(settings: ExportSettings, progress=None, cancelled=None) -> str:
    """Render and write the file. Writes to a temp file first, then moves it into
    place, so a failed or cancelled export never leaves a half-written file."""
    final = Path(settings.path)
    final.parent.mkdir(parents=True, exist_ok=True)
    tmp_dir = Path(tempfile.mkdtemp(prefix="vm-export-"))
    try:
        mix = render_mix(settings, progress, cancelled)
        wav = tmp_dir / "mix.wav"
        write_wav(wav, mix)
        del mix
        if cancelled is not None and cancelled():
            raise ExportCancelled()
        if progress is not None:
            progress(0.85)
        if settings.fmt == FORMAT_MP3:
            out = tmp_dir / "mix.mp3"
            encode_mp3(wav, out, settings.extra.get("title"))
        else:
            out = wav
        if cancelled is not None and cancelled():
            raise ExportCancelled()
        # The temp dir may be on another drive, so copy next to the target, then rename.
        staging = final.with_name(f".{final.name}.part")
        shutil.copyfile(out, staging)
        os.replace(staging, final)
        if progress is not None:
            progress(1.0)
        return str(final)
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)
        staging = final.with_name(f".{final.name}.part")
        if staging.exists():
            try:
                staging.unlink()
            except OSError:
                pass


class ExportJob(QThread):
    progress = Signal(float)
    succeeded = Signal(str)
    failed = Signal(str)
    cancelled = Signal()

    def __init__(self, settings: ExportSettings, parent=None):
        super().__init__(parent)
        self.settings = settings
        self._cancel = False

    def cancel(self) -> None:
        self._cancel = True

    def run(self) -> None:
        try:
            path = export_mix(self.settings, self.progress.emit, lambda: self._cancel)
        except ExportCancelled:
            self.cancelled.emit()
        except Exception as exc:  # surfaced in an error dialog
            self.failed.emit(str(exc) or type(exc).__name__)
        else:
            self.succeeded.emit(path)
        finally:
            self.settings = None   # drop the references to the stems


def reveal_in_folder(path: str) -> None:
    """Open the file manager with the exported file selected where possible."""
    path = os.path.abspath(path)
    try:
        if sys.platform.startswith("win"):
            subprocess.Popen(["explorer", "/select,", os.path.normpath(path)])
            return
        if sys.platform == "darwin":
            subprocess.Popen(["open", "-R", path])
            return
    except OSError:
        pass
    from PySide6.QtCore import QUrl
    from PySide6.QtGui import QDesktopServices

    QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.dirname(path)))


def self_test_export(lines: list[str]) -> bool:
    """CI check: render a short mix with a key change and encode it to MP3 with
    the bundled ffmpeg inside the packaged app."""
    import soundfile as sf

    sr = EXPORT_RATE
    t = np.arange(sr * 2) / sr
    stems = tuple(np.stack([a * np.sin(2 * np.pi * f * t)] * 2, 1).astype(np.float32)
                  for a, f in ((0.4, 440), (0.3, 110), (0.3, 55), (0.2, 880)))
    gains = np.array([0.0, 1.0, 1.2, 1.0, 1.0], dtype=np.float32)
    tmp = Path(tempfile.mkdtemp(prefix="vm-export-test-"))
    try:
        ok = True
        for fmt in (FORMAT_WAV, FORMAT_MP3):
            out = tmp / f"test_minus.{fmt}"
            export_mix(ExportSettings(stems, gains, 2, sr, str(out), fmt))
            data, rate = sf.read(str(out), dtype="float32", always_2d=True) if fmt == FORMAT_WAV else (None, None)
            size = out.stat().st_size
            if fmt == FORMAT_WAV:
                info = f"{data.shape} {rate} Hz peak={float(np.max(np.abs(data))):.3f}"
                ok &= data.shape[0] == len(t) and rate == sr and float(np.max(np.abs(data))) <= 1.0
            else:
                info = ""
                ok &= size > 40_000   # ~2 s at 320 kbps ≈ 80 KB
            lines.append(f"export {fmt}: {size} bytes {info}".rstrip())
        return ok
    except Exception as exc:
        lines.append(f"ERROR export: {type(exc).__name__}: {exc}")
        return False
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
