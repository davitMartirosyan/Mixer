"""The dark "Export Mix" dialog: file name, destination folder, format, summary."""
from __future__ import annotations

import os
from pathlib import Path

from PySide6.QtCore import QStandardPaths, Qt
from PySide6.QtWidgets import (QDialog, QFileDialog, QFrame, QHBoxLayout, QLabel, QLineEdit,
                               QMessageBox, QPushButton, QVBoxLayout)

from exporter import FORMAT_MP3, FORMAT_WAV, sanitize_filename
from i18n import tr
from ui.widgets import QSS, SegmentedToggle, make_icon

FORMATS = (FORMAT_MP3, FORMAT_WAV)


def default_folder() -> str:
    for loc in (QStandardPaths.MusicLocation, QStandardPaths.DesktopLocation, QStandardPaths.HomeLocation):
        path = QStandardPaths.writableLocation(loc)
        if path and os.path.isdir(path):
            return path
    return str(Path.home())


class ExportDialog(QDialog):
    def __init__(self, parent, name: str, folder: str | None, fmt: str, summary: list[tuple[str, str]]):
        super().__init__(parent)
        self.setObjectName("exportDialog")
        self.setWindowTitle(tr("export_title"))
        self.setStyleSheet(QSS)
        self.setModal(True)
        self.setMinimumWidth(520)

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 22, 24, 20)
        root.setSpacing(16)

        head = QHBoxLayout()
        head.setSpacing(10)
        icon = QLabel()
        icon.setPixmap(make_icon("export", "#9DBDFF", 20).pixmap(20, 20))
        title = QLabel(tr("export_title"))
        title.setObjectName("h1")
        head.addWidget(icon)
        head.addWidget(title)
        head.addStretch(1)
        root.addLayout(head)

        # file name + extension
        root.addWidget(self._label(tr("export_name")))
        name_row = QHBoxLayout()
        name_row.setSpacing(8)
        self.name_edit = QLineEdit(name)
        self.name_edit.setObjectName("field")
        self.name_edit.textChanged.connect(self._validate)
        self.ext_label = QLabel()
        self.ext_label.setObjectName("muted")
        name_row.addWidget(self.name_edit, 1)
        name_row.addWidget(self.ext_label)
        root.addLayout(name_row)

        # destination
        root.addWidget(self._label(tr("export_folder")))
        folder_row = QHBoxLayout()
        folder_row.setSpacing(8)
        self.folder_edit = QLineEdit(folder if folder and os.path.isdir(folder) else default_folder())
        self.folder_edit.setObjectName("field")
        self.folder_edit.textChanged.connect(self._validate)
        browse = QPushButton(tr("browse"))
        browse.setObjectName("ghost")
        browse.setCursor(Qt.PointingHandCursor)
        browse.clicked.connect(self._browse)
        folder_row.addWidget(self.folder_edit, 1)
        folder_row.addWidget(browse)
        root.addLayout(folder_row)

        # format
        root.addWidget(self._label(tr("export_format")))
        self.format_toggle = SegmentedToggle([tr("format_mp3"), tr("format_wav")])
        self.format_toggle.setCurrentIndex(FORMATS.index(fmt) if fmt in FORMATS else 0, emit=False)
        self.format_toggle.currentChanged.connect(self._update_ext)
        root.addWidget(self.format_toggle, 0, Qt.AlignLeft)

        # summary of what will be rendered
        box = QFrame()
        box.setObjectName("summary")
        grid = QVBoxLayout(box)
        grid.setContentsMargins(14, 10, 14, 10)
        grid.setSpacing(4)
        for key, value in summary:
            row = QHBoxLayout()
            k = QLabel(key)
            k.setObjectName("muted")
            k.setMinimumWidth(110)
            v = QLabel(value)
            v.setWordWrap(True)
            row.addWidget(k)
            row.addWidget(v, 1)
            grid.addLayout(row)
        root.addWidget(box)

        self.error_label = QLabel()
        self.error_label.setObjectName("status")
        self.error_label.setProperty("error", True)
        self.error_label.hide()
        root.addWidget(self.error_label)

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        cancel = QPushButton(tr("cancel"))
        cancel.setObjectName("ghost")
        cancel.setCursor(Qt.PointingHandCursor)
        cancel.clicked.connect(self.reject)
        self.export_btn = QPushButton(tr("export_action"))
        self.export_btn.setObjectName("primary")
        self.export_btn.setCursor(Qt.PointingHandCursor)
        self.export_btn.setDefault(True)
        self.export_btn.clicked.connect(self._accept)
        buttons.addWidget(cancel)
        buttons.addWidget(self.export_btn)
        root.addLayout(buttons)

        self._update_ext()
        self.name_edit.setFocus()
        self.name_edit.selectAll()

    @staticmethod
    def _label(text: str) -> QLabel:
        lbl = QLabel(text.upper())
        lbl.setObjectName("section")
        return lbl

    # ----------------------------------------------------------------- values
    @property
    def fmt(self) -> str:
        return FORMATS[self.format_toggle.currentIndex()]

    @property
    def folder(self) -> str:
        return os.path.expanduser(self.folder_edit.text().strip())

    @property
    def path(self) -> str:
        name = sanitize_filename(self.name_edit.text(), "")
        if name.lower().endswith(f".{self.fmt}"):
            name = name[: -len(self.fmt) - 1]
        return os.path.join(self.folder, f"{name}.{self.fmt}")

    # ---------------------------------------------------------------- actions
    def _update_ext(self, *_args) -> None:
        self.ext_label.setText(f".{self.fmt}")

    def _browse(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, tr("export_folder"), self.folder or default_folder())
        if folder:
            self.folder_edit.setText(folder)

    def _validate(self, *_args) -> bool:
        error = ""
        if not sanitize_filename(self.name_edit.text(), ""):
            error = tr("export_need_name")
        elif not self.folder or not os.path.isdir(self.folder):
            error = tr("export_bad_folder")
        self.error_label.setText(error)
        self.error_label.setVisible(bool(error))
        self.export_btn.setEnabled(not error)
        return not error

    def _accept(self) -> None:
        if not self._validate():
            return
        if os.path.exists(self.path):
            answer = QMessageBox.question(
                self, tr("export_title"), tr("export_overwrite", name=os.path.basename(self.path)),
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
            if answer != QMessageBox.Yes:
                return
        self.accept()
