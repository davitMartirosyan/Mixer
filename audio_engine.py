"""Real-time four-stem mixer built on sounddevice (PortAudio).

All mixing happens inside the PortAudio callback:

    inst = drums*gD + bass*gB + other*gO      (each also x the Instrumental group gain)
    out  = soft_clip((vocals*gV + inst) * master_gain)

Gains are ramped linearly across each audio block, so fader moves, mute/solo
and presets take effect on the very next block (~10 ms) without zipper noise
or clicks. Per-strip RMS / peak levels are computed in the callback and read
by the UI meters.
"""
from __future__ import annotations

import ctypes.util
import os
import sys
import threading

import numpy as np

import config


def _use_bundled_portaudio() -> None:
    """On Linux, sounddevice only looks for a system libportaudio.

    A PyInstaller build ships its own copy next to the executable; point
    ctypes at it so end users don't have to install libportaudio2.
    """
    if not (getattr(sys, "frozen", False) and sys.platform.startswith("linux")):
        return
    base = getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
    for name in ("libportaudio.so.2", "libportaudio.so"):
        candidate = os.path.join(base, name)
        if os.path.exists(candidate):
            original = ctypes.util.find_library

            def find_library(lib: str, _orig=original, _path=candidate):
                return _path if lib == "portaudio" else _orig(lib)

            ctypes.util.find_library = find_library
            return


_use_bundled_portaudio()

try:  # keep the UI usable (with an error message) if PortAudio is missing
    import sounddevice as sd
    _SD_IMPORT_ERROR: str | None = None
except OSError as exc:  # pragma: no cover - depends on the machine
    sd = None
    _SD_IMPORT_ERROR = str(exc)

import soundfile as sf

# Stem order everywhere (files, arrays, gains)
STEM_NAMES = ("vocals", "drums", "bass", "other")
N_STEMS = len(STEM_NAMES)
VOCALS, DRUMS, BASS, OTHER = range(N_STEMS)
INST_STEMS = (DRUMS, BASS, OTHER)
# Meter rows: one per stem, then the Instrumental group (drums+bass+other), then master
INST, MASTER = N_STEMS, N_STEMS + 1
N_METERS = N_STEMS + 2


def soft_clip(x: np.ndarray, threshold: float = config.SOFT_CLIP_THRESHOLD) -> np.ndarray:
    """Transparent below `threshold`, smooth tanh saturation above it (never exceeds 1.0)."""
    a = np.abs(x)
    over = a > threshold
    if over.any():
        knee = 1.0 - threshold
        x[over] = np.sign(x[over]) * (threshold + knee * np.tanh((a[over] - threshold) / knee))
    return x


def to_stereo_float32(data: np.ndarray) -> np.ndarray:
    data = np.asarray(data, dtype=np.float32)
    if data.ndim == 1:
        data = data[:, None]
    if data.shape[1] == 1:
        data = np.repeat(data, 2, axis=1)
    elif data.shape[1] > 2:
        data = data[:, :2]
    return np.ascontiguousarray(data)


def resample(data: np.ndarray, src_rate: int, dst_rate: int) -> np.ndarray:
    """Linear-interpolation resampler, only used if the device refuses 44.1 kHz."""
    if src_rate == dst_rate or len(data) == 0:
        return data
    n_out = int(round(len(data) * dst_rate / src_rate))
    x_old = np.arange(len(data), dtype=np.float64)
    x_new = np.linspace(0, len(data) - 1, n_out)
    out = np.empty((n_out, data.shape[1]), dtype=np.float32)
    for ch in range(data.shape[1]):
        out[:, ch] = np.interp(x_new, x_old, data[:, ch])
    return out


def load_stem(path: str, target_rate: int, scale: float = 1.0) -> np.ndarray:
    data, rate = sf.read(path, dtype="float32", always_2d=True)
    data = to_stereo_float32(data)
    if scale != 1.0:
        data *= np.float32(scale)
    return resample(data, rate, target_rate)


class AudioEngine:
    """Owns the output stream and the four stems currently loaded.

    Gain of stem k = stem_gain[k] (x group_gain for drums/bass/other), zero if
    that stem or its group is muted. The UI's Simple mode drives the group
    (Instrumental) strip, 4-Stem mode drives the individual stems.
    """

    def __init__(self, samplerate: int = config.SAMPLE_RATE, blocksize: int = 512):
        self.samplerate = samplerate
        self.blocksize = blocksize
        self.error: str | None = _SD_IMPORT_ERROR
        self._stream = None
        self._lock = threading.Lock()

        self._track: tuple[np.ndarray, ...] | None = None
        self._pos = 0
        self._seek_to: int | None = None
        self._playing = False
        self._pause_pending = False
        self.finished = False

        # Mixer state written by the UI, read by the callback
        self.stem_gain = [1.0] * N_STEMS
        self.stem_mute = [False] * N_STEMS
        self.group_gain = 1.0
        self.group_mute = False
        self.master_gain = 1.0
        self.master_mute = False

        # Optional pitch-shifted copy of the stems (see transpose.py):
        # (stems tuple, start_frame, end_frame). Outside that range the
        # originals play. Source changes are crossfaded over one block.
        self._variant: tuple[tuple[np.ndarray, ...], int, int] | None = None
        self._last_source: tuple | None = None

        # Gains actually applied on the previous block (for ramping): 4 stems + master
        self._applied = np.zeros(N_STEMS + 1, dtype=np.float32)

        # Meter data: [meter row, channel]
        self.rms = np.zeros((N_METERS, 2), dtype=np.float32)
        self._peak_acc = np.zeros((N_METERS, 2), dtype=np.float32)

    # ------------------------------------------------------------------ stream
    def start(self) -> bool:
        """Open the output stream (idempotent). Returns False on failure."""
        if self._stream is not None:
            return True
        if sd is None:
            self.error = f"Audio output unavailable: {_SD_IMPORT_ERROR}"
            return False
        rates = [config.SAMPLE_RATE]
        try:
            default_rate = int(sd.query_devices(kind="output")["default_samplerate"])
            if default_rate not in rates:
                rates.append(default_rate)
        except Exception:
            pass
        last_error = None
        for rate in rates:
            try:
                stream = sd.OutputStream(
                    samplerate=rate,
                    channels=config.CHANNELS,
                    dtype="float32",
                    blocksize=self.blocksize,
                    latency="low",
                    callback=self._callback,
                )
                stream.start()
            except Exception as exc:  # try the device's native rate next
                last_error = exc
                continue
            self._stream = stream
            self.samplerate = rate
            self.error = None
            return True
        self.error = f"Could not open audio output: {last_error}"
        return False

    def close(self) -> None:
        stream, self._stream = self._stream, None
        if stream is not None:
            try:
                stream.stop()
                stream.close()
            except Exception:
                pass

    # ------------------------------------------------------------------- track
    def load_arrays(self, stems) -> None:
        """Load the stems (sequence of N_STEMS arrays, order = STEM_NAMES)."""
        stems = [to_stereo_float32(x) for x in stems]
        if len(stems) != N_STEMS:
            raise ValueError(f"expected {N_STEMS} stems, got {len(stems)}")
        n = max(len(x) for x in stems)
        stems = tuple(np.pad(x, ((0, n - len(x)), (0, 0))) if len(x) < n else x for x in stems)
        with self._lock:
            self._playing = False
            self._pause_pending = False
            self._track = stems
            self._variant = None
            self._last_source = None
            self._pos = 0
            self._seek_to = None
            self.finished = False
            self._applied[:] = 0.0

    def unload(self) -> None:
        with self._lock:
            self._playing = False
            self._track = None
            self._variant = None
            self._last_source = None
            self._pos = 0
            self._seek_to = None
        self.rms[:] = 0.0

    def set_variant(self, stems=None, start: int = 0) -> None:
        """Swap in pitch-shifted stems (or None for the originals) without
        touching the play position or play/pause state."""
        if stems is None:
            self._variant = None
        else:
            stems = tuple(stems)
            self._variant = (stems, int(start), int(start) + len(stems[0]))

    @property
    def track(self) -> tuple[np.ndarray, ...] | None:
        return self._track

    @property
    def has_track(self) -> bool:
        return self._track is not None

    @property
    def is_playing(self) -> bool:
        return self._playing and not self._pause_pending

    @property
    def duration(self) -> float:
        track = self._track
        return len(track[0]) / self.samplerate if track else 0.0

    @property
    def position(self) -> float:
        pending = self._seek_to
        frames = pending if pending is not None else self._pos
        return frames / self.samplerate

    # --------------------------------------------------------------- transport
    def play(self) -> None:
        if self._track is None or not self.start():
            return
        if self.finished or self._pos >= len(self._track[0]):
            self._seek_frames(0)
        self.finished = False
        self._pause_pending = False
        self._applied[N_STEMS] = 0.0          # fade in over the first block
        self._playing = True

    def pause(self) -> None:
        if self._playing:
            self._pause_pending = True       # callback fades out, then stops

    def toggle(self) -> None:
        if self.is_playing:
            self.pause()
        else:
            self.play()

    def stop(self) -> None:
        self.pause()
        self._seek_frames(0)
        self.finished = False

    def seek(self, seconds: float) -> None:
        self._seek_frames(int(seconds * self.samplerate))

    def jump(self, delta_seconds: float) -> None:
        self.seek(self.position + delta_seconds)

    def _seek_frames(self, frame: int) -> None:
        track = self._track
        if track is None:
            return
        frame = max(0, min(int(frame), len(track[0]) - 1))
        self.finished = False
        if self._playing:
            self._applied[N_STEMS] = 0.0      # tiny fade-in to avoid a click
            self._seek_to = frame
        else:
            self._pos = frame
            self._seek_to = None

    # ------------------------------------------------------------------ levels
    def target_gains(self) -> np.ndarray:
        """Effective gains: [vocals, drums, bass, other, master]."""
        g = np.empty(N_STEMS + 1, dtype=np.float32)
        group = 0.0 if self.group_mute else self.group_gain
        for k in range(N_STEMS):
            gain = 0.0 if self.stem_mute[k] else self.stem_gain[k]
            g[k] = gain * group if k in INST_STEMS else gain
        g[N_STEMS] = 0.0 if self.master_mute else self.master_gain
        return g

    def consume_peaks(self) -> np.ndarray:
        """Peak levels since the last call (so short transients are never missed)."""
        peaks = self._peak_acc.copy()
        self._peak_acc[:] = 0.0
        return peaks

    # ---------------------------------------------------------------- callback
    def _callback(self, outdata, frames, time_info, status) -> None:  # audio thread
        track = self._track
        if track is None or not self._playing:
            outdata.fill(0)
            self.rms[:] = 0.0
            return

        seek = self._seek_to
        if seek is not None:
            self._seek_to = None
            self._pos = seek
        pos = self._pos
        length = len(track[0])
        n = min(frames, length - pos)
        if n <= 0:
            outdata.fill(0)
            self.rms[:] = 0.0
            self._playing = False
            self.finished = True
            return

        target = self.target_gains()
        pausing = self._pause_pending
        if pausing:
            target[N_STEMS] = 0.0
        start = self._applied
        if np.array_equal(start, target):
            gains = [np.float32(g) for g in target]
        else:
            ramp = (np.arange(1, n + 1, dtype=np.float32) / n)[:, None]
            gains = [start[k] + (target[k] - start[k]) * ramp for k in range(N_STEMS + 1)]
        self._applied = target

        source = self._variant
        if source is not None and not (source[1] <= pos and pos + n <= source[2]):
            source = None
        blocks = self._read(source, track, pos, n)
        last = self._last_source
        if last is not source:
            if last is not None and not (last[1] <= pos and pos + n <= last[2]):
                last = None
            if last is not source:   # crossfade old -> new source over this block
                old = self._read(last, track, pos, n)
                fade = (np.arange(1, n + 1, dtype=np.float32) / n)[:, None]
                blocks = [o + (b - o) * fade for o, b in zip(old, blocks)]
            self._last_source = source

        stems = [blocks[k] * gains[k] for k in range(N_STEMS)]
        inst = stems[DRUMS] + stems[BASS] + stems[OTHER]
        mix = soft_clip((stems[VOCALS] + inst) * gains[N_STEMS])

        outdata[:n] = mix
        if n < frames:
            outdata[n:] = 0
        self._pos = pos + n

        # Meters (post-fader per stem and group, post-clip for master)
        for k, buf in enumerate((*stems, inst, mix)):
            self.rms[k] = np.sqrt(np.mean(np.square(buf), axis=0))
            np.maximum(self._peak_acc[k], np.max(np.abs(buf), axis=0), out=self._peak_acc[k])

        if pausing:
            self._playing = False
            self._pause_pending = False
        elif self._pos >= length:
            self._playing = False
            self.finished = True

    @staticmethod
    def _read(source, track, pos, n):
        if source is None:
            return [x[pos:pos + n] for x in track]
        off = pos - source[1]
        return [x[off:off + n] for x in source[0]]
