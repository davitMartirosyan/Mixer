"""Vocal Mixer – instant vocal / instrumental splitter and live mixer."""
from __future__ import annotations

import multiprocessing
import os
import sys


def main() -> int:
    # Heavy imports live here so Demucs child processes (spawned from this
    # script in frozen builds) don't load Qt before freeze_support() runs.
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QIcon
    from PySide6.QtWidgets import QApplication

    import config
    from ui.mixer_window import MixerWindow
    from ui.widgets import apply_app_font

    if hasattr(Qt, "HighDpiScaleFactorRoundingPolicy"):
        QApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(sys.argv)
    app.setApplicationName(config.APP_NAME)
    app.setApplicationVersion(config.APP_VERSION)
    app.setOrganizationName(config.APP_ID)
    app.setStyle("Fusion")
    apply_app_font(app)
    icon_path = config.resource_path("assets", "icon.png")
    if icon_path.exists():
        app.setWindowIcon(QIcon(str(icon_path)))

    window = MixerWindow()
    window.show()

    # Allow `python main.py song.mp3` / dropping a file on the app icon
    for arg in sys.argv[1:]:
        if os.path.isfile(arg):
            window.start_job("file", os.path.abspath(arg))
            break
        if arg.startswith(("http://", "https://")):
            window.url_edit.setText(arg)
            window.start_job("url", arg)
            break
    return app.exec()


if __name__ == "__main__":
    multiprocessing.freeze_support()
    if len(sys.argv) > 1 and sys.argv[1] == "--self-test":
        from splitter import self_test

        sys.exit(self_test(sys.argv[2] if len(sys.argv) > 2 else None))
    sys.exit(main())
