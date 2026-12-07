"""User preferences and stable GitHub release notifications."""
import configparser
import json
import re
import sys
import time

from pathlib import Path
from PyQt6.QtCore import QEvent, QStandardPaths, QObject, QSettings, QTimer, QUrl
import hashlib
import os
import subprocess
import tempfile
import threading
import urllib.request
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import QApplication
from PyQt6.QtNetwork import QNetworkAccessManager, QNetworkRequest
from PyQt6.QtWidgets import QInputDialog, QMessageBox, QProgressDialog
from .styles import Styles

VERSION = "1.1.29"
UPDATE_INTERVAL_SECONDS = 12 * 60 * 60
REPOSITORY = "VirdsEyeBiew/Channelroom-TV-Launcher-for-PC"
DEFAULTS = """# Edit in Settings > Config. Save to apply changes.
[Library]
# Valid range 1 through 15
continue_watching_limit = 12
favorites_heading_pixels = 30

[Controller]
# Cursor settling time in milliseconds (20-500). Smaller is faster.
snap_duration_ms = 80

[Updates]
check_for_releases = yes
"""


TUNING = {
    # name: (default, minimum, maximum)
    "library_heading_pixels": (28, 16, 48),
    "continue_watching_heading_pixels": (21, 16, 48),
    "continue_watching_width_percent": (142, 75, 180),
    "favorites_home_share_percent": (39, 25, 75),
    "favorites_expanded_share_percent": (58, 25, 85),
    "dpad_acceleration_ms": (1600, 300, 4000),
    "dpad_fast_repeat_ms": (55, 30, 150),
    "pointer_step_pixels": (16, 4, 48),
    "control_snap_radius_pixels": (54, 8, 100),
    "star_snap_radius_pixels": (23, 4, 40),
    "snap_release_distance_pixels": (90, 10, 180),
    "backdrop_hover_delay_ms": (130, 0, 1500),
    "backdrop_leave_delay_ms": (180, 0, 2000),
    "backdrop_fade_ms": (700, 0, 3000),
    "backdrop_blur_pixels": (2, 0, 12),
    "favorites_scale_percent": (100, 75, 200),
    "favorites_hidden_library_scale_percent": (130, 75, 250),
}


def complete_config(text):
    cfg = configparser.ConfigParser(interpolation=None)
    text = text.replace("# Edit while Channelroom is closed. Changes apply at startup.", "# Edit in Settings > Config. Save to apply changes.")
    cfg.read_string(text)
    missing = [key for key in TUNING if not cfg.has_option("Tuning", key)]
    if missing:
        lines = []
        for key in missing:
            default, lower, upper = TUNING[key]
            lines.extend([f"# Range {lower} to {upper}", f"{key} = {default}"])
        block = "\n".join(lines) + "\n"
        if cfg.has_section("Tuning"):
            text = re.sub(r"(?m)^(\[Tuning\][^\n]*\n)", lambda m: m[0] + block, text.rstrip()+"\n", count=1)
        else:
            text = text.rstrip() + "\n\n[Tuning]\n" + block
    return text


def preferences(data):
    path = data / "channelroom.ini"
    config = configparser.ConfigParser(interpolation=None)
    try:
        if not path.exists():
            path.write_text(complete_config(DEFAULTS), encoding="utf-8")
        original = text = path.read_text(encoding="utf-8")
        for key, old in (("favorites_scale_percent", 128), ("favorites_hidden_library_scale_percent", 165),
                         ("favorites_home_share_percent", 45)):
            default, low, high = TUNING[key]
            text = text.replace(f"# Range {low} to {high}\n{key} = {old}",
                                f"# Favorites sizing ({low} to {high})\n{key} = {default}")
        if text != original:
            temporary = path.with_suffix(".ini.tmp")
            temporary.write_text(text, encoding="utf-8")
            temporary.replace(path)
        config.read_string(text)
    except (OSError, ValueError, configparser.Error):
        config.clear()

    def number(key, default, lower, upper):
        try:
            return max(lower, min(upper, config.getint("Library", key, fallback=default)))
        except ValueError:
            return default

    try:
        updates = config.getboolean("Updates", "check_for_releases", fallback=True)
    except ValueError:
        updates = True
    return number("continue_watching_limit", 12, 1, 15), number("favorites_heading_pixels", 30, 16, 64), updates


ASSET = "Channelroom-Setup-x64.exe"


def installer_asset(release):
    tag = release["tag_name"]
    for asset in release.get("assets", []):
        url = f"https://github.com/{REPOSITORY}/releases/download/{tag}/{ASSET}"
        if (asset.get("name") == ASSET and asset.get("browser_download_url") == url
                and re.fullmatch(r"sha256:[0-9a-f]{64}", asset.get("digest") or "")
                and isinstance(asset.get("size"), int) and asset["size"] > 0):
            return url, asset["digest"][7:], asset["size"]
    raise ValueError("This release needs a Windows installer with a GitHub SHA-256 digest.")


def download(release, folder, progress=None):
    url, expected, size = installer_asset(release)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / ASSET
    import tempfile
    with tempfile.NamedTemporaryFile(dir=folder, delete=False) as output:
        partial = type(path)(output.name)
    try:
        digest = hashlib.sha256()
        with urllib.request.urlopen(url, timeout=45) as response, partial.open("wb") as output:
            while chunk := response.read(1024 * 1024):
                output.write(chunk)
                digest.update(chunk)
                if progress:
                    progress(min(100, output.tell()*100//size))
                if output.tell() > size:
                    raise ValueError("Installer exceeded its published size.")
        if partial.stat().st_size != size or digest.hexdigest() != expected:
            raise ValueError("Installer verification failed.")
        os.replace(partial, path)
        return path
    finally:
        partial.unlink(missing_ok=True)


def version(tag):
    return tuple(map(int, tag.lstrip("v").split(".")))


def stable_releases(releases):
    return sorted((r for r in releases if isinstance(r, dict)
                   and not r.get("draft") and not r.get("prerelease")
                   and re.fullmatch(r"v?\d+\.\d+\.\d+", str(r.get("tag_name", "")))),
                  key=lambda r: version(r["tag_name"]), reverse=True)


def newer_releases(releases, installed=VERSION):
    return [r for r in stable_releases(releases) if version(r["tag_name"]) > version(installed)]


def installer_files(folders):
    files = []
    for folder in folders:
        try:
            files.extend(p for p in folder.glob("Channelroom-Setup-x64*.exe") if not p.is_symlink() and p.is_file())
        except OSError:
            continue
    return files


def local_installer(releases, folders=(), files=None):
    if files is None:
        files = installer_files(folders)
    for release in releases:
        try:
            _, expected, size = installer_asset(release)
        except (ValueError, KeyError):
            continue
        for path in files:
            try:
                if path.stat().st_size == size:
                    with path.open("rb") as stream:
                        if hashlib.file_digest(stream, "sha256").hexdigest() == expected:
                            return release, path
            except OSError:
                continue
    return None, None


class ReleaseCheck(QObject):
    local_found = pyqtSignal(object, object)
    resolved = pyqtSignal(object, object, str)
    progress = pyqtSignal(int)
    verified = pyqtSignal(str)
    downloaded = pyqtSignal(object, str)

    def __init__(self, parent, automatic=True):
        super().__init__(parent)
        self.room = parent
        self.automatic = automatic
        self.state = QSettings("Channelroom", "ReleaseCheck")
        # A version change means the previous setup has finished writing the app.
        # Windows may briefly keep the running setup executable locked after relaunch.
        self.cache_cleanup_version = self.state.value("cache_cleanup_version", "")
        if self.cache_cleanup_version != VERSION:
            self.clean_previous_setup()
        self.panel = None
        self.progress.connect(self.update_progress)
        self.verified.connect(self.launch_setup)
        self.handoff_timer = QTimer(self)
        self.handoff_timer.timeout.connect(self.poll_setup)
        QTimer.singleShot(900, self.welcome_back)
        self.network = QNetworkAccessManager(self)
        self.network.finished.connect(self.finished)
        self.local_found.connect(self.found)
        self.resolved.connect(self.resolution_complete)
        self.downloaded.connect(self.download_complete)
        self.busy = self.manual = self.showing = False
        self.rollback = False
        self.handoff_rollback = False
        self.release = self.path = None
        self.error = ""
        self.dropped = None
        self.download_signature = None
        self.discovery = QTimer(self)
        self.discovery.timeout.connect(self.discover)
        self.discovery.start(30000)
        QTimer.singleShot(1500, self.discover)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.startup_check_pending = automatic
        self.timer.start(5000)
        QTimer.singleShot(0, self.tick)

    def welcome_back(self):
        tag = self.state.value("installed_notice", "")
        if tag.lstrip("v") == VERSION:
            self.state.remove("installed_notice")
            self.room.notice(f"Updated to v{VERSION}", "View changelog",
                lambda: self.room.navigate(f"https://github.com/{REPOSITORY}/releases/tag/{tag}"))

    def update_progress(self, value):
        if self.panel:
            self.panel.setRange(0,100)
            self.panel.setValue(value)

    def message(self, title, text, icon, confirm=False):
        buttons = QMessageBox.StandardButton.Ok
        if confirm:
            buttons = QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        box = QMessageBox(icon, title, text, buttons, self.room)
        box.setOption(QMessageBox.Option.DontUseNativeDialog, True)
        box.setTextFormat(Qt.TextFormat.PlainText)
        scale = self.room.launcher.scaling
        box.setStyleSheet(Styles.msgbox(scale.scale_font(16), scale.scale_font(15),
            scale.scale(8), scale.scale(20), scale.scale(8), scale.scale(88))
            + "QPushButton:focus {border-color:#d1e3ff;} QMessageBox QLabel {background:transparent;}")
        if confirm:
            box.button(QMessageBox.StandardButton.Yes).setText("Update now")
            box.button(QMessageBox.StandardButton.No).setText("Later")
            box.setDefaultButton(QMessageBox.StandardButton.No)
            box.setEscapeButton(QMessageBox.StandardButton.No)
        try:
            return box.exec()
        finally:
            box.deleteLater()

    def begin_progress(self, text):
        if not self.panel:
            self.panel = QProgressDialog(self.room)
            self.panel.setMinimumWidth(min(560, self.room.screen().availableGeometry().width() - 36))
            self.panel.setStyleSheet(self.room.launcher._progress_style()
                + "QProgressBar::chunk {background:#405d7b;} QProgressDialog QLabel {padding:6px;}")
            self.panel.setCancelButton(None)
            self.panel.setAutoClose(False)
            self.panel.setAutoReset(False)
            self.panel.setWindowFlag(Qt.WindowType.WindowCloseButtonHint, False)
            self.panel.setWindowModality(Qt.WindowModality.WindowModal)
            self.panel.installEventFilter(self)
        self.panel.setRange(0,0)
        self.panel.setWindowTitle("Channelroom rollback" if self.rollback or self.handoff_rollback else "Channelroom update")
        self.panel.setLabelText(text)
        self.panel.show()

    def eventFilter(self, watched, event):
        if watched is self.panel and event.type() in (QEvent.Type.ShortcutOverride, QEvent.Type.KeyPress):
            if event.key() == Qt.Key.Key_Escape:
                event.accept()
                return True
        return super().eventFilter(watched, event)

    def end_progress(self):
        if self.panel:
            self.panel.close()
            self.panel.deleteLater()
            self.panel = None

    def confirm_update(self):
        tag = self.release["tag_name"]
        self.end_progress()
        self.showing = True
        try:
            answer = self.message("Channelroom update",
                f"Channelroom v{tag.lstrip('v')} is ready to install.\nThe app will restart after the update.",
                QMessageBox.Icon.Question, confirm=True)
        finally:
            self.showing = False
        if answer == QMessageBox.StandardButton.Yes:
            self.apply_inline()
        else:
            self.state.setValue("later", int(time.time()) + UPDATE_INTERVAL_SECONDS)
            self.release = self.path = None

    def clean_previous_setup(self):
        folder = self.room.data / "updates"
        if folder.is_symlink() or getattr(folder, "is_junction", lambda: False)():
            return
        try:
            (folder / ASSET).unlink(missing_ok=True)
        except PermissionError:
            if not getattr(self, "busy", False):
                QTimer.singleShot(2000, self.clean_previous_setup)
            return
        except OSError:
            return
        try:
            folder.rmdir()
        except OSError:
            pass
        self.state.setValue("cache_cleanup_version", VERSION)

    def downloads_folder(self):
        location = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DownloadLocation)
        if location and self.state.value("scan_downloads", True, type=bool):
            return Path(location)
        return None

    def discover(self):
        folder = self.downloads_folder()
        if not self.automatic or folder is None or self.busy or self.showing or self.path:
            return
        files = installer_files([folder])
        try:
            signature = sorted((str(p), p.stat().st_size, p.stat().st_mtime_ns) for p in files)
            releases = newer_releases(json.loads(self.state.value("release_manifest", "[]")))
        except (OSError, ValueError, TypeError):
            return
        if signature == self.download_signature or not files or not releases:
            return
        self.download_signature = signature
        self.busy = True
        def resolve():
            release, path = local_installer(releases, files=files)
            self.local_found.emit(release, path)
        threading.Thread(target=resolve, daemon=True).start()

    def found(self, release, path):
        self.busy = False
        if path and self.downloads_folder() and time.time() >= self.state.value("later",0,type=int):
            self.release, self.path = release, path
            self.manual = False
            self.confirm_update()

    def drop_installer(self, path):
        if self.busy or self.showing:
            self.message("Channelroom update", "An update check is in progress. Drop the installer again when it finishes.", QMessageBox.Icon.Information)
            return
        self.begin_progress("Checking the dropped installer against GitHub…")
        self.dropped = path
        self.request_manifest(True)

    def status(self, message, available=False):
        menu = self.room.launcher.settings_menu
        if menu.is_open and not getattr(self, "dismissed", False):
            menu.show_update_status(message, available)

    def tick(self):
        if self.busy or self.showing:
            return
        now = int(time.time())
        due = self.state.value("checked", 0, type=int) + UPDATE_INTERVAL_SECONDS
        if self.automatic and (self.startup_check_pending or now >= due):
            self.startup_check_pending = False
            self.request_manifest(False)
            return

    def check(self, manual=False):
        if manual:
            self.dismissed = False
        if self.busy:
            if manual:
                self.manual = True
                self.status("An update check or download is in progress.")
            return
        if self.release:
            self.manual = manual
            self.confirm_update()
            return
        now = int(time.time())
        if not manual and now < max(self.state.value("checked", 0, type=int) + UPDATE_INTERVAL_SECONDS,
                                    self.state.value("later", 0, type=int)):
            return
        self.request_manifest(manual)

    def choose_rollback(self):
        import winreg
        if self.busy or self.showing:
            return
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\ChannelroomSetup") as key:
                root = Path(winreg.QueryValueEx(key, "Path")[0])
            if Path(sys.executable).resolve().parent != (root / "runtime").resolve():
                raise ValueError("Open your installed copy of Channelroom to roll back.")
        except (OSError, ValueError) as error:
            self.message("Roll back Channelroom", str(error), QMessageBox.Icon.Warning)
            return
        self.rollback = True
        self.request_manifest(True)

    def rollback_choices(self, entries):
        releases = {}
        for release in stable_releases(entries):
            tag = release["tag_name"]
            if not (version("1.1.6") <= version(tag) < version(VERSION)):
                continue
            try:
                installer_asset(release)
            except ValueError:
                continue
            releases[tag] = release
        if not releases:
            self.rollback = self.busy = False
            self.status(f"Current version: {VERSION}. No verified older installers are available.")
            return
        tag, accepted = QInputDialog.getItem(self.room, "Roll back Channelroom",
            f"Current version: {VERSION}\nChoose an older release. Automatic update checks will be paused in Config.",
            list(releases), editable=False)
        if not accepted:
            self.rollback = self.busy = False
            self.status("")
            return
        self.begin_progress(f"Downloading Channelroom {tag}…")
        self.rollback_release = releases[tag]
        threading.Thread(target=self.fetch, args=(self.rollback_release, True), daemon=True).start()

    def request_manifest(self, manual):
        now = int(time.time())
        self.startup_check_pending = False
        self.busy, self.manual = True, manual
        self.status("Checking for updates…")
        self.state.setValue("checked", now)
        request = QNetworkRequest(QUrl(f"https://api.github.com/repos/{REPOSITORY}/releases?per_page=100"))
        request.setRawHeader(b"User-Agent", b"Channelroom")
        request.setTransferTimeout(20000)
        self.network.get(request)

    def finished(self, reply):
        error = ""
        try:
            status = reply.attribute(QNetworkRequest.Attribute.HttpStatusCodeAttribute)
            if status not in (200, 404):
                raise ValueError(reply.errorString())
            entries = json.loads(bytes(reply.readAll())) if status == 200 else []
            if self.rollback:
                self.rollback_choices(entries)
                return
            releases = newer_releases(entries)
            self.state.setValue("release_manifest", json.dumps(releases))
        except (ValueError, TypeError, AttributeError) as exc:
            error = str(exc)
            if self.rollback:
                self.update_failed(f"Could not load older releases. {error}")
                return
            try:
                releases = newer_releases(json.loads(self.state.value("release_manifest", "[]")))
            except (ValueError, TypeError):
                releases = []
        finally:
            reply.deleteLater()
        folders = [self.room.data / "updates"]
        location = self.downloads_folder()
        if location:
            folders.append(location)
        dropped = self.dropped
        def resolve():
            release, path = local_installer(releases, folders, [dropped] if dropped else None)
            if dropped:
                self.resolved.emit(release, path, error)
                return
            self.resolved.emit(release or (releases[0] if releases and not error else None), path, error)
        threading.Thread(target=resolve, daemon=True).start()

    def resolution_complete(self, release, path, error):
        self.busy = False
        if self.dropped:
            self.dropped = None
            if not path:
                self.end_progress()
                self.message("Channelroom update", "This file could not be verified as a newer official Channelroom release.", QMessageBox.Icon.Information)
                return
            self.release, self.path = release, path
            self.confirm_update()
            return
        self.release, self.path = release, path
        if release:
            self.confirm_update()
        elif error:
            self.status(f"Update check failed. {error}")
        else:
            self.status(f"You’re up to date. Installed version: {VERSION}.")

    def apply_inline(self):
        if self.busy or not self.release:
            return
        self.busy = True
        if self.path:
            self.begin_progress("Verifying installer…")
            threading.Thread(target=self.verify_setup, daemon=True).start()
        else:
            self.begin_progress("Downloading update…")
            threading.Thread(target=self.fetch, args=(self.release,), daemon=True).start()

    def verify_setup(self):
        try:
            _, digest, size = installer_asset(self.release)
            with self.path.open("rb") as stream:
                if self.path.stat().st_size != size or hashlib.file_digest(stream,"sha256").hexdigest() != digest:
                    raise ValueError("Installer verification failed.")
            self.verified.emit("")
        except (OSError, ValueError) as exc:
            self.verified.emit(str(exc))

    def update_failed(self, message):
        from .diagnostics import recent_errors
        recent_errors.note("Update or rollback failed")
        self.handoff_timer.stop()
        rollback = self.rollback or self.handoff_rollback
        self.rollback = self.handoff_rollback = False
        self.busy = False
        self.path = None
        self.end_progress()
        self.status(message, not rollback)
        self.message("Channelroom rollback" if rollback else "Channelroom update", message, QMessageBox.Icon.Warning)

    def launch_setup(self, error):
        if error:
            self.update_failed(error)
            return
        try:
            self.room.watchlists.save()
            self.room.save()
            self.exchange = tempfile.TemporaryDirectory(prefix="channelroom-update-")
            env = dict(os.environ, CHANNELROOM_HANDOFF=self.exchange.name)
            flags = subprocess.CREATE_BREAKAWAY_FROM_JOB if os.environ.get("CHANNELROOM_SUPERVISED") else 0
            self.process = subprocess.Popen([str(self.path), "/S", "/CHANNELROOMUPDATE"], env=env,
                                            cwd=self.path.parent, creationflags=flags)
            self.begin_progress("Preparing updated application files…")
            self.handoff_timer.start(150)
        except (ValueError, OSError) as exc:
            self.update_failed(str(exc))

    def poll_setup(self):
        folder = Path(self.exchange.name)
        if self.process.poll() is not None:
            self.handoff_failed(folder, "Setup exited before it was ready. Your current session is still open.")
        elif (folder/"ready").exists():
            self.handoff_timer.stop()
            self.begin_progress("Rollback prepared. Channelroom is restarting…" if self.handoff_rollback
                                else "Update prepared. Channelroom is restarting…")
            QTimer.singleShot(1700, self.finish_handoff)

    def handoff_failed(self, folder, fallback):
        try:
            message = (folder / "error").read_text(encoding="utf-8").strip()
        except OSError:
            message = ""
        self.update_failed(message or fallback)

    def finish_handoff(self):
        if not self.handoff_rollback:
            self.state.setValue("installed_notice", self.release["tag_name"])
            self.state.sync()
        try:
            (Path(self.exchange.name)/"continue").touch()
        except OSError as error:
            self.update_failed(str(error))
            return
        # Setup consumes the handshake before this process exits.
        self.handoff_timer.timeout.disconnect(self.poll_setup)
        self.handoff_timer.timeout.connect(self.await_restart)
        self.handoff_timer.start(100)

    def await_restart(self):
        folder = Path(self.exchange.name)
        if (folder/"closing").exists():
            self.handoff_timer.stop()
            self.room.launcher.setProperty("channelroomInstalling", True)
            QApplication.quit()
        elif self.process.poll() is not None:
            self.handoff_timer.timeout.disconnect(self.await_restart)
            self.handoff_timer.timeout.connect(self.poll_setup)
            self.handoff_failed(folder, "Setup stopped before restarting Channelroom.")

    def fetch(self, release, rollback=False):
        try:
            folder = self.room.data / "updates"
            if rollback:
                folder /= "rollback-" + release["tag_name"]
            path = download(release, folder, self.progress.emit)
            self.downloaded.emit(path, "")
        except Exception as exc:
            self.downloaded.emit(None, str(exc))

    def download_complete(self, path, error):
        self.busy = False
        if self.rollback:
            if error:
                self.update_failed(f"Download failed. {error}")
                return
            self.start_rollback(path, self.rollback_release)
            return
        self.path, self.error = path, error
        if error:
            self.update_failed(f"Download failed. {error}")
        else:
            self.apply_inline()

    def start_rollback(self, installer, release):
        script = Path(__file__).with_name("rollback_setup.ps1")
        config_path = self.room.data / "channelroom.ini"
        self.rollback = False
        self.handoff_rollback = self.busy = True
        self.begin_progress("Verifying and preparing the rollback…")
        try:
            self.room.launcher.save_config()
            self.room.watchlists.save()
            self.room.save()
            original = config_path.read_text(encoding="utf-8") if config_path.exists() else complete_config(DEFAULTS)
            # Preserve the user's formatting and comments around the update setting.
            line = re.compile(r"(?mi)^([ \t]*check_for_releases[ \t]*[=:]).*$")
            section = re.compile(r"(?mis)^\[Updates\][^\n]*\n.*?(?=^\[|\Z)")
            def pause(match):
                block, replaced = line.subn(r"\1 no", match[0])
                return block if replaced else block.rstrip("\n") + "\ncheck_for_releases = no\n"
            paused, found = section.subn(pause, original.rstrip() + "\n")
            if not found:
                paused += "\n[Updates]\ncheck_for_releases = no\n"
            destination = installer.parent / "rollback-setup.ps1"
            destination.write_bytes(script.read_bytes())
            pending = installer.parent / "rollback.ini"
            pending.write_text(paused, encoding="utf-8")
            flags = subprocess.CREATE_NO_WINDOW
            if os.environ.get("CHANNELROOM_SUPERVISED"):
                flags |= subprocess.CREATE_BREAKAWAY_FROM_JOB
            powershell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
            _, digest, _ = installer_asset(release)
            self.exchange = tempfile.TemporaryDirectory(prefix="channelroom-rollback-")
            env = dict(os.environ, CHANNELROOM_HANDOFF=self.exchange.name)
            self.process = subprocess.Popen([str(powershell), "-NoProfile", "-ExecutionPolicy", "Bypass",
                                             "-File", str(destination), str(installer), str(config_path),
                                             str(os.getpid()), release["tag_name"].lstrip("v"), digest],
                                            cwd=installer.parent, env=env, creationflags=flags)
            self.handoff_timer.start(150)
        except (OSError, ValueError, configparser.Error) as error:
            self.update_failed(f"Could not start rollback. {error}")
            return
