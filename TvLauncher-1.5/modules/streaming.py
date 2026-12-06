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

SECTIONS = {"Drama Streaming":"Drama","Stream Aggregators":"Stream Aggregators","Dedicated-Server":"Movies & TV","Multi-Server":"Movies & TV","Free w/ Ads":"Movies & TV","Anime Streaming":"Anime","Cartoon Streaming":"Animation","Classics / Public Domain":"Classics","Live TV":"Live TV"}
LINK = re.compile(r"^\* [🌟⭐\s*]*\[([^\]]+)\]\((https://[^ )]+)\)")
PREFIX = "fmhy:"
ADDON = "https://addons.mozilla.org/firefox/addon/adguard-adblocker/"

def parse_feed(text):
    rows, seen = [], set()
    active, category = False, None
    for line in text.splitlines():
        if line.startswith("# "):
            if line == "# ► Streaming Sites":
                active = True
            elif active and line not in ("# ► Specialty Streaming", "# ► Live TV / Sports"):
                break
            category = None
        elif active and line.startswith("## "):
            category = SECTIONS.get(line.removeprefix("## ▷ "))
        elif category and (match := LINK.match(line)):
            name, url = match.groups()
            domain = urlsplit(url).hostname
            if not domain or domain.removeprefix("www.") in {"reddit.com","discord.gg","discord.com","github.com","rentry.co","t.me"} or url in seen:
                continue
            seen.add(url)
            rows.append({"Name":name,"URL":url,"Category":category,"Stars":2 if "🌟" in line[:match.start(1)] else int("⭐" in line[:match.start(1)])})
    return rows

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
        {"name":r["Name"],"path":PREFIX+r["URL"],"category":r["Category"],"stars":r.get("Stars",0),"icon":""} for r in rows
    ]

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
