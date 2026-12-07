"""Portable Channelroom profile, excluding downloads, browser sessions and generated covers."""
import configparser
import json
import re
import shutil
import tempfile
from pathlib import Path
from uuid import uuid4
from zipfile import ZipFile, ZIP_DEFLATED, BadZipFile

FILES = ("grid.json", "watchlists.json", "channelroom.ini", "launcher_apps.json",
         "controller-layout.json", "key_mappings.json")
MARKER = "Channelroom profile 1"
PENDING = "restore-on-start.zip"


def preserve_damaged_file(path):
    if path.is_file():
        shutil.copyfile(path, path.with_name(f"{path.stem}.recovery-{uuid4().hex}.json"))


def artwork(name):
    return bool(re.fullmatch(r"custom-art/[a-f0-9]{64}\.jpg", name))


def export_profile(root, destination):
    with tempfile.NamedTemporaryFile(dir=destination.parent, delete=False) as handle:
        temp = Path(handle.name)
    try:
        with ZipFile(temp, "w", ZIP_DEFLATED) as archive:
            archive.comment = MARKER.encode()
            for name in FILES:
                if (root/name).is_file():
                    archive.write(root/name, name)
            for file in (root/"custom-art").glob("*.jpg"):
                name = "custom-art/" + file.name
                if artwork(name):
                    archive.write(file, name)
        temp.replace(destination)
    finally:
        temp.unlink(missing_ok=True)


def validate(archive):
    names = archive.namelist()
    if (archive.comment != MARKER.encode() or "grid.json" not in names or
            len(set(names)) != len(names) or len(names) > 5000):
        raise ValueError("Choose a Channelroom profile backup.")
    if sum(entry.file_size for entry in archive.infolist()) > 1024**3:
        raise ValueError("Profile exceeds the 1 GB restore limit.")
    for entry in archive.infolist():
        name = entry.filename
        if (name not in FILES and not artwork(name)) or entry.file_size > 64 * 1024**2:
            raise ValueError("Unexpected profile entry.")
        data = archive.read(entry)
        if name.endswith(".json") and not isinstance(json.loads(data), dict):
            raise ValueError("Invalid settings in " + name)
        if name.endswith(".ini"):
            configparser.ConfigParser(interpolation=None).read_string(data.decode("utf-8"))


def apply_pending(root):
    path = root/PENDING
    if not path.is_file():
        return
    with ZipFile(path) as archive:
        validate(archive)
        names = set(archive.namelist())
        with tempfile.TemporaryDirectory(dir=root) as folder:
            stage = Path(folder)
            for name in names:
                temp = stage/name
                temp.parent.mkdir(exist_ok=True)
                temp.write_bytes(archive.read(name))
            for name in names:
                dest = root/name
                dest.parent.mkdir(exist_ok=True)
                (stage/name).replace(dest)
            for name in set(FILES) - names:
                (root/name).unlink(missing_ok=True)
            for file in (root/"custom-art").glob("*.jpg"):
                name = "custom-art/" + file.name
                if artwork(name) and name not in names:
                    file.unlink()
    path.unlink()


def profile_dialog(room, restore):
    from PyQt6.QtWidgets import QFileDialog, QMessageBox
    import shutil
    try:
        if restore:
            source, _ = QFileDialog.getOpenFileName(room, "Restore profile", "", "Channelroom backup (*.zip)")
            if not source:
                return
            with tempfile.NamedTemporaryFile(dir=room.data, delete=False) as handle:
                temp = Path(handle.name)
            try:
                shutil.copyfile(source, temp)
                with ZipFile(temp) as archive:
                    validate(archive)
                if QMessageBox.question(room, "Restore profile", "Replace your library, lists, history, settings, artwork and controls on the next launch?") != QMessageBox.StandardButton.Yes:
                    return
                temp.replace(room.data/PENDING)
                QMessageBox.information(room, "Restore profile", "Close and reopen Channelroom to load the backup.")
            finally:
                temp.unlink(missing_ok=True)
        else:
            name, _ = QFileDialog.getSaveFileName(room, "Back up profile", "Channelroom-profile.zip", "Channelroom backup (*.zip)")
            if name:
                room.save()
                room.watchlists.save()
                room.launcher.save_config()
                export_profile(room.data, Path(name))
                QMessageBox.information(room, "Profile saved", "Backup saved. Keep it private if your settings include an API key.")
    except (OSError, ValueError, BadZipFile, configparser.Error, RuntimeError) as error:
        QMessageBox.warning(room, "Channelroom profile", str(error))
