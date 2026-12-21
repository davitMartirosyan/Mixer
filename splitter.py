"""Download (yt-dlp), separate (Demucs htdemucs, two stems) and cache songs.

`SplitJob` is a QThread that takes a local file, a URL or a cached entry and
emits the two stems as NumPy arrays ready for the audio engine. The heavy
Demucs inference runs in a separate process so that Cancel can stop it
immediately and the UI thread never stalls on PyTorch.
"""
from __future__ import annotations

import hashlib
import json
import multiprocessing as mp
import os
import queue
import shutil
import subprocess
import sys
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from PySide6.QtCore import QThread, Signal

import config
from i18n import tr, tr_status

STEM_NAMES = config.STEM_NAMES
STEM_FILES = tuple(f"{name}.flac" for name in STEM_NAMES)   # vocals, drums, bass, other
META_FILE = "meta.json"
CACHE_LAYOUT = "stems_v2"     # v1 (2-stem) entries lived in "stems" and are ignored


# --------------------------------------------------------------------- ffmpeg
def find_ffmpeg() -> str | None:
    """Bundled ffmpeg from imageio-ffmpeg, falling back to a system ffmpeg."""
    try:
        import imageio_ffmpeg

        exe = imageio_ffmpeg.get_ffmpeg_exe()
        if exe and os.path.exists(exe):
            return exe
    except Exception:
        pass
    return shutil.which("ffmpeg")


def _no_window_flags() -> int:
    return getattr(subprocess, "CREATE_NO_WINDOW", 0) if sys.platform.startswith("win") else 0


def decode_audio(path: str, samplerate: int = config.SAMPLE_RATE) -> np.ndarray:
    """Decode any audio/video file to float32 stereo (frames, 2) with ffmpeg."""
    ffmpeg = find_ffmpeg()
    if ffmpeg is None:
        # Last resort for wav/flac/ogg when no ffmpeg is available at all
        import soundfile as sf

        from audio_engine import resample, to_stereo_float32

        data, rate = sf.read(path, dtype="float32", always_2d=True)
        return resample(to_stereo_float32(data), rate, samplerate)
    cmd = [ffmpeg, "-nostdin", "-v", "error", "-i", str(path), "-vn",
           "-f", "f32le", "-acodec", "pcm_f32le", "-ac", "2", "-ar", str(samplerate), "-"]
    proc = subprocess.run(cmd, capture_output=True, creationflags=_no_window_flags())
    if proc.returncode != 0 or not proc.stdout:
        msg = proc.stderr.decode(errors="replace").strip().splitlines()
        raise RuntimeError("Could not decode audio: " + (msg[-1] if msg else "unknown ffmpeg error"))
    return np.frombuffer(proc.stdout, dtype=np.float32).reshape(-1, 2).copy()


# ---------------------------------------------------------------------- cache
def file_hash(path: str | Path) -> str:
    h = hashlib.sha1()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return "f_" + h.hexdigest()[:24]


def url_key(extractor: str, video_id: str) -> str:
    return "u_" + hashlib.sha1(f"{extractor}:{video_id}".encode()).hexdigest()[:24]


@dataclass
class CacheEntry:
    key: str
    title: str
    source: str
    duration: float = 0.0
    scale: float = 1.0          # stems were divided by this to avoid clipping on disk
    created: float = 0.0
    last_used: float = 0.0
    path: Path = field(default=Path("."), repr=False)

    @property
    def stem_paths(self) -> list[Path]:
        return [self.path / f for f in STEM_FILES]


class StemCache:
    def __init__(self, root: Path | None = None):
        self.root = Path(root) if root else config.cache_dir()
        self.stems_dir = self.root / CACHE_LAYOUT
        self.legacy_dir = self.root / "stems"
        self.work_dir = self.root / "work"
        self.stems_dir.mkdir(parents=True, exist_ok=True)
        self.work_dir.mkdir(parents=True, exist_ok=True)
        self._url_index_path = self.root / "url_index_v2.json"

    # url -> key shortcut so re-pasting a link skips the network lookup
    def _url_index(self) -> dict:
        try:
            return json.loads(self._url_index_path.read_text("utf-8"))
        except Exception:
            return {}

    def key_for_url(self, url: str) -> str | None:
        return self._url_index().get(url.strip())

    def remember_url(self, url: str, key: str) -> None:
        index = self._url_index()
        index[url.strip()] = key
        try:
            self._url_index_path.write_text(json.dumps(index), "utf-8")
        except OSError:
            pass

    def get(self, key: str) -> CacheEntry | None:
        path = self.stems_dir / key
        meta_path = path / META_FILE
        if not (all((path / f).exists() for f in STEM_FILES) and meta_path.exists()):
            return None
        try:
            meta = json.loads(meta_path.read_text("utf-8"))
        except Exception:
            return None
        known = {k: meta[k] for k in ("title", "source", "duration", "scale", "created", "last_used") if k in meta}
        return CacheEntry(key=key, path=path, **{"title": key, "source": "", **known})

    def touch(self, entry: CacheEntry) -> None:
        entry.last_used = time.time()
        self._write_meta(entry.path, entry)

    def _write_meta(self, path: Path, entry: CacheEntry) -> None:
        meta = {"title": entry.title, "source": entry.source, "duration": entry.duration,
                "scale": entry.scale, "created": entry.created, "last_used": entry.last_used,
                "app_version": config.APP_VERSION, "model": config.DEMUCS_MODEL,
                "stems": list(STEM_NAMES)}
        (path / META_FILE).write_text(json.dumps(meta, indent=1), "utf-8")

    def new_work_dir(self) -> Path:
        path = self.work_dir / uuid.uuid4().hex
        path.mkdir(parents=True)
        return path

    def commit(self, work: Path, key: str, title: str, source: str, duration: float, scale: float) -> CacheEntry:
        """Move finished stems from a work folder into the cache atomically."""
        now = time.time()
        entry = CacheEntry(key=key, title=title, source=source, duration=duration, scale=scale,
                           created=now, last_used=now)
        self._write_meta(work, entry)
        final = self.stems_dir / key
        if final.exists():
            shutil.rmtree(final, ignore_errors=True)
        os.replace(work, final)
        entry.path = final
        return entry

    def recent(self, limit: int = config.RECENT_LIMIT) -> list[CacheEntry]:
        entries = [e for p in self.stems_dir.iterdir() if p.is_dir() and (e := self.get(p.name))]
        entries.sort(key=lambda e: e.last_used, reverse=True)
        return entries[:limit]

    def size_bytes(self) -> int:
        return sum(f.stat().st_size for f in self.root.rglob("*") if f.is_file())

    def clear(self) -> None:
        shutil.rmtree(self.legacy_dir, ignore_errors=True)
        for child in (self.stems_dir, self.work_dir):
            shutil.rmtree(child, ignore_errors=True)
            child.mkdir(parents=True, exist_ok=True)
        for index in (self._url_index_path, self.root / "url_index.json"):
            try:
                index.unlink()
            except OSError:
                pass

    def clean_work(self) -> None:
        """Remove leftovers from interrupted jobs."""
        for p in self.work_dir.iterdir():
            shutil.rmtree(p, ignore_errors=True)


# --------------------------------------------------------------- separation
def pick_device() -> str:
    """CUDA (NVIDIA on Windows/Linux) -> MPS (Apple Silicon) -> CPU."""
    import torch

    if torch.cuda.is_available():
        return "cuda"
    mps = getattr(torch.backends, "mps", None)
    if sys.platform == "darwin" and mps is not None and mps.is_available():
        return "mps"
    return "cpu"


class _ProgressBar:
    """Stand-in for tqdm.tqdm inside demucs.apply that reports progress to a queue."""

    def __init__(self, q, iterable, **_kwargs):
        self._q = q
        self._items = list(iterable)

    def __len__(self):
        return len(self._items)

    def __iter__(self):
        total = max(1, len(self._items))
        for k, item in enumerate(self._items):
            yield item
            self._q.put(("progress", (k + 1) / total))


def _separation_process(src: str, out_dir: str, model_name: str, q) -> None:
    """Runs in a child process: decode -> Demucs -> write vocals / drums / bass / other FLAC."""
    try:
        if sys.stderr is None:  # windowed builds have no console
            sys.stderr = open(os.devnull, "w")
        if sys.stdout is None:
            sys.stdout = open(os.devnull, "w")
        os.environ.setdefault("PYTORCH_ENABLE_MPS_FALLBACK", "1")
        # Official Demucs checkpoints are full pickles (model class + numpy objects)
        os.environ.setdefault("TORCH_FORCE_NO_WEIGHTS_ONLY_LOAD", "1")

        import soundfile as sf
        import torch
        import types

        import demucs.apply as dapply
        from demucs.pretrained import get_model

        _orig_load = torch.load

        def _full_load(*args, **kwargs):  # newer torch defaults to weights_only=True
            kwargs.setdefault("weights_only", False)
            return _orig_load(*args, **kwargs)

        torch.load = _full_load
        torch.set_num_threads(max(1, os.cpu_count() or 1))
        device = pick_device()
        q.put(("status", ("loading_model", {"device": device.upper()})))
        model = get_model(model_name)
        model.eval()

        q.put(("status", ("decoding", {})))
        wav_np = decode_audio(src, model.samplerate)
        if len(wav_np) < model.samplerate // 2:
            raise RuntimeError("The audio is too short to split.")
        wav = torch.from_numpy(wav_np.T.copy())
        ref = wav.mean(0)
        mean, std = ref.mean(), ref.std() + 1e-8
        wav = (wav - mean) / std

        dapply.tqdm = types.SimpleNamespace(tqdm=lambda it, **kw: _ProgressBar(q, it, **kw))

        def run(dev: str):
            q.put(("status", ("splitting_on", {"device": dev.upper()})))
            with torch.no_grad():
                return dapply.apply_model(model, wav[None], device=dev, shifts=1, split=True,
                                          overlap=0.25, progress=True, num_workers=0)[0]

        try:
            sources = run(device)
        except Exception:
            if device == "cpu":
                raise
            sources = run("cpu")  # GPU ran out of memory or op unsupported -> CPU

        sources = (sources * std + mean).cpu().numpy()
        names = list(model.sources)
        stems = [sources[names.index(name)].T for name in STEM_NAMES]

        # Keep headroom on disk; the engine multiplies `scale` back in on load
        peak = float(max(max(np.abs(x).max() for x in stems), 1e-9))
        scale = peak / 0.999 if peak > 0.999 else 1.0
        stems = [(x / scale).astype(np.float32) for x in stems]

        q.put(("status", ("saving_stems", {})))
        sr = model.samplerate
        for fname, data in zip(STEM_FILES, stems):
            sf.write(os.path.join(out_dir, fname), data, sr, subtype="PCM_24")
        q.put(("done", {"scale": scale, "duration": len(stems[0]) / sr}))
    except BaseException as exc:  # report everything to the parent
        q.put(("error", f"{type(exc).__name__}: {exc}"))


def self_test(report_path: str | None = None, timeout: float = 900.0) -> int:
    """Split a few seconds of generated audio through the real pipeline.

    Used by CI on the packaged app (`VocalMixer --self-test report.txt`) to prove
    that PyTorch, Demucs, the model download and the spawned worker all work.
    """
    import tempfile

    import soundfile as sf

    lines: list[str] = []
    ok = False
    try:
        tmp = Path(tempfile.mkdtemp(prefix="vm-selftest-"))
        sr = config.SAMPLE_RATE
        t = np.arange(sr * 4) / sr
        tone = 0.3 * np.sin(2 * np.pi * 220 * t) + 0.2 * np.sin(2 * np.pi * 660 * t) * (t % 0.5 < 0.25)
        src = tmp / "tone.wav"
        sf.write(src, np.stack([tone, tone], 1).astype(np.float32), sr)
        lines.append(f"ffmpeg: {find_ffmpeg()}")
        from transpose import pitch_shift

        shifted = pitch_shift(np.stack([tone, tone], 1).astype(np.float32), sr, 3)
        lines.append(f"pitch shift +3 st: {shifted.shape} rms={float(np.sqrt(np.mean(shifted ** 2))):.3f}")
        out = tmp / "out"
        out.mkdir()
        ctx = mp.get_context("spawn")
        q = ctx.Queue()
        proc = ctx.Process(target=_separation_process, args=(str(src), str(out), config.DEMUCS_MODEL, q), daemon=True)
        proc.start()
        deadline = time.time() + timeout
        while time.time() < deadline:
            try:
                kind, payload = q.get(timeout=1.0)
            except queue.Empty:
                if not proc.is_alive():
                    lines.append(f"worker exited with code {proc.exitcode}")
                    break
                continue
            if kind == "status":
                lines.append(f"status: {tr_status(payload)}")
            elif kind == "error":
                lines.append(f"ERROR: {payload}")
                break
            elif kind == "done":
                shapes = [sf.read(out / f)[0].shape for f in STEM_FILES]
                lines.append(f"done: {payload} stems={dict(zip(STEM_NAMES, shapes))}")
                ok = all(sh[0] > 0 for sh in shapes)
                break
        else:
            lines.append("ERROR: timed out")
        if proc.is_alive():
            proc.terminate()
        proc.join(timeout=5)
        shutil.rmtree(tmp, ignore_errors=True)
        from exporter import self_test_export

        ok = self_test_export(lines) and ok
    except BaseException as exc:
        lines.append(f"ERROR: {type(exc).__name__}: {exc}")
        ok = False
    lines.append("SELF-TEST PASSED" if ok else "SELF-TEST FAILED")
    text = "\n".join(lines) + "\n"
    if report_path:
        Path(report_path).write_text(text, "utf-8")
    if sys.stdout is not None:
        print(text, end="")
    return 0 if ok else 1


# ---------------------------------------------------------------------- jobs
class Cancelled(Exception):
    pass


class SplitJob(QThread):
    """Background pipeline: (download) -> (separate) -> load stems.

    kind: "file" (local path), "url" (yt-dlp link) or "cache" (cache key).
    """

    status = Signal(str)
    progress = Signal(float)          # 0..1, or -1 for indeterminate
    titleKnown = Signal(str)
    ready = Signal(object, object)   # CacheEntry, list of stem ndarrays (STEM_NAMES order)
    failed = Signal(str)
    cancelled = Signal()

    def __init__(self, kind: str, value: str, cache: StemCache, samplerate: int, parent=None):
        super().__init__(parent)
        self.kind = kind
        self.value = value
        self.cache = cache
        self.samplerate = samplerate
        self._cancel = False
        self._proc: mp.Process | None = None
        self._temp_dirs: list[Path] = []

    def _work_dir(self) -> Path:
        path = self.cache.new_work_dir()
        self._temp_dirs.append(path)
        return path

    def cancel(self) -> None:
        self._cancel = True
        proc = self._proc
        if proc is not None and proc.is_alive():
            proc.terminate()

    def _check(self) -> None:
        if self._cancel:
            raise Cancelled()

    # ------------------------------------------------------------------- run
    def run(self) -> None:
        try:
            if self.kind == "cache":
                entry = self.cache.get(self.value)
                if entry is None:
                    raise RuntimeError(tr("not_in_cache"))
            elif self.kind == "file":
                entry = self._from_file(self.value)
            else:
                entry = self._from_url(self.value)
            self._check()
            self.titleKnown.emit(entry.title)
            self.status.emit(tr("loading_stems"))
            self.progress.emit(-1)
            from audio_engine import load_stem

            stems = []
            for path in entry.stem_paths:
                stems.append(load_stem(str(path), self.samplerate, entry.scale))
                self._check()
            self.cache.touch(entry)
            self.ready.emit(entry, stems)
        except Cancelled:
            self.cancelled.emit()
        except Exception as exc:
            if self._cancel:
                self.cancelled.emit()
            else:
                self.failed.emit(str(exc) or type(exc).__name__)
        finally:
            for path in self._temp_dirs:  # committed dirs were moved, so this only hits leftovers
                if path.exists():
                    shutil.rmtree(path, ignore_errors=True)

    # ------------------------------------------------------------ local file
    def _from_file(self, path: str):
        p = Path(path)
        if not p.is_file():
            raise RuntimeError(tr("file_not_found", path=path))
        title = p.stem
        self.titleKnown.emit(title)
        self.status.emit(tr("checking_cache"))
        self.progress.emit(-1)
        key = file_hash(p)
        entry = self.cache.get(key)
        if entry:
            return entry
        work = self._work_dir()
        info = self._separate(str(p), work)
        return self.cache.commit(work, key, title, str(p), info["duration"], info["scale"])

    # ------------------------------------------------------------------- url
    def _from_url(self, url: str):
        url = url.strip()
        known = self.cache.key_for_url(url)
        if known and (entry := self.cache.get(known)):
            return entry

        import yt_dlp

        self.status.emit(tr("looking_up"))
        self.progress.emit(-1)
        work = self._work_dir()

        def hook(d):
            if self._cancel:
                raise Cancelled()
            if d.get("status") == "downloading":
                total = d.get("total_bytes") or d.get("total_bytes_estimate")
                if total:
                    self.progress.emit(min(1.0, d.get("downloaded_bytes", 0) / total))

        opts = {
            "format": "bestaudio/best",
            "outtmpl": str(work / "source.%(ext)s"),
            "noplaylist": True,
            "quiet": True,
            "no_warnings": True,
            "noprogress": True,
            "progress_hooks": [hook],
            "logger": _QuietLogger(),
        }
        ffmpeg = find_ffmpeg()
        if ffmpeg:
            opts["ffmpeg_location"] = ffmpeg

        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=False)
            if info.get("entries"):
                first = next((e for e in info["entries"] if e), None)
                if first is None:
                    raise RuntimeError(tr("no_playable"))
                info = ydl.extract_info(first.get("webpage_url") or first["url"], download=False)
            self._check()
            title = info.get("title") or url
            self.titleKnown.emit(title)
            key = url_key(info.get("extractor_key") or info.get("extractor") or "url", str(info.get("id") or url))
            entry = self.cache.get(key)
            if entry:
                self.cache.remember_url(url, key)
                return entry
            self.status.emit(tr("downloading"))
            self.progress.emit(0.0)
            info = ydl.process_ie_result(info, download=True)

        self._check()
        downloads = info.get("requested_downloads") or []
        src = downloads[0].get("filepath") if downloads else None
        if not src or not os.path.exists(src):
            files = [f for f in work.iterdir() if f.name.startswith("source.")]
            if not files:
                raise RuntimeError(tr("no_audio_file"))
            src = str(files[0])

        stems = self._work_dir()
        result = self._separate(src, stems)
        entry = self.cache.commit(stems, key, title, url, result["duration"], result["scale"])
        self.cache.remember_url(url, key)
        return entry

    # ------------------------------------------------------------ separation
    def _separate(self, src: str, out_dir: Path) -> dict:
        self._check()
        self.status.emit(tr("splitting"))
        self.progress.emit(-1)
        ctx = mp.get_context("spawn")
        q = ctx.Queue()
        proc = ctx.Process(target=_separation_process, args=(src, str(out_dir), config.DEMUCS_MODEL, q),
                           daemon=True)
        self._proc = proc
        proc.start()
        try:
            while True:
                if self._cancel:
                    raise Cancelled()
                try:
                    kind, payload = q.get(timeout=0.1)
                except queue.Empty:
                    if not proc.is_alive():
                        # Drain anything posted right before exit
                        try:
                            kind, payload = q.get(timeout=0.5)
                        except queue.Empty:
                            raise RuntimeError(tr("sep_exited", code=proc.exitcode))
                    else:
                        continue
                if kind == "status":
                    self.status.emit(tr_status(payload))
                    is_split = isinstance(payload, (tuple, list)) and payload[0] == "splitting_on"
                    self.progress.emit(0.0 if is_split else -1)
                elif kind == "progress":
                    self.progress.emit(float(payload))
                elif kind == "error":
                    raise RuntimeError(tr("sep_failed", err=payload))
                elif kind == "done":
                    return payload
        finally:
            if proc.is_alive():
                proc.terminate()
            proc.join(timeout=5)
            self._proc = None


class _QuietLogger:
    def debug(self, msg):
        pass

    def info(self, msg):
        pass

    def warning(self, msg):
        pass

    def error(self, msg):
        pass
