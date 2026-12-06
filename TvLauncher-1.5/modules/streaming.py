"""FMHY catalog and isolated Firefox playback for Channelroom."""
import json
import os
import re
import shutil
import subprocess
from pathlib import Path
from urllib.parse import urlsplit

import requests
from PyQt6.QtCore import QThread, pyqtSignal

SECTIONS = {
    "Stream Aggregators": "Stream Aggregators",
    "P-Stream Forks": "Stream Aggregators",
    "Dedicated-Server": "Movies & TV",
    "Multi-Server": "Movies & TV",
    "Stream Lounges": "Movies & TV",
    "Free w/ Ads": "Movies & TV",
    "Video Streaming": "Movies & TV",
    "Anime Streaming": "Anime",
    "Cartoon Streaming": "Animation",
    "TV Streaming": "Movies & TV",
    "Drama Streaming": "Drama",
    "Classics / Public Domain": "Classics",
    "Film Archives": "Classics",
    "Live TV": "Live TV",
    "Live Sports": "Sports",
    "Sports Replays": "Sports",
    "IPTV Tools": "Live TV",
    "IPTV Players": "Live TV",
}
LINK = re.compile(r"\[([^\]\n]+)\]\(<?(https?://(?:[^()\s<>]+|\([^()\s]*\))+)>?\)")
ENTRY = re.compile(r"^[-*]\s+([🌟⭐🌐↪️*\s]*)")
LINK_SEPARATOR = re.compile(r"[\s*,/|&+]*(?:(?:or|and|new|\([^()\n]*\))[\s*,/|&+]*)*", re.I)
INFO_LINK = re.compile(r"^(?:status(?: / mirrors)?|mirrors?|discord|telegram|invite|info|docs|guide|subreddit|git(?:hub|lab))$", re.I)
PREFIX = "fmhy:"
ADDON = "https://addons.mozilla.org/firefox/addon/adguard-adblocker/"


def parse_feed(text):
    rows = {}
    active, section = False, None
    for line in text.splitlines():
        if line.startswith("# "):
            heading = line.removeprefix("# ").removeprefix("► ").strip()
            if heading == "Streaming Sites":
                active = True
            elif active and heading not in ("Specialty Streaming", "Live TV / Sports"):
                break
            section = None
        elif active and line.startswith("## "):
            section = line.removeprefix("## ").removeprefix("▷ ").strip()
        elif section in SECTIONS and (entry := ENTRY.match(line)):
            if not LINK.match(line, entry.end()):
                continue
            stars = 2 if "🌟" in entry[1] else int("⭐" in entry[1])
            position = entry.end()
            provider = ""
            for link in LINK.finditer(line, position):
                if not LINK_SEPARATOR.fullmatch(line[position:link.start()]):
                    break
                position = link.end()
                name, url = link.groups()
                name = name.strip("* \u2060")
                if not name or INFO_LINK.fullmatch(name):
                    continue
                if name.isdecimal():
                    if not provider:
                        continue
                    name = f"{provider} (Mirror {name})"
                else:
                    provider = name
                try:
                    parts = urlsplit(url)
                    host = (parts.hostname or "").removeprefix("www.")
                    port = parts.port
                except ValueError:
                    continue
                if not host or parts.username or (host == "reddit.com" and parts.path.casefold().startswith("/r/freemediaheckyeah/wiki")):
                    continue
                key = (host, port, parts.path.rstrip("/"), parts.query, parts.fragment)
                row = rows.setdefault(key, {"Name":name, "URL":url, "Category":SECTIONS[section],
                                            "Stars":stars, "Sections":[]})
                if section not in row["Sections"]:
                    row["Sections"].append(section)
                row["Stars"] = max(row["Stars"], stars)
                if row["URL"].startswith("http:") and parts.scheme == "https":
                    row["URL"] = url
    return list(rows.values())

class Feed(QThread):
    ready = pyqtSignal(list)
    def run(self):
        try:
            response = requests.get("https://api.fmhy.net/single-page", timeout=15)
            response.raise_for_status()
            rows = parse_feed(response.content.decode("utf-8"))
            if rows:
                self.ready.emit(rows)
        except (ValueError, requests.RequestException):
            pass  # Keep the last usable catalog.

def tiles(rows, local):
    return [app for app in local if not app.get("path","").startswith(PREFIX)] + [
        {"name":r["Name"],"path":PREFIX+r["URL"],"category":r["Category"],
         "sections":r.get("Sections",()),"stars":r.get("Stars",0),"icon":""} for r in rows
    ]


def categories(app):
    sections = app.get("sections", ())
    return {app.get("category", "Other"), *sections, *(SECTIONS.get(section, section) for section in sections)}

def tile_art(app, directory):
    """Render and cache a local wordmark cover for each provider."""
    import hashlib
    from PyQt6.QtCore import QRectF, Qt
    from PyQt6.QtGui import QColor, QFont, QFontMetrics, QImage, QLinearGradient, QPainter, QPen
    digest = hashlib.sha256((app["path"]+app["name"]).encode()).digest()
    path = directory / ("fmhy-" + digest.hex()[:20] + ".png")
    if path.exists():
        return str(path)
    image = QImage(560, 315, QImage.Format.Format_RGB32)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    hue = digest[0]*360//256
    gradient = QLinearGradient(0,315,560,0)
    gradient.setColorAt(0,QColor.fromHsv(hue,150,48))
    gradient.setColorAt(1,QColor.fromHsv((hue+28)%360,148,166))
    painter.fillRect(image.rect(),gradient)
    painter.setPen(QPen(QColor(255,255,255,28),2))
    for radius in range(90,480,26):
        painter.drawEllipse(QRectF(570-radius,-80-radius,2*radius,2*radius))
    painter.setPen(QColor("white"))
    font = QFont("Segoe UI")
    font.setBold(True)
    font.setPixelSize(51)
    while QFontMetrics(font).horizontalAdvance(app["name"]) > 482 and font.pixelSize()>22:
        font.setPixelSize(font.pixelSize()-2)
    painter.setFont(font)
    painter.drawText(QRectF(37,72,486,175),Qt.AlignmentFlag.AlignVCenter | Qt.TextFlag.TextWordWrap,app["name"])
    painter.end()
    return str(path) if image.save(str(path)) else ""
