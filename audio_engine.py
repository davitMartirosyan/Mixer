"""Real-time two-stem mixer built on sounddevice (PortAudio).

All mixing happens inside the PortAudio callback:

    out = soft_clip((vocals * vocal_gain + inst * inst_gain) * master_gain)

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

VOCALS, INST, MASTER = 0, 1, 2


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
    """Owns the output stream and the two stems currently loaded."""

    def __init__(self, samplerate: int = config.SAMPLE_RATE, blocksize: int = 512):
        self.samplerate = samplerate
        self.blocksize = blocksize
        self.error: str | None = _SD_IMPORT_ERROR
        self._stream = None
        self._lock = threading.Lock()

        # Track data (swapped atomically as a tuple)
        self._track: tuple[np.ndarray, np.ndarray] | None = None
        self._pos = 0
        self._seek_to: int | None = None
        self._playing = False
        self._pause_pending = False
        self.finished = False

        # Mixer state written by the UI, read by the callback
        self.vocal_gain = 1.0
        self.inst_gain = 1.0
        self.master_gain = 1.0
        self.vocal_mute = False
        self.inst_mute = False
        self.vocal_solo = False
        self.inst_solo = False

        # Optional pitch-shifted copy of the stems (see transpose.py):
        # (vocals, inst, start_frame, end_frame). Outside that range the
        # originals play. Source changes are crossfaded over one block.
        self._variant: tuple[np.ndarray, np.ndarray, int, int] | None = None
        self._last_source: tuple | None = None

        # Gains actually applied on the previous block (for ramping)
        self._applied = np.zeros(3, dtype=np.float32)

        # Meter data: [strip, channel]
        self.rms = np.zeros((3, 2), dtype=np.float32)
        self._peak_acc = np.zeros((3, 2), dtype=np.float32)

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
    def load_arrays(self, vocals: np.ndarray, inst: np.ndarray) -> None:
        vocals = to_stereo_float32(vocals)
        inst = to_stereo_float32(inst)
        n = max(len(vocals), len(inst))
        if len(vocals) < n:
            vocals = np.pad(vocals, ((0, n - len(vocals)), (0, 0)))
        if len(inst) < n:
            inst = np.pad(inst, ((0, n - len(inst)), (0, 0)))
        with self._lock:
            self._playing = False
            self._pause_pending = False
            self._track = (vocals, inst)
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

    def set_variant(self, vocals: np.ndarray | None, inst: np.ndarray | None = None, start: int = 0) -> None:
        """Swap in pitch-shifted stems (or None for the originals) without
        touching the play position or play/pause state."""
        if vocals is None:
            self._variant = None
        else:
            self._variant = (vocals, inst, int(start), int(start) + len(vocals))

    def variant_covers_position(self) -> bool:
        variant = self._variant
        pos = int(self.position * self.samplerate)
        return variant is not None and variant[2] <= pos < variant[3]

    @property
    def track(self) -> tuple[np.ndarray, np.ndarray] | None:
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
        self._applied[MASTER] = 0.0          # fade in over the first block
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
            self._applied[MASTER] = 0.0      # tiny fade-in to avoid a click
            self._seek_to = frame
        else:
            self._pos = frame
            self._seek_to = None

    # ------------------------------------------------------------------ levels
    def target_gains(self) -> tuple[float, float, float]:
        any_solo = self.vocal_solo or self.inst_solo
        v_on = not self.vocal_mute and (not any_solo or self.vocal_solo)
        i_on = not self.inst_mute and (not any_solo or self.inst_solo)
        return (self.vocal_gain if v_on else 0.0,
                self.inst_gain if i_on else 0.0,
                self.master_gain)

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

        vocals, inst = track
        seek = self._seek_to
        if seek is not None:
            self._seek_to = None
            self._pos = seek
        pos = self._pos
        n = min(frames, len(vocals) - pos)
        if n <= 0:
            outdata.fill(0)
            self.rms[:] = 0.0
            self._playing = False
            self.finished = True
            return

        target = np.array(self.target_gains(), dtype=np.float32)
        pausing = self._pause_pending
        if pausing:
            target[MASTER] = 0.0
        start = self._applied
        if np.array_equal(start, target):
            gv, gi, gm = (np.float32(g) for g in target)
        else:
            ramp = (np.arange(1, n + 1, dtype=np.float32) / n)[:, None]
            gv, gi, gm = (start[k] + (target[k] - start[k]) * ramp for k in range(3))
        self._applied = target

        source = self._variant
        if source is not None and not (source[2] <= pos and pos + n <= source[3]):
            source = None
        sv, si = self._read(source, vocals, inst, pos, n)
        last = self._last_source
        if last is not source:
            if last is not None and not (last[2] <= pos and pos + n <= last[3]):
                last = None
            if last is not source:   # crossfade old -> new source over this block
                ov, oi = self._read(last, vocals, inst, pos, n)
                fade = (np.arange(1, n + 1, dtype=np.float32) / n)[:, None]
                sv = ov + (sv - ov) * fade
                si = oi + (si - oi) * fade
            self._last_source = source

        v = sv * gv
        i = si * gi
        mix = soft_clip((v + i) * gm)

        outdata[:n] = mix
        if n < frames:
            outdata[n:] = 0
        self._pos = pos + n

        # Meters (post-fader for strips, post-clip for master)
        for k, buf in ((VOCALS, v), (INST, i), (MASTER, mix)):
            self.rms[k] = np.sqrt(np.mean(np.square(buf), axis=0))
            np.maximum(self._peak_acc[k], np.max(np.abs(buf), axis=0), out=self._peak_acc[k])

        if pausing:
            self._playing = False
            self._pause_pending = False
        elif self._pos >= len(vocals):
            self._playing = False
            self.finished = True

    @staticmethod
    def _read(source, vocals, inst, pos, n):
        if source is None:
            return vocals[pos:pos + n], inst[pos:pos + n]
        off = pos - source[2]
        return source[0][off:off + n], source[1][off:off + n]
