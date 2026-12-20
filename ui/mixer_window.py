"""Main window: input bar, background split jobs, mixer strips, transport."""
from __future__ import annotations

import time
from pathlib import Path

import numpy as np
from PySide6.QtCore import QEvent, Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices, QKeySequence, QShortcut
from PySide6.QtWidgets import (QApplication, QComboBox, QFileDialog, QFrame, QHBoxLayout, QLabel,
                               QLineEdit, QMainWindow, QMessageBox, QProgressBar, QPushButton,
                               QSizePolicy, QVBoxLayout, QWidget)

import config
from audio_engine import INST, MASTER, VOCALS, AudioEngine
from splitter import SplitJob, StemCache
from transpose import MAX_SEMITONES, MIN_SEMITONES, Transposer, format_semitones
from ui.widgets import (DARK_QSS, INST_COLOR, MASTER_COLOR, VOCAL_COLOR, ChannelStrip, WaveformView,
                        compute_envelope, format_time)
from updater import UpdateChecker


_SILENCE = np.zeros((3, 2), dtype=np.float32)


def _button(text: str, name: str = "", tip: str = "") -> QPushButton:
    btn = QPushButton(text)
    if name:
        btn.setObjectName(name)
    if tip:
        btn.setToolTip(tip)
    btn.setFocusPolicy(Qt.NoFocus)          # keep Space / M for the shortcuts
    btn.setCursor(Qt.PointingHandCursor)
    return btn


class MixerWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(config.APP_NAME)
        self.setMinimumSize(900, 700)
        self.resize(1040, 720)
        self.setAcceptDrops(True)
        self.setStyleSheet(DARK_QSS)

        self.engine = AudioEngine()
        self.transposer = Transposer(self.engine, self)
        self.transposer.busyChanged.connect(self._on_key_busy)
        self.transposer.keyApplied.connect(self._update_key_ui)
        self.transposer.failed.connect(lambda msg: self._set_status(msg, error=True))
        self.cache = StemCache()
        self.cache.clean_work()
        self.job: SplitJob | None = None
        self.current_key: str | None = None
        self._last_tick = time.perf_counter()

        self._build_ui()
        self._wire_shortcuts()
        self._refresh_recent()
        self._set_track_loaded(False)

        if not self.engine.start():
            self._set_status(self.engine.error or "Audio output unavailable", error=True)

        self.meter_timer = QTimer(self)
        self.meter_timer.setTimerType(Qt.PreciseTimer)
        self.meter_timer.timeout.connect(self._tick)
        self.meter_timer.start(int(1000 / config.METER_FPS))

        self.updater = UpdateChecker(parent=self)
        self.updater.updateAvailable.connect(self._show_update)
        QTimer.singleShot(1500, self.updater.start)

    # ================================================================== layout
    def _build_ui(self) -> None:
        root = QWidget()
        root.setObjectName("root")
        self.setCentralWidget(root)
        outer = QVBoxLayout(root)
        outer.setContentsMargins(16, 14, 16, 14)
        outer.setSpacing(12)

        # --- update banner -------------------------------------------------
        self.banner = QFrame()
        self.banner.setObjectName("banner")
        bl = QHBoxLayout(self.banner)
        bl.setContentsMargins(12, 6, 8, 6)
        self.banner_label = QLabel()
        self.update_btn = _button("Update Available", "primary")
        self._update_url = ""
        self.update_btn.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(self._update_url)))
        close_btn = _button("✕", tip="Dismiss")
        close_btn.setFixedWidth(34)
        close_btn.clicked.connect(self.banner.hide)
        bl.addWidget(self.banner_label, 1)
        bl.addWidget(self.update_btn)
        bl.addWidget(close_btn)
        self.banner.hide()
        outer.addWidget(self.banner)

        # --- input bar -----------------------------------------------------
        input_panel = QFrame()
        input_panel.setObjectName("panel")
        ip = QVBoxLayout(input_panel)
        ip.setContentsMargins(14, 12, 14, 12)
        ip.setSpacing(10)

        row = QHBoxLayout()
        row.setSpacing(8)
        self.browse_btn = _button("Browse File", tip="Open an audio file (or drop one anywhere on the window)")
        self.browse_btn.clicked.connect(self._browse)
        self.url_edit = QLineEdit()
        self.url_edit.setPlaceholderText("Paste a YouTube or song link…")
        self.url_edit.setClearButtonEnabled(True)
        self.url_edit.returnPressed.connect(self._split_url)
        self.url_edit.installEventFilter(self)
        self.split_btn = _button("Split && Load", "primary")
        self.split_btn.clicked.connect(self._split_url)
        row.addWidget(self.browse_btn)
        row.addWidget(self.url_edit, 1)
        row.addWidget(self.split_btn)
        ip.addLayout(row)

        row2 = QHBoxLayout()
        row2.setSpacing(8)
        recent_lbl = QLabel("Recent")
        recent_lbl.setObjectName("hint")
        self.recent_combo = QComboBox()
        self.recent_combo.setFocusPolicy(Qt.NoFocus)
        self.recent_combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.recent_combo.setMinimumContentsLength(26)
        self.recent_combo.activated.connect(self._recent_chosen)
        self.clear_btn = _button("Clear Cache", "danger", "Delete all separated songs from the cache")
        self.clear_btn.clicked.connect(self._clear_cache)
        row2.addWidget(recent_lbl)
        row2.addWidget(self.recent_combo)
        row2.addWidget(self.clear_btn)
        row2.addStretch(1)
        ip.addLayout(row2)
        outer.addWidget(input_panel)

        # --- now playing / status -----------------------------------------
        status_row = QHBoxLayout()
        status_row.setSpacing(10)
        title_col = QVBoxLayout()
        title_col.setSpacing(2)
        self.title_label = QLabel("Drop a song to get started")
        self.title_label.setObjectName("songTitle")
        self.title_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.status_label = QLabel("Drag an audio file onto the window, or paste a link above.")
        self.status_label.setObjectName("status")
        title_col.addWidget(self.title_label)
        title_col.addWidget(self.status_label)
        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        self.progress.setFixedWidth(220)
        self.progress.hide()
        self.cancel_btn = _button("Cancel", "danger")
        self.cancel_btn.clicked.connect(self._cancel_job)
        self.cancel_btn.hide()
        status_row.addLayout(title_col, 1)
        status_row.addWidget(self.progress, 0, Qt.AlignVCenter)
        status_row.addWidget(self.cancel_btn, 0, Qt.AlignVCenter)
        outer.addLayout(status_row)

        # --- mixer -----------------------------------------------------------
        mixer = QHBoxLayout()
        mixer.setSpacing(12)
        self.vocal_strip = ChannelStrip("Vocals", VOCAL_COLOR)
        self.inst_strip = ChannelStrip("Instrumental", INST_COLOR)
        self.master_strip = ChannelStrip("Master", MASTER_COLOR, with_buttons=False)
        self.strips = {VOCALS: self.vocal_strip, INST: self.inst_strip, MASTER: self.master_strip}

        self.vocal_strip.gainChanged.connect(lambda g: setattr(self.engine, "vocal_gain", g))
        self.inst_strip.gainChanged.connect(lambda g: setattr(self.engine, "inst_gain", g))
        self.master_strip.gainChanged.connect(lambda g: setattr(self.engine, "master_gain", g))
        self.vocal_strip.muteToggled.connect(lambda on: self._set_flag("vocal_mute", on))
        self.inst_strip.muteToggled.connect(lambda on: self._set_flag("inst_mute", on))
        self.vocal_strip.soloToggled.connect(lambda on: self._set_flag("vocal_solo", on))
        self.inst_strip.soloToggled.connect(lambda on: self._set_flag("inst_solo", on))

        presets = QFrame()
        presets.setObjectName("panel")
        presets.setFixedWidth(200)
        pl = QVBoxLayout(presets)
        pl.setContentsMargins(12, 12, 12, 12)
        pl.setSpacing(8)
        ktitle = QLabel("KEY / TRANSPOSE")
        ktitle.setObjectName("stripTitle")
        ktitle.setAlignment(Qt.AlignCenter)
        pl.addWidget(ktitle)
        krow = QHBoxLayout()
        krow.setSpacing(6)
        self.key_down_btn = _button("−", "keyStep", "Key down one semitone  ( [  or  ↓ )")
        self.key_up_btn = _button("+", "keyStep", "Key up one semitone  ( ]  or  ↑ )")
        self.key_readout = _button("0 st", "keyReadout", "Click to reset to the original key")
        self.key_down_btn.clicked.connect(lambda: self.transpose_step(-1))
        self.key_up_btn.clicked.connect(lambda: self.transpose_step(1))
        self.key_readout.clicked.connect(lambda: self.transpose_to(0))
        krow.addWidget(self.key_down_btn)
        krow.addWidget(self.key_readout, 1)
        krow.addWidget(self.key_up_btn)
        pl.addLayout(krow)
        self.key_status = QLabel("")
        self.key_status.setObjectName("keyStatus")
        self.key_status.setAlignment(Qt.AlignCenter)
        self.key_status.setFixedHeight(16)
        pl.addWidget(self.key_status)
        self._spinner_frames = "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏"
        self._spinner_i = 0
        self._key_busy_msg = ""
        pl.addSpacing(6)

        ptitle = QLabel("QUICK PRESETS")
        ptitle.setObjectName("stripTitle")
        ptitle.setAlignment(Qt.AlignCenter)
        pl.addWidget(ptitle)
        self.preset_btns = {}
        for key, text, tip in (("original", "🎵  Original", "Vocals and instrumental at 100 %"),
                               ("minus", "🎤  Minus (No Vocals)", "Instrumental only – sing along"),
                               ("vocals", "🗣  Vocals Only", "Isolated vocal track")):
            btn = _button(text, "preset", tip)
            btn.setCheckable(True)
            btn.clicked.connect(lambda _=False, k=key: self.apply_preset(k))
            pl.addWidget(btn)
            self.preset_btns[key] = btn
        pl.addStretch(1)
        hint = QLabel("Space play · M mute vocals\n← → jump 5 s\n[ ] or ↓ ↑ change key\nDouble-click a fader to reset")
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        pl.addWidget(hint)

        mixer.addWidget(self.vocal_strip, 1)
        mixer.addWidget(self.inst_strip, 1)
        mixer.addWidget(self.master_strip, 1)
        mixer.addWidget(presets)
        self.mixer_area = QWidget()
        self.mixer_area.setLayout(mixer)
        self.mixer_area.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        outer.addWidget(self.mixer_area, 1)

        # --- transport -------------------------------------------------------
        transport = QFrame()
        transport.setObjectName("panel")
        tl = QVBoxLayout(transport)
        tl.setContentsMargins(14, 12, 14, 12)
        tl.setSpacing(10)
        self.waveform = WaveformView()
        self.waveform.seekRequested.connect(self._seek_fraction)
        tl.addWidget(self.waveform)

        tr = QHBoxLayout()
        tr.setSpacing(8)
        self.time_label = QLabel("0:00")
        self.time_label.setObjectName("time")
        self.time_label.setMinimumWidth(56)
        self.back_btn = _button("−5s", "transport", "Jump back 5 s  (←)")
        self.back_btn.clicked.connect(lambda: self.engine.jump(-config.SEEK_STEP_SECONDS))
        self.play_btn = _button("▶", "play", "Play / Pause  (Space)")
        self.play_btn.clicked.connect(self.toggle_play)
        self.stop_btn = _button("■", "transport", "Stop")
        self.stop_btn.clicked.connect(self.stop)
        self.fwd_btn = _button("+5s", "transport", "Jump forward 5 s  (→)")
        self.fwd_btn.clicked.connect(lambda: self.engine.jump(config.SEEK_STEP_SECONDS))
        self.total_label = QLabel("0:00")
        self.total_label.setObjectName("time")
        self.total_label.setMinimumWidth(56)
        self.total_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        tr.addWidget(self.time_label)
        tr.addStretch(1)
        for b in (self.back_btn, self.play_btn, self.stop_btn, self.fwd_btn):
            tr.addWidget(b)
        tr.addStretch(1)
        tr.addWidget(self.total_label)
        tl.addLayout(tr)
        outer.addWidget(transport)

        self.drop_panels = [input_panel, transport]

    def _wire_shortcuts(self) -> None:
        def sc(key, fn):
            s = QShortcut(QKeySequence(key), self)
            s.setContext(Qt.WindowShortcut)
            s.activated.connect(fn)

        sc(Qt.Key_Space, self.toggle_play)
        sc(Qt.Key_M, self.toggle_vocal_mute)
        sc(Qt.Key_Left, lambda: self.engine.jump(-config.SEEK_STEP_SECONDS))
        sc(Qt.Key_Right, lambda: self.engine.jump(config.SEEK_STEP_SECONDS))
        sc(QKeySequence.Open, self._browse)
        sc(Qt.Key_BracketLeft, lambda: self.transpose_step(-1))
        sc(Qt.Key_BracketRight, lambda: self.transpose_step(1))
        sc(Qt.Key_Down, lambda: self.transpose_step(-1))
        sc(Qt.Key_Up, lambda: self.transpose_step(1))

    def eventFilter(self, obj, event):
        # Escape leaves the URL box so Space / M work again
        if obj is self.url_edit and event.type() == QEvent.KeyPress and event.key() == Qt.Key_Escape:
            self.url_edit.clearFocus()
            return True
        return super().eventFilter(obj, event)

    def mousePressEvent(self, event) -> None:
        focus = QApplication.focusWidget()
        if isinstance(focus, QLineEdit):
            focus.clearFocus()
        super().mousePressEvent(event)

    # ================================================================== mixer
    def _set_flag(self, name: str, on: bool) -> None:
        setattr(self.engine, name, on)
        self._sync_preset_buttons()

    def toggle_vocal_mute(self) -> None:
        self.vocal_strip.set_muted(not self.vocal_strip.is_muted())

    def apply_preset(self, name: str) -> None:
        self.vocal_strip.set_solo(False)
        self.inst_strip.set_solo(False)
        if name == "original":
            self.vocal_strip.set_percent(100)
            self.inst_strip.set_percent(100)
            self.vocal_strip.set_muted(False)
            self.inst_strip.set_muted(False)
        elif name == "minus":
            self.inst_strip.set_percent(100)
            self.vocal_strip.set_muted(True)
            self.inst_strip.set_muted(False)
        elif name == "vocals":
            self.vocal_strip.set_percent(100)
            self.vocal_strip.set_muted(False)
            self.inst_strip.set_muted(True)
        self._sync_preset_buttons()

    def _sync_preset_buttons(self) -> None:
        v, i, _ = self.engine.target_gains()
        state = {
            "original": v == 1.0 and i == 1.0,
            "minus": v == 0.0 and i > 0.0,
            "vocals": v > 0.0 and i == 0.0,
        }
        for key, btn in self.preset_btns.items():
            btn.setChecked(state[key])

    # ============================================================== transpose
    def transpose_step(self, delta: int) -> None:
        self.transpose_to(self.transposer.semitones + delta)

    def transpose_to(self, semitones: int) -> None:
        if not self.engine.has_track:
            return
        self.transposer.request(semitones)
        self._update_key_ui()

    def _update_key_ui(self, *_args) -> None:
        st = self.transposer.semitones
        self.key_readout.setText(format_semitones(st))
        self.key_readout.setProperty("shifted", st != 0)
        self.key_readout.style().unpolish(self.key_readout)
        self.key_readout.style().polish(self.key_readout)
        loaded = self.engine.has_track
        self.key_down_btn.setEnabled(loaded and st > MIN_SEMITONES)
        self.key_up_btn.setEnabled(loaded and st < MAX_SEMITONES)
        self.key_readout.setEnabled(loaded)

    def _on_key_busy(self, busy: bool, message: str) -> None:
        self._key_busy_msg = message if busy else ""
        if not busy:
            self.key_status.setText("")

    # ============================================================== transport
    def toggle_play(self) -> None:
        if not self.engine.has_track:
            return
        if not self.engine.is_playing and not self.engine.start():
            self._set_status(self.engine.error or "Audio output unavailable", error=True)
            return
        self.engine.toggle()

    def stop(self) -> None:
        self.engine.stop()

    def _seek_fraction(self, fraction: float) -> None:
        if self.engine.has_track:
            self.engine.seek(fraction * self.engine.duration)

    def _tick(self) -> None:
        now = time.perf_counter()
        dt = min(0.1, now - self._last_tick)
        self._last_tick = now
        peaks = self.engine.consume_peaks()
        rms = self.engine.rms if self.engine.is_playing else _SILENCE
        for idx, strip in self.strips.items():
            strip.meter.update_levels(rms[idx], peaks[idx], dt)

        if self.engine.has_track:
            pos, dur = self.engine.position, self.engine.duration
            self.time_label.setText(format_time(pos))
            self.waveform.set_fraction(pos / dur if dur else 0.0)
        if self._key_busy_msg:
            self._spinner_i = (self._spinner_i + 1) % (len(self._spinner_frames) * 4)
            self.key_status.setText(f"{self._spinner_frames[self._spinner_i // 4]}  {self._key_busy_msg}")
        playing = self.engine.is_playing
        label = "❚❚" if playing else "▶"
        if self.play_btn.text() != label:
            self.play_btn.setText(label)

    # ================================================================= inputs
    def dragEnterEvent(self, event) -> None:
        if self._drop_target(event.mimeData()):
            event.acceptProposedAction()
            self._set_drop_highlight(True)
        else:
            event.ignore()

    def dragLeaveEvent(self, event) -> None:
        self._set_drop_highlight(False)

    def dropEvent(self, event) -> None:
        self._set_drop_highlight(False)
        target = self._drop_target(event.mimeData())
        if not target:
            return
        event.acceptProposedAction()
        kind, value = target
        if kind == "url":
            self.url_edit.setText(value)
        self.start_job(kind, value)

    def _drop_target(self, mime):
        if mime.hasUrls():
            for url in mime.urls():
                if url.isLocalFile():
                    path = url.toLocalFile()
                    if Path(path).suffix.lower() in config.AUDIO_EXTENSIONS:
                        return "file", path
                elif url.scheme() in ("http", "https"):
                    return "url", url.toString()
        if mime.hasText():
            text = mime.text().strip()
            if text.startswith(("http://", "https://")) and " " not in text:
                return "url", text
        return None

    def _set_drop_highlight(self, on: bool) -> None:
        for panel in self.drop_panels:
            panel.setProperty("dropActive", on)
            panel.style().unpolish(panel)
            panel.style().polish(panel)

    def _browse(self) -> None:
        if self.job is not None:
            return
        patterns = " ".join(f"*{ext}" for ext in config.AUDIO_EXTENSIONS)
        path, _ = QFileDialog.getOpenFileName(self, "Open song", str(Path.home()),
                                              f"Audio files ({patterns});;All files (*)")
        if path:
            self.start_job("file", path)

    def _split_url(self) -> None:
        url = self.url_edit.text().strip()
        if not url:
            self.url_edit.setFocus()
            return
        if not url.startswith(("http://", "https://")):
            url = "https://" + url
        self.url_edit.clearFocus()
        self.start_job("url", url)

    def _recent_chosen(self, index: int) -> None:
        key = self.recent_combo.itemData(index)
        if key and key != self.current_key:
            self.start_job("cache", key)

    def _refresh_recent(self) -> None:
        self.recent_combo.blockSignals(True)
        self.recent_combo.clear()
        entries = self.cache.recent()
        if not entries:
            self.recent_combo.addItem("No songs yet", None)
            self.recent_combo.setEnabled(False)
        else:
            self.recent_combo.setEnabled(self.job is None)
            for e in entries:
                self.recent_combo.addItem(e.title, e.key)
                self.recent_combo.setItemData(self.recent_combo.count() - 1, e.source, Qt.ToolTipRole)
            idx = self.recent_combo.findData(self.current_key)
            self.recent_combo.setCurrentIndex(max(0, idx))
        self.recent_combo.blockSignals(False)
        self.clear_btn.setEnabled(bool(entries) and self.job is None)

    def _clear_cache(self) -> None:
        try:
            size = self.cache.size_bytes() / (1024 * 1024)
        except OSError:
            size = 0
        answer = QMessageBox.question(
            self, "Clear cache",
            f"Delete all separated songs ({size:.0f} MB)?\nThey will need to be split again next time.",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if answer != QMessageBox.Yes:
            return
        self.engine.unload()
        self.transposer.clear()
        self.cache.clear()
        self.current_key = None
        self.waveform.set_envelopes(None, None, 0)
        self.title_label.setText("Drop a song to get started")
        self._set_status("Cache cleared.")
        self._set_track_loaded(False)
        self._refresh_recent()

    # =================================================================== jobs
    def start_job(self, kind: str, value: str) -> None:
        if self.job is not None:
            self._set_status("Still working on the previous song – cancel it first.", error=True)
            return
        if not self.engine.start():
            self._set_status(self.engine.error or "Audio output unavailable", error=True)
        self.engine.pause()
        job = SplitJob(kind, value, self.cache, self.engine.samplerate, self)
        job.status.connect(self._set_status)
        job.progress.connect(self._on_progress)
        job.titleKnown.connect(self.title_label.setText)
        job.ready.connect(self._on_ready)
        job.failed.connect(self._on_failed)
        job.cancelled.connect(self._on_cancelled)
        job.finished.connect(self._on_job_finished)
        self.job = job
        self._set_busy(True)
        self._set_status("Preparing…")
        job.start()

    def _cancel_job(self) -> None:
        if self.job is not None:
            self._set_status("Cancelling…")
            self.cancel_btn.setEnabled(False)
            self.job.cancel()

    def _on_progress(self, value: float) -> None:
        if value < 0:
            self.progress.setRange(0, 0)
        else:
            self.progress.setRange(0, 1000)
            self.progress.setValue(int(value * 1000))

    def _on_ready(self, entry, vocals, inst) -> None:
        self.engine.load_arrays(vocals, inst)
        self.transposer.set_track(entry.key)
        self.current_key = entry.key
        self.title_label.setText(entry.title)
        self.waveform.set_envelopes(compute_envelope(vocals), compute_envelope(inst), self.engine.duration)
        self.total_label.setText(format_time(self.engine.duration))
        self.time_label.setText("0:00")
        self._set_track_loaded(True)
        self._set_status("Ready")
        self.engine.play()

    def _on_failed(self, message: str) -> None:
        self._set_status(message, error=True)
        if not self.engine.has_track:
            self.title_label.setText("Drop a song to get started")

    def _on_cancelled(self) -> None:
        self._set_status("Cancelled.")
        if not self.engine.has_track:
            self.title_label.setText("Drop a song to get started")
        else:
            entry = self.cache.get(self.current_key) if self.current_key else None
            if entry:
                self.title_label.setText(entry.title)

    def _on_job_finished(self) -> None:
        job, self.job = self.job, None
        if job is not None:
            job.deleteLater()
        self._set_busy(False)
        self._refresh_recent()

    # ================================================================ helpers
    def _set_busy(self, busy: bool) -> None:
        self.progress.setVisible(busy)
        self.cancel_btn.setVisible(busy)
        self.cancel_btn.setEnabled(busy)
        for w in (self.browse_btn, self.split_btn, self.recent_combo, self.clear_btn):
            w.setEnabled(not busy)
        if busy:
            self.progress.setRange(0, 0)

    def _set_track_loaded(self, loaded: bool) -> None:
        for w in (self.play_btn, self.stop_btn, self.back_btn, self.fwd_btn):
            w.setEnabled(loaded)
        if hasattr(self, "transposer"):
            self._update_key_ui()
        if not loaded:
            self.total_label.setText("0:00")
            self.time_label.setText("0:00")

    def _set_status(self, text: str, error: bool = False) -> None:
        self.status_label.setText(text)
        self.status_label.setToolTip(text if error else "")
        self.status_label.setProperty("error", error)
        self.status_label.style().unpolish(self.status_label)
        self.status_label.style().polish(self.status_label)

    def _show_update(self, version: str, url: str) -> None:
        self.banner_label.setText(f"Version {version} is available (you have {config.APP_VERSION}).")
        self._update_url = url
        self.banner.show()

    def closeEvent(self, event) -> None:
        if self.job is not None:
            self.job.cancel()
            self.job.wait(5000)
        self.meter_timer.stop()
        self.transposer.shutdown()
        self.engine.close()
        if self.updater.isRunning():
            self.updater.wait(1000)
        super().closeEvent(event)
