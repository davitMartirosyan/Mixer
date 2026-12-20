"""Key / pitch transpose (±6 semitones, tempo preserved) using Spotify's pedalboard.

Shifting a whole song takes a few seconds, so a key change happens in two steps,
both on a background thread and never in the audio callback:

1. A ~20 s window around the playhead is shifted first (well under a second on
   a typical machine) and handed to the engine, so the new key is heard almost
   immediately.
2. Then the full stems are shifted and swapped in seamlessly, and the pair is
   kept in a small in-memory LRU cache keyed by (track, semitones). Key 0 is
   always the original stems and is instant.

pedalboard releases the GIL while processing, so playback and the UI stay smooth.
"""
from __future__ import annotations

import threading
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from PySide6.QtCore import QObject, Signal

MIN_SEMITONES, MAX_SEMITONES = -6, 6
WINDOW_BEFORE_S = 0.5
WINDOW_AFTER_S = 20.0
CACHE_SIZE = 4            # shifted stem pairs kept in memory (~170 MB each for a 4-min song)


def pitch_shift(data: np.ndarray, samplerate: int, semitones: int) -> np.ndarray:
    """Shift a (frames, channels) float32 array; returns the same shape."""
    from pedalboard import PitchShift

    if semitones == 0 or len(data) == 0:
        return data
    out = PitchShift(semitones=float(semitones))(np.ascontiguousarray(data.T), samplerate)
    out = np.ascontiguousarray(out.T, dtype=np.float32)
    if len(out) != len(data):  # keep sample-exact alignment with the original
        fixed = np.zeros_like(data)
        n = min(len(out), len(data))
        fixed[:n] = out[:n]
        out = fixed
    return out


def clamp_semitones(value: int) -> int:
    return max(MIN_SEMITONES, min(MAX_SEMITONES, int(value)))


def format_semitones(value: int) -> str:
    return "0 st" if value == 0 else f"{value:+d} st"


class Transposer(QObject):
    """Owns the background shifting thread and the per-key cache."""

    busyChanged = Signal(bool, str)   # busy, message
    keyApplied = Signal(int)          # semitones fully active
    failed = Signal(str)

    def __init__(self, engine, parent=None):
        super().__init__(parent)
        self.engine = engine
        self.semitones = 0
        self._track_key: str | None = None
        self._cache: OrderedDict[tuple[str, int], tuple[np.ndarray, np.ndarray]] = OrderedDict()
        self._gen = 0
        self._wake = threading.Event()
        self._lock = threading.Lock()
        self._job: tuple | None = None
        self._pool = ThreadPoolExecutor(max_workers=2)   # vocals + instrumental in parallel
        self._thread = threading.Thread(target=self._run, name="transpose", daemon=True)
        self._thread.start()

    # ------------------------------------------------------------- public API
    def set_track(self, key: str) -> None:
        """Called after a new track is loaded into the engine: back to key 0."""
        with self._lock:
            self._gen += 1
            self._job = None
            if key != self._track_key:
                self._cache = OrderedDict((k, v) for k, v in self._cache.items() if k[0] == key)
            self._track_key = key
        self.semitones = 0
        self.engine.set_variant(None)
        self.busyChanged.emit(False, "")
        self.keyApplied.emit(0)

    def clear(self) -> None:
        with self._lock:
            self._gen += 1
            self._job = None
            self._cache.clear()
            self._track_key = None
        self.semitones = 0
        self.engine.set_variant(None)
        self.busyChanged.emit(False, "")

    def step(self, delta: int) -> int:
        return self.request(self.semitones + delta)

    def request(self, semitones: int) -> int:
        semitones = clamp_semitones(semitones)
        track = self.engine.track
        if track is None or self._track_key is None:
            return self.semitones
        self.semitones = semitones
        with self._lock:
            self._gen += 1
            gen = self._gen
            self._job = None
            cached = self._cache.get((self._track_key, semitones)) if semitones else None
            if cached is not None:
                self._cache.move_to_end((self._track_key, semitones))
        if semitones == 0:
            self.engine.set_variant(None)
        elif cached is not None:
            self.engine.set_variant(*cached, start=0)
        else:
            with self._lock:
                self._job = (gen, self._track_key, semitones, track)
            self._wake.set()
            self.busyChanged.emit(True, f"Shifting to {format_semitones(semitones)}…")
            return semitones
        self.busyChanged.emit(False, "")
        self.keyApplied.emit(semitones)
        return semitones

    def shutdown(self) -> None:
        with self._lock:
            self._gen += 1
            self._job = None
        self._pool.shutdown(wait=False, cancel_futures=True)

    # ----------------------------------------------------------------- worker
    def _current(self, gen: int) -> bool:
        with self._lock:
            return gen == self._gen

    def _shift_pair(self, vocals: np.ndarray, inst: np.ndarray, semitones: int):
        sr = self.engine.samplerate
        fv = self._pool.submit(pitch_shift, vocals, sr, semitones)
        fi = self._pool.submit(pitch_shift, inst, sr, semitones)
        return fv.result(), fi.result()

    def _run(self) -> None:
        while True:
            self._wake.wait()
            self._wake.clear()
            with self._lock:
                job = self._job
            if job is None:
                continue
            gen, key, semitones, (vocals, inst) = job
            try:
                # 1) quick window around the playhead
                sr = self.engine.samplerate
                pos = int(self.engine.position * sr)
                start = max(0, pos - int(WINDOW_BEFORE_S * sr))
                end = min(len(vocals), pos + int(WINDOW_AFTER_S * sr))
                if end - start < len(vocals):
                    wv, wi = self._shift_pair(vocals[start:end], inst[start:end], semitones)
                    if not self._current(gen):
                        continue
                    self.engine.set_variant(wv, wi, start=start)
                    self.busyChanged.emit(True, f"{format_semitones(semitones)} · finishing…")

                # 2) whole song, then cache and swap in
                fv, fi = self._shift_pair(vocals, inst, semitones)
                with self._lock:
                    if self._track_key == key:
                        self._cache[(key, semitones)] = (fv, fi)
                        self._cache.move_to_end((key, semitones))
                        while len(self._cache) > CACHE_SIZE:
                            self._cache.popitem(last=False)
                    current = gen == self._gen
                    if current:
                        self._job = None
                if current:
                    self.engine.set_variant(fv, fi, start=0)
                    self.busyChanged.emit(False, "")
                    self.keyApplied.emit(semitones)
            except Exception as exc:  # pragma: no cover - surfaced in the UI
                if self._current(gen):
                    with self._lock:
                        self._job = None
                    self.busyChanged.emit(False, "")
                    self.failed.emit(f"Transpose failed: {exc}")
