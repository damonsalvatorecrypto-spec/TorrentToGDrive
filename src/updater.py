"""Non-blocking, notification-only GitHub Releases checker for T2G."""
import json
import re
import urllib.request

from PySide2.QtCore import QThread, Signal

APP_VERSION = "1.0.0"
REPOSITORY = "damonsalvatorecrypto-spec/TorrentToGDrive"
LATEST_RELEASE_API = "https://api.github.com/repos/{}/releases/latest".format(REPOSITORY)


def _version_tuple(value):
    value = str(value or "").strip().lstrip("vV")
    match = re.match(r"^(\d+)\.(\d+)\.(\d+)", value)
    if not match:
        return None
    return tuple(int(part) for part in match.groups())


class UpdateCheckThread(QThread):
    update_available = Signal(object)
    check_failed = Signal(str)

    def run(self):
        try:
            request = urllib.request.Request(
                LATEST_RELEASE_API,
                headers={
                    "Accept": "application/vnd.github+json",
                    "User-Agent": "TorrentToGDrive-Updater/1.0"
                }
            )
            with urllib.request.urlopen(request, timeout=8) as response:
                release = json.loads(response.read().decode("utf-8"))
            latest = _version_tuple(release.get("tag_name", ""))
            current = _version_tuple(APP_VERSION)
            if latest is None or current is None:
                self.check_failed.emit("Release version tag is not valid semantic versioning.")
                return
            if latest > current and not release.get("draft") and not release.get("prerelease"):
                self.update_available.emit({
                    "version": release.get("tag_name", ""),
                    "body": release.get("body", ""),
                    "html_url": release.get("html_url", "")
                })
        except Exception as error:
            self.check_failed.emit(str(error))
