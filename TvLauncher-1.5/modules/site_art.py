import hashlib
import io
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit

import requests
from PIL import Image, ImageOps
from PyQt6.QtCore import QObject, QRunnable, pyqtSignal


class Metadata(HTMLParser):
    def __init__(self):
        super().__init__()
        self.images = {}

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        key = values.get("property") or values.get("name")
        if tag == "meta" and key in ("og:image", "twitter:image") and values.get("content"):
            self.images.setdefault(key, values["content"])
        if tag == "link" and "icon" in (values.get("rel") or "").lower() and values.get("href"):
            self.images.setdefault("icon", values["href"])


def fetch(url, limit):
    if urlsplit(url).scheme not in ("http", "https"):
        raise ValueError("Unsupported artwork location")
    with requests.get(url, timeout=(4, 6), stream=True, headers={"User-Agent":"Mozilla/5.0 (compatible; Channelroom/2.0)"}) as response:
        response.raise_for_status()
        buffer = bytearray()
        for chunk in response.iter_content(32768):
            buffer.extend(chunk)
            if len(buffer) >= limit:
                break
        return bytes(buffer[:limit]), response.url


def cache_path(directory, url):
    return directory / (hashlib.sha256(url.encode()).hexdigest() + ".jpg")


class Signals(QObject):
    done = pyqtSignal(str, str)


class Artwork(QRunnable):
    def __init__(self, url, path):
        super().__init__()
        self.url, self.path = url, path
        self.signals = Signals()

    def run(self):
        result = ""
        try:
            html, base = fetch(self.url, 512*1024)
            meta = Metadata()
            meta.feed(html.decode("utf-8", "replace"))
            for key in ("og:image", "twitter:image"):
                value = meta.images.get(key, "/favicon.ico" if key == "fallback" else "")
                if not value:
                    continue
                try:
                    data, _ = fetch(urljoin(base, value), 4*1024*1024)
                    with Image.open(io.BytesIO(data)) as image:
                        if image.width*image.height > 18000000:
                            continue
                        if image.width < 640 or image.height < 320 or image.width/image.height < 1.25:
                            continue
                        card = ImageOps.fit(image.convert("RGB"), (560,315))
                        tmp = self.path.with_suffix(".tmp")
                        card.save(tmp,"JPEG",quality=86)
                        tmp.replace(self.path)
                    result = str(self.path)
                    break
                except (ValueError, OSError, requests.RequestException, Image.DecompressionBombError):
                    continue
        except (ValueError, OSError, requests.RequestException):
            pass
        finally:
            self.signals.done.emit(self.url,result)
