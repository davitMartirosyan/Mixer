"""Main window: top bar, background split jobs, 4-stem mixer, inspector, transport."""
from __future__ import annotations

import time
from pathlib import Path

import numpy as np
from PySide6.QtCore import QEvent, QPoint, QSettings, Qt, QThread, QTimer, QUrl
from PySide6.QtGui import QAction, QActionGroup, QDesktopServices, QKeySequence, QShortcut
from PySide6.QtWidgets import (QApplication, QDialog, QFileDialog, QFrame, QHBoxLayout, QLabel, QLineEdit,
                               QMainWindow, QMenu, QMessageBox, QProgressBar, QPushButton, QSizePolicy,
                               QToolButton, QToolTip, QVBoxLayout, QWidget)

import config
from audio_engine import BASS, DRUMS, INST, INST_STEMS, MASTER, N_METERS, OTHER, VOCALS, AudioEngine
from exporter import ExportJob, ExportSettings, default_export_name, reveal_in_folder
from splitter import SplitJob, StemCache
from ui.export_dialog import ExportDialog
from transpose import MAX_SEMITONES, MIN_SEMITONES, Transposer, format_semitones
from ui.widgets import (BASS_COLOR, DRUMS_COLOR, INST_COLOR, MASTER_COLOR, OTHER_COLOR, QSS, TEXT,
                        TEXT_DIM, VOCAL_COLOR, ChannelStrip, SegmentedToggle, WaveformView,
                        compute_envelope, format_time, make_icon, ui_font)
from i18n import LANGUAGES, language, set_language, tr
from updater import UpdateChecker

_SILENCE = np.zeros((N_METERS, 2), dtype=np.float32)
SIMPLE, MULTI = 0, 1



def _button(text: str = "", name: str = "", tip: str = "", icon: str | None = None,
            icon_color: str = TEXT, icon_size: int = 18) -> QPushButton:
    btn = QPushButton(text)
    if name:
        btn.setObjectName(name)
    if tip:
        btn.setToolTip(tip)
    if icon:
        btn.setIcon(make_icon(icon, icon_color, icon_size))
        btn.setIconSize(btn.iconSize().scaled(icon_size, icon_size, Qt.IgnoreAspectRatio))
    btn.setFocusPolicy(Qt.NoFocus)          # keep Space / M for the shortcuts
    btn.setCursor(Qt.PointingHandCursor)
    return btn


def _card() -> QFrame:
    card = QFrame()
    card.setObjectName("card")
    return card


def _section(text: str) -> QLabel:
    lbl = QLabel(text.upper())
    lbl.setObjectName("section")
    return lbl


class MixerWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(config.APP_NAME)
        self.setMinimumSize(1040, 700)
        self.resize(1180, 760)
        self.setAcceptDrops(True)
        self.setStyleSheet(QSS)
        self.settings = QSettings(config.APP_ID, config.APP_ID)
        set_language(str(self.settings.value("ui/language", "en")))
        self._status: tuple = ("key", "hint_start", {}, False)

        self.engine = AudioEngine()
        self.transposer = Transposer(self.engine, self)
        self.transposer.busyChanged.connect(self._on_key_busy)
        self.transposer.keyApplied.connect(self._update_key_ui)
        self.transposer.failed.connect(lambda msg: self._set_status(msg, error=True))
        self.cache = StemCache()
        self.cache.clean_work()
        self.job: SplitJob | None = None
        self.export_job: ExportJob | None = None
        self._export_path: str | None = None
        self.current_key: str | None = None
        self._last_tick = time.perf_counter()
        self._spinner = "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏"
        self._spinner_i = 0
        self._key_busy_msg = ""
        self._syncing = False
        self.mode = SIMPLE

        self._build_ui()
        self.retranslate()
        self._wire_shortcuts()
        self._refresh_recent()
        self._set_track_loaded(False)
        try:
            saved_mode = int(self.settings.value("mixer/mode", SIMPLE))
        except (TypeError, ValueError):
            saved_mode = SIMPLE
        self._apply_mode(saved_mode, remember=False)

        if not self.engine.start():
            self._audio_error()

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
        outer.setContentsMargins(20, 18, 20, 18)
        outer.setSpacing(14)

        outer.addWidget(self._build_banner())
        outer.addLayout(self._build_top_bar())
        outer.addLayout(self._build_status_row())

        body = QHBoxLayout()
        body.setSpacing(14)
        body.addWidget(self._build_mixer(), 1)
        body.addWidget(self._build_inspector())
        outer.addLayout(body, 1)
        outer.addWidget(self._build_transport())

    def _build_banner(self) -> QFrame:
        self.banner = QFrame()
        self.banner.setObjectName("banner")
        bl = QHBoxLayout(self.banner)
        bl.setContentsMargins(14, 6, 8, 6)
        self.banner_label = QLabel()
        self.update_btn = _button("", "primary")
        self._update_url = ""
        self.update_btn.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(self._update_url)))
        self.banner_close = close_btn = _button("✕")
        close_btn.clicked.connect(self.banner.hide)
        self._update_info: tuple[str, str] | None = None
        bl.addWidget(self.banner_label, 1)
        bl.addWidget(self.update_btn)
        bl.addWidget(close_btn)
        self.banner.hide()
        return self.banner

    def _build_top_bar(self) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(10)

        self.url_pill = QFrame()
        self.url_pill.setObjectName("urlPill")
        pl = QHBoxLayout(self.url_pill)
        pl.setContentsMargins(12, 2, 4, 2)
        pl.setSpacing(6)
        link_icon = QLabel()
        link_icon.setPixmap(make_icon("link", TEXT_DIM, 16).pixmap(16, 16))
        self.url_edit = QLineEdit()
        self.url_edit.setClearButtonEnabled(True)
        self.url_edit.returnPressed.connect(self._split_url)
        self.url_edit.installEventFilter(self)
        self.browse_btn = _button("", icon="folder",
                                  icon_color=TEXT_DIM, icon_size=16)
        self.browse_btn.clicked.connect(self._browse)
        pl.addWidget(link_icon)
        pl.addWidget(self.url_edit, 1)
        pl.addWidget(self.browse_btn)

        self.split_btn = _button("", "primary")
        self.split_btn.clicked.connect(self._split_url)

        self.recent_btn = QToolButton()
        self.recent_btn.setObjectName("ghost")
        self.recent_btn.setIcon(make_icon("clock", TEXT_DIM, 16))
        self.recent_btn.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.recent_btn.setPopupMode(QToolButton.InstantPopup)
        self.recent_btn.setCursor(Qt.PointingHandCursor)
        self.recent_btn.setFocusPolicy(Qt.NoFocus)
        self.recent_menu = QMenu(self.recent_btn)
        self.recent_btn.setMenu(self.recent_menu)

        self.lang_btn = QToolButton()
        self.lang_btn.setObjectName("ghost")
        self.lang_btn.setPopupMode(QToolButton.InstantPopup)
        self.lang_btn.setCursor(Qt.PointingHandCursor)
        self.lang_btn.setFocusPolicy(Qt.NoFocus)
        self.lang_menu = QMenu(self.lang_btn)
        self.lang_group = QActionGroup(self)
        self.lang_group.setExclusive(True)
        for code, name in LANGUAGES.items():
            act = QAction(name, self, checkable=True)
            act.setData(code)
            act.setChecked(code == language())
            act.triggered.connect(lambda _=False, c=code: self.set_ui_language(c))
            self.lang_group.addAction(act)
            self.lang_menu.addAction(act)
        self.lang_btn.setMenu(self.lang_menu)

        self.help_btn = _button("?", "round")
        self.help_btn.clicked.connect(
            lambda: QToolTip.showText(self.help_btn.mapToGlobal(QPoint(-300, 40)), tr("shortcuts_html"),
                                      self.help_btn))

        row.addWidget(self.url_pill, 1)
        row.addWidget(self.split_btn)
        row.addWidget(self.recent_btn)
        row.addWidget(self.lang_btn)
        row.addWidget(self.help_btn)
        return row

    def _build_status_row(self) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(12)
        col = QVBoxLayout()
        col.setSpacing(2)
        self.title_label = QLabel()
        self._title: str | None = None
        self.title_label.setObjectName("h1")
        self.title_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.status_label = QLabel()
        self.status_label.setObjectName("status")
        # long messages (e.g. an export path) must never widen the window
        self.status_label.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        col.addWidget(self.title_label)
        col.addWidget(self.status_label)
        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        self.progress.setFixedWidth(180)
        self.progress.hide()
        self.cancel_btn = _button("", "danger")
        self.cancel_btn.clicked.connect(self._cancel_job)
        self.cancel_btn.hide()
        self.reveal_btn = _button("", "ghost", icon="folder", icon_color=TEXT_DIM, icon_size=16)
        self.reveal_btn.clicked.connect(self._reveal_export)
        self.reveal_btn.hide()
        row.addLayout(col, 1)
        row.addWidget(self.reveal_btn, 0, Qt.AlignVCenter)
        row.addWidget(self.progress, 0, Qt.AlignVCenter)
        row.addWidget(self.cancel_btn, 0, Qt.AlignVCenter)
        return row

    def _build_mixer(self) -> QFrame:
        self.mixer_card = _card()
        lay = QVBoxLayout(self.mixer_card)
        lay.setContentsMargins(18, 14, 18, 14)
        lay.setSpacing(10)

        head = QHBoxLayout()
        self.mixer_title = _section("")
        head.addWidget(self.mixer_title)
        head.addStretch(1)
        self.mode_toggle = SegmentedToggle(["Simple", "4 Stems"])  # retranslated below
        self.mode_toggle.currentChanged.connect(self._apply_mode)
        head.addWidget(self.mode_toggle)
        lay.addLayout(head)

        self.strips = {
            VOCALS: ChannelStrip("Vocals", VOCAL_COLOR),
            INST: ChannelStrip("Instrumental", INST_COLOR),
            DRUMS: ChannelStrip("Drums", DRUMS_COLOR),
            BASS: ChannelStrip("Bass", BASS_COLOR),
            OTHER: ChannelStrip("Other", OTHER_COLOR),
            MASTER: ChannelStrip("Master", MASTER_COLOR),
        }
        self.strips[INST].setFixedWidth(112)
        for idx, strip in self.strips.items():
            strip.gainChanged.connect(lambda g, i=idx: self._on_gain(i, g))
            strip.muteToggled.connect(lambda on, i=idx: self._on_mute(i, on))

        strips_row = QHBoxLayout()
        strips_row.setSpacing(6)
        strips_row.addStretch(1)
        for idx in (VOCALS, INST, DRUMS, BASS, OTHER):
            strips_row.addWidget(self.strips[idx])
        divider = QFrame()
        divider.setObjectName("divider")
        divider.setFixedWidth(1)
        strips_row.addSpacing(10)
        strips_row.addWidget(divider)
        strips_row.addSpacing(10)
        strips_row.addWidget(self.strips[MASTER])
        strips_row.addStretch(1)
        lay.addLayout(strips_row, 1)
        self.drop_cards = [self.mixer_card]
        return self.mixer_card

    def _build_inspector(self) -> QWidget:
        col = QWidget()
        col.setFixedWidth(250)
        cl = QVBoxLayout(col)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.setSpacing(14)

        key_card = _card()
        kl = QVBoxLayout(key_card)
        kl.setContentsMargins(16, 14, 16, 14)
        kl.setSpacing(10)
        self.key_title = _section("")
        kl.addWidget(self.key_title)
        stepper = QFrame()
        stepper.setObjectName("stepper")
        sl = QHBoxLayout(stepper)
        sl.setContentsMargins(4, 4, 4, 4)
        sl.setSpacing(4)
        self.key_down_btn = _button("−")
        self.key_up_btn = _button("+")
        self.key_readout = _button("", "keyReadout")
        self.key_readout.setFont(ui_font(None, None, tabular=True))
        self.key_down_btn.clicked.connect(lambda: self.transpose_step(-1))
        self.key_up_btn.clicked.connect(lambda: self.transpose_step(1))
        self.key_readout.clicked.connect(lambda: self.transpose_to(0))
        sl.addWidget(self.key_down_btn)
        sl.addWidget(self.key_readout, 1)
        sl.addWidget(self.key_up_btn)
        kl.addWidget(stepper)
        self.key_status = QLabel()
        self.key_status.setObjectName("muted")
        self.key_status.setFixedHeight(16)
        kl.addWidget(self.key_status)
        cl.addWidget(key_card)

        presets_card = _card()
        pl = QVBoxLayout(presets_card)
        pl.setContentsMargins(16, 14, 16, 14)
        pl.setSpacing(8)
        self.presets_title = _section("")
        pl.addWidget(self.presets_title)
        self.preset_btns = {}
        for key in ("original", "minus", "vocals"):
            btn = _button("", "preset")
            btn.setCheckable(True)
            btn.clicked.connect(lambda _=False, k=key: self.apply_preset(k))
            pl.addWidget(btn)
            self.preset_btns[key] = btn
        cl.addWidget(presets_card)
        cl.addStretch(1)
        return col

    def _build_transport(self) -> QFrame:
        card = _card()
        tl = QVBoxLayout(card)
        tl.setContentsMargins(18, 14, 18, 12)
        tl.setSpacing(8)
        self.waveform = WaveformView()
        self.waveform.seekRequested.connect(self._seek_fraction)
        tl.addWidget(self.waveform)

        tr = QHBoxLayout()
        tr.setSpacing(6)
        self.time_label = QLabel("0:00")
        self.time_label.setObjectName("time")
        self.time_label.setFont(ui_font(None, None, tabular=True))
        self.time_label.setMinimumWidth(64)
        self.total_label = QLabel("0:00")
        self.total_label.setObjectName("time")
        self.total_label.setFont(ui_font(None, None, tabular=True))
        self.total_label.setMinimumWidth(64)
        self.total_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.stop_btn = _button(name="icon", icon="stop", icon_color=TEXT_DIM, icon_size=18)
        self.back_btn = _button(name="icon", icon="back5", icon_color=TEXT_DIM, icon_size=22)
        self.play_btn = _button(name="play", icon="play", icon_color="#FFFFFF",
                                icon_size=22)
        self.fwd_btn = _button(name="icon", icon="fwd5", icon_color=TEXT_DIM, icon_size=22)
        self._play_icon = make_icon("play", "#FFFFFF", 22)
        self._pause_icon = make_icon("pause", "#FFFFFF", 22)
        self._showing_pause = False
        self.stop_btn.clicked.connect(self.stop)
        self.back_btn.clicked.connect(lambda: self._jump(-config.SEEK_STEP_SECONDS))
        self.play_btn.clicked.connect(self.toggle_play)
        self.fwd_btn.clicked.connect(lambda: self._jump(config.SEEK_STEP_SECONDS))
        tr.addWidget(self.time_label)
        tr.addStretch(1)
        tr.addWidget(self.stop_btn)
        tr.addWidget(self.back_btn)
        tr.addSpacing(6)
        tr.addWidget(self.play_btn)
        tr.addSpacing(6)
        tr.addWidget(self.fwd_btn)
        tr.addSpacing(42)                 # balances the stop button so play sits centred
        tr.addStretch(1)
        tr.addWidget(self.total_label)
        tr.addSpacing(10)
        self.export_btn = _button("", "ghost", icon="export", icon_color=TEXT, icon_size=16)
        self.export_btn.clicked.connect(self.open_export)
        tr.addWidget(self.export_btn)
        tl.addLayout(tr)
        return card

    # ============================================================== language
    def set_ui_language(self, code: str) -> None:
        code = set_language(code)
        self.settings.setValue("ui/language", code)
        for act in self.lang_group.actions():
            act.setChecked(act.data() == code)
        self.retranslate()

    def retranslate(self) -> None:
        self.lang_btn.setText("EN" if language() == "en" else "ՀԱՅ")
        self.lang_btn.setToolTip(tr("language"))
        self.url_edit.setPlaceholderText(tr("url_placeholder"))
        self.browse_btn.setText(tr("open_file"))
        self.browse_btn.setToolTip(tr("open_file_tip"))
        self.split_btn.setText(tr("split"))
        self.split_btn.setToolTip(tr("split_tip"))
        self.recent_btn.setText(tr("recent"))
        self.help_btn.setToolTip(tr("shortcuts_html"))
        self.cancel_btn.setText(tr("cancel"))
        self.update_btn.setText(tr("update_available"))
        self.banner_close.setToolTip(tr("dismiss"))
        if self._update_info:
            self._show_update(*self._update_info)
        self.mixer_title.setText(tr("mixer").upper())
        self.mode_toggle.set_options([tr("simple"), tr("four_stems")])
        for idx, key in ((VOCALS, "vocals"), (INST, "instrumental"), (DRUMS, "drums"), (BASS, "bass"),
                         (OTHER, "other"), (MASTER, "master")):
            self.strips[idx].set_title(tr(key))
        self.key_title.setText(tr("key_title").upper())
        self.key_down_btn.setToolTip(tr("key_down_tip"))
        self.key_up_btn.setToolTip(tr("key_up_tip"))
        self.key_readout.setToolTip(tr("key_reset_tip"))
        if not self._key_busy_msg:
            self.key_status.setText(tr("tempo_same"))
        self.presets_title.setText(tr("presets").upper())
        for key, btn in self.preset_btns.items():
            btn.setText(tr(f"preset_{key}"))
            btn.setToolTip(tr(f"preset_{key}_tip"))
        self.stop_btn.setToolTip(tr("stop"))
        self.back_btn.setToolTip(tr("back5"))
        self.fwd_btn.setToolTip(tr("fwd5"))
        self.play_btn.setToolTip(tr("play_pause"))
        self.export_btn.setText(tr("export_btn"))
        self.export_btn.setToolTip(tr("export_tip"))
        self.reveal_btn.setText(tr("show_in_folder"))
        self.title_label.setText(self._title or tr("no_song"))
        self._render_status()
        self._update_key_ui()
        self._refresh_recent()
        self.waveform.update()

    def _wire_shortcuts(self) -> None:
        def sc(key, fn):
            s = QShortcut(QKeySequence(key), self)
            s.setContext(Qt.WindowShortcut)
            s.activated.connect(fn)

        sc(Qt.Key_Space, self.toggle_play)
        sc(Qt.Key_M, self.toggle_vocal_mute)
        sc(Qt.Key_Left, lambda: self._jump(-config.SEEK_STEP_SECONDS))
        sc(Qt.Key_Right, lambda: self._jump(config.SEEK_STEP_SECONDS))
        sc(QKeySequence.Open, self._browse)
        sc(Qt.Key_BracketLeft, lambda: self.transpose_step(-1))
        sc(Qt.Key_BracketRight, lambda: self.transpose_step(1))
        sc(Qt.Key_Down, lambda: self.transpose_step(-1))
        sc(Qt.Key_Up, lambda: self.transpose_step(1))

    def eventFilter(self, obj, event):
        if obj is self.url_edit:
            if event.type() == QEvent.KeyPress and event.key() == Qt.Key_Escape:
                self.url_edit.clearFocus()
                return True
            if event.type() in (QEvent.FocusIn, QEvent.FocusOut):
                self.url_pill.setProperty("focus", event.type() == QEvent.FocusIn)
                self._repolish(self.url_pill)
        return super().eventFilter(obj, event)

    def mousePressEvent(self, event) -> None:
        focus = QApplication.focusWidget()
        if isinstance(focus, QLineEdit):
            focus.clearFocus()
        super().mousePressEvent(event)

    @staticmethod
    def _repolish(widget) -> None:
        widget.style().unpolish(widget)
        widget.style().polish(widget)

    # ================================================================== mixer
    def _on_gain(self, idx: int, gain: float) -> None:
        if idx == MASTER:
            self.engine.master_gain = gain
        elif idx == INST:
            self.engine.group_gain = gain
        else:
            self.engine.stem_gain[idx] = gain
        if not self._syncing:
            self._sync_preset_buttons()

    def _on_mute(self, idx: int, on: bool) -> None:
        if idx == MASTER:
            self.engine.master_mute = on
        elif idx == INST:
            self.engine.group_mute = on
        else:
            self.engine.stem_mute[idx] = on
        if not self._syncing:
            self._sync_preset_buttons()

    def toggle_vocal_mute(self) -> None:
        strip = self.strips[VOCALS]
        strip.set_muted(not strip.is_muted())

    def _apply_mode(self, mode: int, remember: bool = True) -> None:
        """Switch Simple <-> 4 Stems without changing what you hear."""
        mode = MULTI if mode == MULTI else SIMPLE
        inst = self.strips[INST]
        self._syncing = True
        if mode == MULTI:
            # Fold the Instrumental group fader and mute into the three stems
            group = inst.percent()
            for idx in INST_STEMS:
                s = self.strips[idx]
                s.set_percent(min(150, round(s.percent() * group / 100)))
                if inst.is_muted():
                    s.set_muted(True)
            inst.set_percent(100)
            inst.set_muted(False)
        elif all(self.strips[i].is_muted() for i in INST_STEMS):
            # All three muted reads as the Instrumental group being muted
            for i in INST_STEMS:
                self.strips[i].set_muted(False)
            inst.set_muted(True)
        self._syncing = False
        inst.setVisible(mode == SIMPLE)
        for idx in INST_STEMS:
            self.strips[idx].setVisible(mode == MULTI)
        self.mode_toggle.setCurrentIndex(mode, emit=False)
        self.mode = mode
        if remember:
            self.settings.setValue("mixer/mode", mode)
        self._sync_preset_buttons()

    def apply_preset(self, name: str) -> None:
        self._syncing = True
        vocals, inst = self.strips[VOCALS], self.strips[INST]
        stems = [self.strips[i] for i in INST_STEMS]
        if name == "original":
            for s in (vocals, inst, *stems):
                s.set_percent(100)
                s.set_muted(False)
        elif name == "minus":
            vocals.set_muted(True)
            for s in (inst, *stems):
                s.set_percent(100)
                s.set_muted(False)
        elif name == "vocals":
            vocals.set_percent(100)
            vocals.set_muted(False)
            if self.mode == SIMPLE:
                inst.set_muted(True)
                for s in stems:
                    s.set_muted(False)
            else:
                inst.set_muted(False)
                for s in stems:
                    s.set_muted(True)
        self._syncing = False
        self._sync_preset_buttons()

    def _sync_preset_buttons(self) -> None:
        g = self.engine.target_gains()
        v, inst = g[VOCALS], [g[i] for i in INST_STEMS]
        state = {
            "original": v == 1.0 and all(x == 1.0 for x in inst),
            "minus": v == 0.0 and all(x > 0.0 for x in inst),
            "vocals": v > 0.0 and all(x == 0.0 for x in inst),
        }
        for key, btn in self.preset_btns.items():
            btn.setChecked(bool(state[key]))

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
        self._repolish(self.key_readout)
        loaded = self.engine.has_track
        self.key_down_btn.setEnabled(loaded and st > MIN_SEMITONES)
        self.key_up_btn.setEnabled(loaded and st < MAX_SEMITONES)
        self.key_readout.setEnabled(loaded)

    def _on_key_busy(self, busy: bool, message: str) -> None:
        self._key_busy_msg = message if busy else ""
        self.key_status.setObjectName("keyStatus" if busy else "muted")
        if not busy:
            self.key_status.setText(tr("tempo_same"))
        self._repolish(self.key_status)

    # ============================================================== transport
    def toggle_play(self) -> None:
        if not self.engine.has_track:
            return
        if not self.engine.is_playing and not self.engine.start():
            self._audio_error()
            return
        self.engine.toggle()

    def stop(self) -> None:
        self.engine.stop()

    def _jump(self, delta: float) -> None:
        if self.engine.has_track:
            self.engine.jump(delta)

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
            if strip.isVisible():
                strip.meter.update_levels(rms[idx], peaks[idx], dt)

        if self.engine.has_track:
            pos, dur = self.engine.position, self.engine.duration
            self.time_label.setText(format_time(pos))
            self.waveform.set_fraction(pos / dur if dur else 0.0)
        if self._key_busy_msg:
            self._spinner_i = (self._spinner_i + 1) % (len(self._spinner) * 4)
            self.key_status.setText(f"{self._spinner[self._spinner_i // 4]}  {self._key_busy_msg}")
        playing = self.engine.is_playing
        if playing != self._showing_pause:
            self._showing_pause = playing
            self.play_btn.setIcon(self._pause_icon if playing else self._play_icon)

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
        for card in self.drop_cards:
            card.setProperty("dropActive", on)
            self._repolish(card)

    def _browse(self) -> None:
        if self.job is not None:
            return
        patterns = " ".join(f"*{ext}" for ext in config.AUDIO_EXTENSIONS)
        path, _ = QFileDialog.getOpenFileName(self, tr("open_song"), str(Path.home()),
                                              f"{tr('audio_files')} ({patterns});;{tr('all_files')} (*)")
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

    def _refresh_recent(self) -> None:
        menu = self.recent_menu
        menu.clear()
        entries = self.cache.recent()
        if not entries:
            act = menu.addAction(tr("no_songs"))
            act.setEnabled(False)
        for e in entries:
            label = e.title if len(e.title) <= 60 else e.title[:57] + "…"
            act = menu.addAction(("●  " if e.key == self.current_key else "     ") + label)
            act.setToolTip(e.source)
            act.triggered.connect(lambda _=False, k=e.key: self._recent_chosen(k))
        menu.addSeparator()
        clear = menu.addAction(tr("clear_cache_menu"))
        clear.setEnabled(bool(entries) and self.job is None)
        clear.triggered.connect(self._clear_cache)
        self.recent_btn.setEnabled(self.job is None)

    def _recent_chosen(self, key: str) -> None:
        if key and key != self.current_key:
            self.start_job("cache", key)

    def _clear_cache(self) -> None:
        try:
            size = self.cache.size_bytes() / (1024 * 1024)
        except OSError:
            size = 0
        answer = QMessageBox.question(
            self, tr("clear_cache_title"), tr("clear_cache_body", size=f"{size:.0f}"),
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if answer != QMessageBox.Yes:
            return
        self.engine.unload()
        self.transposer.clear()
        self.cache.clear()
        self.current_key = None
        self.waveform.set_envelope(None, 0)
        self._set_title(None)
        self._status_key("cache_cleared")
        self._set_track_loaded(False)
        self._refresh_recent()

    # =================================================================== jobs
    def start_job(self, kind: str, value: str) -> None:
        if self.job is not None:
            self._status_key("busy", error=True)
            return
        if not self.engine.start():
            self._audio_error()
        self.engine.pause()
        job = SplitJob(kind, value, self.cache, self.engine.samplerate, self)
        job.status.connect(self._set_status)
        job.progress.connect(self._on_progress)
        job.titleKnown.connect(self._set_title)
        job.ready.connect(self._on_ready)
        job.failed.connect(self._on_failed)
        job.cancelled.connect(self._on_cancelled)
        job.finished.connect(self._on_job_finished)
        self.job = job
        self._set_busy(True)
        self._status_key("preparing")
        job.start()

    def _cancel_job(self) -> None:
        if self.job is not None:
            self._status_key("cancelling")
            self.cancel_btn.setEnabled(False)
            self.job.cancel()

    def _on_progress(self, value: float) -> None:
        if value < 0:
            self.progress.setRange(0, 0)
        else:
            self.progress.setRange(0, 1000)
            self.progress.setValue(int(value * 1000))

    def _on_ready(self, entry, stems) -> None:
        self.engine.load_arrays(stems)
        self.transposer.set_track(entry.key)
        self.current_key = entry.key
        self._set_title(entry.title)
        mix = stems[0] + stems[1] + stems[2] + stems[3]
        self.waveform.set_envelope(compute_envelope(mix), self.engine.duration)
        self.total_label.setText(format_time(self.engine.duration))
        self.time_label.setText("0:00")
        self._set_track_loaded(True)
        self._status_key("ready")
        self.engine.play()

    def _on_failed(self, message: str) -> None:
        self._set_status(message, error=True)
        if not self.engine.has_track:
            self._set_title(None)

    def _on_cancelled(self) -> None:
        self._status_key("cancelled")
        entry = self.cache.get(self.current_key) if self.current_key else None
        self._set_title(entry.title if entry and self.engine.has_track else None)

    def _on_job_finished(self) -> None:
        job, self.job = self.job, None
        if job is not None:
            job.deleteLater()
        self._set_busy(False)
        self._refresh_recent()

    # ================================================================= export
    def _export_summary(self, gains, semitones: int) -> list[tuple[str, str]]:
        names = []
        if self.mode == SIMPLE:
            if gains[VOCALS] == 0:
                names.append(tr("vocals"))
            if all(gains[k] == 0 for k in INST_STEMS):
                names.append(tr("instrumental"))
        else:
            for idx, key in ((VOCALS, "vocals"), (DRUMS, "drums"), (BASS, "bass"), (OTHER, "other")):
                if gains[idx] == 0:
                    names.append(tr(key))
        if gains[-1] == 0:
            names.append(tr("master"))
        return [
            (tr("summary_mode"), tr("simple") if self.mode == SIMPLE else tr("four_stems")),
            (tr("summary_key"), format_semitones(semitones) if semitones else tr("key_original")),
            (tr("summary_muted"), ", ".join(names) or tr("summary_none")),
        ]

    def open_export(self) -> None:
        track = self.engine.track
        if track is None or self.export_job is not None:
            return
        gains = self.engine.target_gains()          # mode, faders and mutes, as heard
        semitones = self.transposer.semitones
        dialog = ExportDialog(
            self,
            name=default_export_name(self._title, vocals_silent=gains[VOCALS] == 0),
            folder=str(self.settings.value("export/folder", "") or ""),
            fmt=str(self.settings.value("export/format", "mp3")),
            summary=self._export_summary(gains, semitones),
        )
        if dialog.exec() != QDialog.Accepted:
            return
        self.settings.setValue("export/folder", dialog.folder)
        self.settings.setValue("export/format", dialog.fmt)
        settings = ExportSettings(
            stems=track, gains=gains.copy(), semitones=semitones, samplerate=self.engine.samplerate,
            path=dialog.path, fmt=dialog.fmt,
            shifted=self.transposer.cached(semitones) if semitones else None,
            extra={"title": self._title},
        )
        job = ExportJob(settings, self)
        job.progress.connect(self._on_export_progress)
        job.succeeded.connect(self._on_export_done)
        job.failed.connect(self._on_export_failed)
        job.cancelled.connect(lambda: self._status_key("export_cancelled"))
        job.finished.connect(self._on_export_finished)
        self.export_job = job
        self.export_btn.setEnabled(False)
        self._status_key("exporting", pct=0)
        job.start(QThread.LowPriority)

    def _on_export_progress(self, value: float) -> None:
        if self.job is None:                         # a running split owns the status line
            self._status_key("exporting", pct=int(round(value * 100)))

    def _on_export_done(self, path: str) -> None:
        self._export_path = path
        self._status_key("export_done", path=path)
        self.reveal_btn.show()

    def _on_export_failed(self, message: str) -> None:
        self._status_key("export_failed_title", error=True)
        box = QMessageBox(QMessageBox.Critical, tr("export_failed_title"), tr("export_failed", err=message),
                          QMessageBox.Ok, self)
        box.setStyleSheet(self.styleSheet())
        box.exec()

    def _on_export_finished(self) -> None:
        job, self.export_job = self.export_job, None
        if job is not None:
            job.deleteLater()
        self.export_btn.setEnabled(self.engine.has_track)

    def _reveal_export(self) -> None:
        if self._export_path:
            reveal_in_folder(self._export_path)

    # ================================================================ helpers
    def _set_busy(self, busy: bool) -> None:
        self.progress.setVisible(busy)
        self.cancel_btn.setVisible(busy)
        self.cancel_btn.setEnabled(busy)
        for w in (self.browse_btn, self.split_btn, self.recent_btn):
            w.setEnabled(not busy)
        if busy:
            self.progress.setRange(0, 0)

    def _set_track_loaded(self, loaded: bool) -> None:
        for w in (self.play_btn, self.stop_btn, self.back_btn, self.fwd_btn):
            w.setEnabled(loaded)
        self.export_btn.setEnabled(loaded and self.export_job is None)
        self._update_key_ui()
        if not loaded:
            self.total_label.setText("0:00")
            self.time_label.setText("0:00")

    def _set_status(self, text: str, error: bool = False) -> None:
        """Show already-translated (or raw) text."""
        self.reveal_btn.hide()
        self._status = ("text", text, {}, error)
        self._render_status()

    def _status_key(self, key: str, error: bool = False, **fields) -> None:
        """Show a translatable message (re-rendered when the language changes)."""
        if key != "export_done":
            self.reveal_btn.hide()
        self._status = ("key", key, fields, error)
        self._render_status()

    def _render_status(self) -> None:
        kind, value, fields, error = self._status
        text = tr(value, **fields) if kind == "key" else value
        self.status_label.setText(text)
        self.status_label.setToolTip(text if error or value == "export_done" else "")
        self.status_label.setProperty("error", error)
        self._repolish(self.status_label)

    def _audio_error(self) -> None:
        err = self.engine.error or ""
        if err.startswith("Could not open audio output: "):
            self._status_key("audio_open_failed", error=True, err=err.split(": ", 1)[1])
        else:
            self._status_key("audio_unavailable", error=True)

    def _set_title(self, title: str | None) -> None:
        self._title = title
        self.title_label.setText(title or tr("no_song"))

    def _show_update(self, version: str, url: str) -> None:
        self._update_info = (version, url)
        self.banner_label.setText(tr("update_text", version=version, current=config.APP_VERSION))
        self._update_url = url
        self.banner.show()

    def closeEvent(self, event) -> None:
        if self.job is not None:
            self.job.cancel()
            self.job.wait(5000)
        self.meter_timer.stop()
        if self.export_job is not None:
            self.export_job.cancel()
            self.export_job.wait(10000)
        self.transposer.shutdown()
        self.engine.close()
        if self.updater.isRunning():
            self.updater.wait(1000)
        super().closeEvent(event)
