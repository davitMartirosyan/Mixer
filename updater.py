"""Background check of GitHub Releases for a newer version. Fails silently."""
from __future__ import annotations

import json
import re
import ssl
import urllib.request

from PySide6.QtCore import QThread, Signal

import config


def parse_version(text: str) -> tuple[int, ...]:
    """'v1.2.10-beta' -> (1, 2, 10). Non-numeric parts are ignored."""
    nums = re.findall(r"\d+", (text or "").split("-")[0].split("+")[0])
    return tuple(int(n) for n in nums[:4]) or (0,)


def is_newer(latest: str, current: str) -> bool:
    a, b = parse_version(latest), parse_version(current)
    width = max(len(a), len(b))
    return a + (0,) * (width - len(a)) > b + (0,) * (width - len(b))


def repo_is_configured(repo: str) -> bool:
    return bool(re.fullmatch(r"[\w.-]+/[\w.-]+", repo or "")) and repo.upper() != "OWNER/REPO"


def _ssl_context() -> ssl.SSLContext:
    try:  # frozen apps may not see the OS certificate store
        import certifi

        return ssl.create_default_context(cafile=certifi.where())
    except Exception:
        return ssl.create_default_context()


class UpdateChecker(QThread):
    updateAvailable = Signal(str, str)   # version, release page url

    def __init__(self, repo: str = config.GITHUB_REPO, current: str = config.APP_VERSION, parent=None):
        super().__init__(parent)
        self.repo = repo
        self.current = current

    def run(self) -> None:
        if not repo_is_configured(self.repo):
            return
        url = f"https://api.github.com/repos/{self.repo}/releases/latest"
        req = urllib.request.Request(url, headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": f"{config.APP_ID}/{self.current}",
        })
        try:
            with urllib.request.urlopen(req, timeout=config.UPDATE_CHECK_TIMEOUT, context=_ssl_context()) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except Exception:
            return  # offline, rate-limited, no releases yet...
        tag = data.get("tag_name") or ""
        page = data.get("html_url") or f"https://github.com/{self.repo}/releases/latest"
        if tag and not data.get("draft") and is_newer(tag, self.current):
            self.updateAvailable.emit(tag.lstrip("vV"), page)
