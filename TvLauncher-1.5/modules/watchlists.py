import io
import json
import re
from time import monotonic
from unicodedata import normalize
from pathlib import Path
from urllib.parse import urlencode, urljoin, urlsplit

import requests
from PIL import Image
from .smooth_scroll import SmoothScroll
from PyQt6.QtCore import QTimer, Qt, QSize, QRunnable, QUrl, QUrlQuery
from PyQt6.QtGui import QIcon, QKeySequence, QShortcut
from PyQt6.QtWidgets import (QFileDialog, QLineEdit, QComboBox, QScrollArea, QMessageBox, QHBoxLayout, QInputDialog, QLabel, QListWidget,
                             QListWidgetItem, QListView, QMenu, QVBoxLayout, QWidget)

from .control_theme import MENU, PRIMARY
from .site_art import Metadata, Signals, cache_path, fetch
from .provider_backup import search_title
from .profile_backup import preserve_damaged_file


# Read the rendered title page, including metadata inserted by single-page sites.
PAGE_INFO = """(() => {
 const meta = key => document.querySelector('meta[property="'+key+'"],meta[name="'+key+'"]')?.content;
 const image = document.querySelector('video[poster]')?.poster || meta('og:image') ||
               meta('twitter:image') || document.querySelector('main img[src*="/t/p/"], img[class*="poster" i], img[alt*="poster" i]')?.currentSrc;
 return {url:location.href, catalog:window.__channelroomCatalogLink?.(), title:window.__channelroomMovieTitle?.() || document.querySelector('main h1,h1')?.innerText ||
         meta('og:title') || document.title, image:image ? new URL(image,document.baseURI).href : ''};
})()"""


class PosterMetadata(Metadata):
    def handle_starttag(self, tag, attrs):
        super().handle_starttag(tag, attrs)
        values = dict(attrs)
        if tag == "video" and values.get("poster"):
            self.images.setdefault("poster", values["poster"])
        if tag == "img" and "poster" in ((values.get("class") or "") + (values.get("alt") or "")).lower():
            source = values.get("data-src") or values.get("src")
            if source:
                self.images.setdefault("poster", source)


def catalog_poster(title, address):
    """Find an unambiguous film or series page with portrait artwork."""
    term = search_title(title)
    if len(term) < 2 or term.isdecimal():
        return ""
    year = re.search(r"\(((?:19|20)\d{2})\)", title)
    kind = re.search(r"/(movie|tv|show|series)/", urlsplit(address).path, re.I)
    expected = "film" if kind and kind[1].lower() == "movie" else "series" if kind else ""
    if not expected and re.search(r"\b(?:season|episode|s\d+e\d+)\b", title, re.I):
        expected = "series"
    query = f"{term} {year[1] if year else ''} {expected}".strip()
    data, _ = fetch("https://en.wikipedia.org/w/api.php?" + urlencode({
        "action": "query", "generator": "search", "gsrsearch": query,
        "gsrlimit": 12, "gsrnamespace": 0, "prop": "pageimages|pageterms",
        "wbptterms": "description", "piprop": "thumbnail", "pilicense": "any",
        "pithumbsize": 320, "pilimit": 12, "format": "json", "formatversion": 2,
    }), 256 * 1024)
    comparable = lambda text: re.sub(r"[\W_]+", "", normalize("NFKC", text).casefold())
    matches = []
    for page in json.loads(data).get("query", {}).get("pages", []):
        description = " ".join(page.get("terms", {}).get("description", []))
        label = str(page.get("title") or "")
        base = re.sub(r"\s+\([^)]*\)$", "", label)
        medium = re.search(r"\b(film|(?:television|TV|web|drama)\s+(?:drama|series|show))\b", label + " " + description, re.I)
        if comparable(base) != comparable(term) or not medium:
            continue
        if expected and (medium[1].lower() == "film") != (expected == "film"):
            continue
        years = re.findall(r"\b(?:19|20)\d{2}\b", label + " " + description)
        if year and year[1] not in years:
            continue
        matches.append(page)
    if len(matches) != 1:
        return ""
    thumbnail = matches[0].get("thumbnail") or {}
    width, height = thumbnail.get("width"), thumbnail.get("height")
    if not isinstance(width, int) or not isinstance(height, int) or width > height:
        return ""
    url = urljoin("https://en.wikipedia.org/", thumbnail.get("source") or "")
    return url if urlsplit(url).hostname in ("upload.wikimedia.org", "thumb.wikimedia.org") else ""


class Poster(QRunnable):
    def __init__(self, url, image, dest, title=""):
        super().__init__()
        self.url, self.image, self.dest = url, image, dest
        self.title = title
        self.signals = Signals()

    def run(self):
        try:
            image = self.image
            if not image:
                try:
                    html, base = fetch(self.url, 1024*1024)
                    metadata = PosterMetadata()
                    metadata.feed(html.decode("utf-8", "replace"))
                    candidate = metadata.images.get("poster") or metadata.images.get("og:image") or metadata.images.get("twitter:image")
                    if candidate:
                        image = urljoin(base, candidate)
                except (OSError, ValueError, requests.RequestException):
                    pass
            if image and self.save_image(image):
                return
            fallback = catalog_poster(self.title, self.url)
            if fallback:
                self.save_image(fallback)
        except (OSError, ValueError, requests.RequestException, Image.DecompressionBombError):
            pass
        finally:
            self.signals.done.emit(self.url,"")

    def save_image(self, url):
        try:
            data, _ = fetch(url, 8*1024*1024)
            with Image.open(io.BytesIO(data)) as picture:
                if picture.width*picture.height > 20000000:
                    return False
                picture.thumbnail((480,480))
                temp = self.dest.with_suffix(".tmp")
                picture.convert("RGB").save(temp,"JPEG",quality=88)
                temp.replace(self.dest)
                return True
        except (OSError, ValueError, requests.RequestException, Image.DecompressionBombError):
            return False


class Watchlists(QWidget):
    def __init__(self, room):
        super().__init__()
        self.room = room
        self.file = room.data/"watchlists.json"
        self.covers = room.data/"list-posters"
        self.covers.mkdir(exist_ok=True)
        self.lists_need_recovery = False
        try:
            saved = json.loads(self.file.read_text(encoding="utf-8-sig"))
            if not isinstance(saved, dict):
                raise ValueError("Expected a collection of named lists")
            self.lists = {
                name: {link: title for link, title in entries.items() if isinstance(title, str)}
                for name, entries in saved.items() if name.strip() and isinstance(entries, dict)
            }
            self.lists_need_recovery = self.lists != saved
            if self.lists_need_recovery and not self.lists:
                self.lists = {"Watch later": {}}
        except FileNotFoundError:
            self.lists = {"Watch later": {}}
        except (OSError, ValueError):
            self.lists = {"Watch later": {}}
            self.lists_need_recovery = True
        self.autosave_timer = QTimer(self)
        self.autosave_timer.setInterval(10 * 60 * 1000)
        self.autosave_timer.timeout.connect(self.autosave)
        self.autosave_timer.start()
        self.jobs = {}
        self.poster_attempts = {}
        self.pending = None
        self.added_notices = {}
        layout = QVBoxLayout(self)
        layout.setContentsMargins(36,28,36,24)
        layout.setSpacing(20)
        row = QHBoxLayout()
        layout.addLayout(row)
        room.button(row,"← Back",room.leave_lists)
        back = QShortcut(QKeySequence("Escape"), self)
        back.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        back.activated.connect(room.leave_lists)
        heading = QLabel("My Lists")
        heading.setStyleSheet("font:600 36px 'DM Sans';color:#f6f6fb")
        row.addWidget(heading)
        row.addStretch()
        room.button(row,"+ New list",self.create_list).setStyleSheet(PRIMARY)
        self.query = QLineEdit()
        self.query.setProperty("controllerSearch", True)
        self.query.installEventFilter(room)
        self.query.setPlaceholderText("Search all lists and titles")
        self.query.setClearButtonEnabled(True)
        row.insertWidget(3,self.query)
        room.button(row,"Import",self.import_lists)
        room.button(row,"Export",self.export_lists)
        self.undo_change = None
        self.undo_bar = QWidget()
        undo_row = QHBoxLayout(self.undo_bar)
        undo_row.setContentsMargins(0, 0, 0, 0)
        self.undo_message = QLabel()
        self.undo_message.setTextFormat(Qt.TextFormat.PlainText)
        self.undo_message.setWordWrap(True)
        undo_row.addWidget(self.undo_message, 1)
        self.undo_button = room.button(undo_row, "Undo", self.undo_last_change)
        self.undo_button.setToolTip("Use D-pad Up, then Select, or press Ctrl+Z.")
        self.undo_timer = QTimer(self)
        self.undo_timer.setSingleShot(True)
        self.undo_timer.timeout.connect(self.clear_undo)
        shortcut = QShortcut(QKeySequence("Ctrl+Z"), self)
        shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        shortcut.activated.connect(self.undo_last_change)
        self.undo_bar.hide()
        layout.addWidget(self.undo_bar)
        self.query.textChanged.connect(self.filter_rows)
        self.row_filters = {}
        self.scroll = QScrollArea()
        SmoothScroll(self.scroll)
        self.scroll.setWidgetResizable(True)
        self.scroll.setStyleSheet("QScrollArea {background:transparent;border:0}")
        layout.addWidget(self.scroll)
        self.rows = {}
        self.refresh()

    def autosave(self):
        try:
            self.save()
        except OSError:
            import logging
            logging.exception("Could not autosave My Lists")

    def save(self):
        self.write_lists(self.lists)

    def write_lists(self, lists):
        if self.lists_need_recovery:
            preserve_damaged_file(self.file)
            self.lists_need_recovery = False
        tmp = self.file.with_suffix(".tmp")
        tmp.write_text(json.dumps(lists,ensure_ascii=False),encoding="utf-8")
        tmp.replace(self.file)

    def clear_undo(self):
        self.undo_change = None
        if self.undo_button.hasFocus():
            self.query.setFocus()
        self.undo_bar.hide()

    def commit_list_change(self, updated, affected, description):
        def snapshot(lists):
            return {name: tuple(lists[name].items()) if name in lists else None for name in affected}

        before, after = snapshot(self.lists), snapshot(updated)
        if before == after:
            return False
        try:
            self.write_lists(updated)
        except OSError as error:
            QMessageBox.warning(self, "Could not save lists", str(error))
            return False
        self.undo_change = tuple(self.lists), before, after
        self.lists = updated
        self.refresh()
        self.undo_message.setText(description)
        self.undo_button.show()
        self.undo_bar.show()
        self.undo_timer.start(10000)
        return True

    def undo_last_change(self):
        if self.undo_change is None or not self.isVisible():
            return
        order, before, after = self.undo_change
        current = {name: tuple(self.lists[name].items()) if name in self.lists else None for name in after}
        if current != after:
            self.undo_change = None
            self.undo_button.hide()
            self.undo_message.setText("The list changed again. Your latest changes are saved.")
            self.undo_timer.start(3200)
            return
        restored = dict(self.lists)
        for name, entries in before.items():
            if entries is None:
                restored.pop(name, None)
            else:
                restored[name] = dict(entries)
        restored = {name: restored[name] for name in dict.fromkeys((*order, *restored)) if name in restored}
        try:
            self.write_lists(restored)
        except OSError as error:
            QMessageBox.warning(self, "Could not undo list change", str(error))
            return
        self.lists = restored
        self.undo_timer.stop()
        self.clear_undo()
        self.refresh()

    def export_lists(self):
        path, _ = QFileDialog.getSaveFileName(self, "Export lists", "Channelroom lists.json", "JSON files (*.json)")
        if path:
            try:
                Path(path).write_text(json.dumps(self.lists, ensure_ascii=False, indent=2), encoding="utf-8")
            except OSError as error:
                QMessageBox.warning(self, "Export lists", str(error))

    def import_lists(self):
        path, _ = QFileDialog.getOpenFileName(self, "Import lists", "", "JSON files (*.json)")
        if not path:
            return
        try:
            imported = json.loads(Path(path).read_text(encoding="utf-8-sig"))
            if not isinstance(imported, dict):
                raise ValueError("Expected a collection of named lists.")
            merged = {name: dict(entries) for name, entries in self.lists.items()}
            for name, entries in imported.items():
                if not name.strip() or not isinstance(entries, dict):
                    raise ValueError("Each list needs a name and a collection of titles.")
                target = merged.setdefault(name, {})
                for link, title in entries.items():
                    url = QUrl(link)
                    if not isinstance(title, str) or not url.isValid() or url.scheme() not in ("http", "https") or not url.host() or url.userInfo():
                        raise ValueError("A saved title or website address is invalid.")
                    target.setdefault(link, title)
            self.write_lists(merged)
            self.lists = merged
            self.refresh()
        except (ValueError, OSError) as error:
            QMessageBox.warning(self, "Import lists", str(error))

    def create_list(self):
        name, ok = QInputDialog.getText(self.room,"New list","List name")
        name = name.strip()
        if not ok or not name:
            return None
        if name not in self.lists:
            self.lists[name] = {}
            self.save()
        self.refresh()
        return name

    def menu(self, button):
        url = self.room.last_page
        menu = QMenu(button)
        menu.setStyleSheet(MENU)
        actions = {}
        for name, items in self.lists.items():
            action = menu.addAction(name.replace("&","&&"))
            action.setCheckable(True)
            action.setChecked(url in items)
            actions[action] = name
        menu.addSeparator()
        new = menu.addAction("Create new list…")
        choice = menu.exec(button.mapToGlobal(button.rect().bottomLeft()))
        name = self.create_list() if choice is new else actions.get(choice)
        if name:
            self.add(name,url)

    @staticmethod
    def without_timestamp(address):
        clean = QUrl(address)
        query = QUrlQuery(clean)
        for key, _ in query.queryItems():
            if key.casefold() in ("t", "timestamp", "start", "time"):
                query.removeAllQueryItems(key)
        clean.setQuery(query)
        if re.match(r"^(?:t|timestamp|start|time)=", clean.fragment(), re.I):
            clean.setFragment(None)
        return clean

    @staticmethod
    def fallback_title(address):
        leaf = address.fileName()
        if leaf.isdecimal():
            path = address.path().casefold()
            if "/movie/" in path:
                return "Saved movie"
            if any(part in path for part in ("/tv/", "/show/", "/series/")):
                return "Saved show"
            return "Saved title"
        return leaf or address.host()

    def add(self,name,url):
        from PyQt6.QtCore import QUrl
        import sys
        address = QUrl(url)
        if address.scheme() not in ("http","https") or not address.host() or address.userInfo():
            return
        address = self.without_timestamp(address)
        url = bytes(address.toEncoded()).decode("ascii")
        # Save the link immediately, even if a page has no metadata.
        entries = self.lists[name]
        previous = next((link for link in entries if self.without_timestamp(link) == address), None)
        if previous:
            del entries[previous]
            self.added_notices.pop((name, previous), None)
            self.save()
            self.refresh()
            return
        known_title = next((mark.get("title") for mark in self.room.history
                            if self.without_timestamp(mark["key"]) == address and mark.get("title")), None)
        entries[url] = known_title or self.fallback_title(address)
        self.save()
        self.refresh()
        token = object()
        self.added_notices[name, url] = token
        QTimer.singleShot(950, lambda: self.show_added(name, url, token))
        self.pending = url
        if sys.platform == "win32":
            self.room.browser.command(9,"chrome.webview.postMessage({channelroomList:"+PAGE_INFO+"})")
        else:
            self.room.page.runJavaScript(PAGE_INFO,self.metadata)

    def show_added(self, name, url, token):
        key = (name, url)
        if self.added_notices.get(key) is not token:
            return
        del self.added_notices[key]
        title = self.lists.get(name, {}).get(url)
        if title:
            self.room.notice(f"Added {title}\nto {name}", corner=True, timeout=2400)

    def repair_title(self, address, title):
        current = self.without_timestamp(address)
        changed = False
        for entries in self.lists.values():
            for link, old in entries.items():
                saved = self.without_timestamp(link)
                if saved == current or (saved.host() == current.host() and saved.path() == current.path()
                        and saved.host().lower() in ("flystream.net", "www.flystream.net")
                        and saved.path().startswith("/movie/")):
                    if old in (saved.fileName(), saved.host(), link, self.fallback_title(saved)) and old != title:
                        entries[link] = title
                        changed = True
        if changed:
            self.save()
            self.refresh()

    def metadata(self, result):
        from PyQt6.QtCore import QUrl
        if not isinstance(result,dict):
            return
        url = bytes(self.without_timestamp(result.get("url","")).toEncoded()).decode("ascii")
        if url != self.pending:
            return
        self.pending = None
        self.room.remember_catalog(url,result.get("catalog"))
        self.room.save()
        observed_title = result.get("title")
        if isinstance(observed_title, str) and observed_title.strip():
            title = observed_title.strip()[:300]
            leaf = QUrl(url).fileName()
            if not (title == leaf and leaf.isdecimal()):
                for entries in self.lists.values():
                    if url in entries:
                        entries[url] = title
        self.save()
        self.refresh()
        for (name, link), token in list(self.added_notices.items()):
            if link == url:
                self.show_added(name, link, token)
        image = result.get("image")
        title = next((entries[url] for entries in self.lists.values() if url in entries), "")
        self.queue_poster(url, title, image if isinstance(image,str) and image.startswith(("https://","http://")) else "")

    def queue_poster(self, url, title, image=""):
        path = cache_path(self.covers, url)
        if path.exists() or cache_path(self.room.data/"custom-art", url).exists() or url in self.jobs:
            return
        now = monotonic()
        previous_title, last = self.poster_attempts.get(url, ("", -600))
        if not image and title == previous_title and now - last < 600:
            return
        self.poster_attempts[url] = (title, now)
        job = Poster(url, image, path, title)
        self.jobs[url] = job
        job.signals.done.connect(self.poster_ready)
        self.room.pool.start(job)

    def artwork_path(self, url):
        override = cache_path(self.room.data/"custom-art", url)
        if override.is_file():
            return override
        poster = cache_path(self.covers, url)
        if poster.exists():
            return poster
        frame = cache_path(self.room.resume_frames, url)
        if frame.exists():
            return frame
        target = QUrl(url)
        for entry in self.room.history:
            other = QUrl(entry["key"])
            for address in (target, other):
                query = QUrlQuery(address)
                for key in ("play", "t", "timestamp", "start"):
                    query.removeAllQueryItems(key)
                address.setQuery(query)
            if target == other:
                frame = cache_path(self.room.resume_frames, entry["key"])
                if frame.exists():
                    return frame
        return self.room.assets/"icons"/"channelroom.png"

    def showEvent(self, event):
        super().showEvent(event)
        for entries in self.lists.values():
            for url, title in entries.items():
                self.queue_poster(url, title)

    def poster_ready(self,url,_):
        self.jobs.pop(url,None)
        path = self.artwork_path(url)
        if path.exists():
            icon = QIcon(str(path))
            for grid in self.rows.values():
                for index in range(grid.count()):
                    item = grid.item(index)
                    if item.data(Qt.ItemDataRole.UserRole) == url:
                        item.setIcon(icon)

    def sort_box(self,label):
        box = QComboBox()
        box.setAccessibleName(label)
        box.setToolTip(label)
        box.addItems(["Saved order","Reverse saved order","A–Z","Z–A"])
        return box

    @staticmethod
    def ordered(keys,mode,label):
        keys = list(keys)
        if mode == 1:
            keys.reverse()
        elif mode in (2,3):
            keys.sort(key=lambda k:label(k).casefold(),reverse=mode==3)
        return keys

    def filter_rows(self):
        query = self.query.text().strip().casefold()
        visible = 0
        for name,grid in self.rows.items():
            field,sort = self.row_controls[name]
            local = field.text().strip().casefold()
            self.row_filters[name] = (field.text(),sort.currentIndex())
            matched = False
            for i in range(grid.count()):
                item = grid.item(i)
                title = item.text().casefold()
                global_match = query in name.casefold() or query in title
                matched |= global_match
                item.setHidden(not global_match or local not in title)
            if grid.currentItem() and grid.currentItem().isHidden():
                grid.setCurrentRow(next((i for i in range(grid.count()) if not grid.item(i).isHidden()),-1))
            show = not query or matched or query in name.casefold()
            self.sections[name].setVisible(show)
            visible += show
        self.no_results.setVisible(not visible)

    def refresh(self):
        content = QWidget()
        content.setObjectName("listShelves")
        content.setStyleSheet("QWidget#listShelves {background:#15181e;} QWidget#posterShelf {background:#22252b;border:1px solid #52555b;border-radius:14px;}")
        layout = QVBoxLayout(content)
        layout.setContentsMargins(4,8,12,20)
        layout.setSpacing(18)
        self.rows.clear()
        self.row_controls = {}
        self.sections = {}
        self.edit_buttons = {}
        for name, entries in self.lists.items():
            section = QWidget()
            section.setObjectName("posterShelf")
            self.sections[name] = section
            stack = QVBoxLayout(section)
            stack.setContentsMargins(16,12,16,12)
            stack.setSpacing(10)
            layout.addWidget(section)
            header = QHBoxLayout()
            label = QLabel(name)
            label.setTextFormat(Qt.TextFormat.PlainText)
            label.setStyleSheet("font:600 25px 'DM Sans';color:#f4f6ff")
            header.addWidget(label)
            header.addStretch()
            field = QLineEdit()
            field.setProperty("controllerSearch", True)
            field.installEventFilter(self.room)
            field.setPlaceholderText("Search this list")
            field.setAccessibleName("Search "+name)
            field.setClearButtonEnabled(True)
            field.setMaximumWidth(230)
            sort = self.sort_box("Sort titles in "+name)
            text,mode = self.row_filters.get(name,("",0))
            field.setText(text)
            sort.setCurrentIndex(mode)
            header.addWidget(field)
            header.addWidget(sort)
            self.row_controls[name] = (field,sort)
            field.textChanged.connect(self.filter_rows)
            sort.currentIndexChanged.connect(lambda _,n=name:self.change_sort(n))
            edit = self.room.button(header,"Edit list",lambda _, n=name: self.edit_from_button(n))
            section.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            section.customContextMenuRequested.connect(
                lambda point, n=name, widget=section: self.edit(n, widget.mapToGlobal(point), False)
            )
            self.edit_buttons[name] = edit
            edit.setAccessibleName("Edit list "+name)
            stack.addLayout(header)
            grid = QListWidget()
            self.rows[name] = grid
            grid.setAccessibleName(name)
            grid.setViewMode(QListView.ViewMode.IconMode)
            grid.setWrapping(False)
            grid.setMovement(QListView.Movement.Static)
            grid.setFixedHeight(260)
            grid.setIconSize(QSize(152,192))
            grid.setGridSize(QSize(184,234))
            grid.setStyleSheet("QListWidget {background:transparent;border:0;font:500 16px 'DM Sans'}"
                               "QListWidget::item {margin:3px;background:#1c1f25;border:2px solid transparent;border-radius:10px;padding:5px}"
                               "QListWidget::item:hover {background:#3a3d43}"
                               "QListWidget::item:selected {background:#41444a;border-color:#cdd0d6}")
            grid.setWordWrap(True)
            SmoothScroll(grid, horizontal=True)
            grid.itemClicked.connect(self.open_item)
            grid.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            grid.customContextMenuRequested.connect(lambda point,n=name,g=grid:self.edit_at(n,g,point))
            for key in ("Space","Return"):
                shortcut = QShortcut(QKeySequence(key),grid)
                shortcut.setContext(Qt.ShortcutContext.WidgetShortcut)
                shortcut.activated.connect(lambda g=grid:self.open_item(g.currentItem()))
            for key in ("Menu", "Shift+F10"):
                shortcut = QShortcut(QKeySequence(key), grid)
                shortcut.setContext(Qt.ShortcutContext.WidgetShortcut)
                shortcut.activated.connect(lambda g=grid: self.open_tile_menu(g))
            for url in self.ordered(entries,mode,entries.get):
                title = entries[url]
                icon = QIcon(str(self.artwork_path(url)))
                item = QListWidgetItem(icon,title,grid)
                item.setData(Qt.ItemDataRole.UserRole,url)
                item.setToolTip(title)
            stack.addWidget(grid)
            grid.setVisible(bool(entries))
            if entries:
                grid.setCurrentRow(0)
            else:
                stack.addWidget(QLabel("No saved titles"))
        self.no_results = QLabel("No matching lists or titles" if self.lists else "Create a list to save movies and shows.")
        layout.addWidget(self.no_results)
        layout.addStretch()
        previous = self.scroll.takeWidget()
        if previous:
            previous.hide()
            previous.deleteLater()
        self.scroll.setWidget(content)
        self.filter_rows()

    def change_sort(self,name):
        field,sort = self.row_controls[name]
        self.row_filters[name] = (field.text(),sort.currentIndex())
        self.refresh()

    def edit_from_button(self, name):
        button = self.edit_buttons[name]
        self.edit(name, button.mapToGlobal(button.rect().bottomLeft()))

    def edit_at(self,name,grid,point):
        item = grid.itemAt(point)
        if item:
            grid.setCurrentItem(item)
        self.edit(name,grid.viewport().mapToGlobal(point), item is not None)

    def open_tile_menu(self, focus):
        for name, grid in self.rows.items():
            if focus and (focus is grid or grid.isAncestorOf(focus)) and grid.currentItem():
                item = grid.currentItem()
                grid.scrollToItem(item)
                self.edit(name, grid.viewport().mapToGlobal(grid.visualItemRect(item).center()), True)
                return True
        return False

    def edit(self,name,position,include_title=False):
        grid = self.rows[name]
        menu = QMenu(self)
        menu.setStyleSheet(MENU)
        rename = menu.addAction("Rename list…")
        delete = menu.addAction("Delete list…")
        item = grid.currentItem() if include_title else None
        if item:
            url = item.data(Qt.ItemDataRole.UserRole)
            menu.addSeparator()
            self.room.artwork_actions(menu, url)
            backup = menu.addAction("Other ways to watch…")
            title = menu.addAction("Rename selected title…")
            remove = menu.addAction("Remove selected title")
            first = menu.addAction("Move selected title to front")
            move_to = menu.addAction("Move to another list…")
            move_to.setEnabled(len(self.lists) > 1)
        def apply_choice(choice):
            if not choice:
                return
            entries = self.lists[name]
            if choice == rename:
                new,ok = QInputDialog.getText(self,"Rename list","List name",text=name)
                new = new.strip()
                if not ok or not new or new == name:
                    return
                if new in self.lists:
                    QMessageBox.information(self,"Rename list","That list name is already in use.")
                    return
                self.lists = {new if k==name else k:v for k,v in self.lists.items()}
            elif choice == delete:
                if QMessageBox.question(self,"Delete list",f'Delete “{name}” and its saved links?',
                                        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                                        QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
                    return
                updated = dict(self.lists)
                del updated[name]
                self.commit_list_change(updated, (name,), f"Deleted “{name}”")
                return
            else:
                if choice == backup:
                    self.room.try_provider(url,entries[url])
                    return
                if choice == move_to:
                    self.move_to_list(name, url)
                    return
                if choice == remove:
                    updated = {**self.lists, name: dict(entries)}
                    title_text = updated[name].pop(url)
                    self.commit_list_change(updated, (name,), f"Removed “{title_text}” from “{name}”")
                    return
                elif choice == first:
                    updated = {**self.lists, name: {url: entries[url], **entries}}
                    self.commit_list_change(updated, (name,), f"Moved “{entries[url]}” to the front")
                    return
                elif choice == title:
                    new,ok = QInputDialog.getText(self,"Rename title","Title",text=entries[url])
                    if not ok or not new.strip():
                        return
                    entries[url] = new.strip()
            self.save()
            self.refresh()

        menu.triggered.connect(apply_choice)
        self.room.show_context_menu(menu,position,grid)
        menu.setActiveAction(rename)

    def move_to_list(self, name, url):
        from PyQt6.QtGui import QKeySequence, QShortcut
        from PyQt6.QtWidgets import QDialog
        dialog = QInputDialog(self)
        dialog.setWindowTitle("Move to another list")
        dialog.setLabelText(self.lists[name][url])
        destinations = [target for target in self.lists if target != name]
        if not destinations:
            return
        dialog.setOption(QInputDialog.InputDialogOption.UseListViewForComboBoxItems)
        dialog.setComboBoxItems(destinations)
        dialog.setTextValue(destinations[0])
        shortcut = QShortcut(QKeySequence("Space"), dialog)
        shortcut.activated.connect(dialog.accept)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        target = dialog.textValue()
        if target not in self.lists or target == name or url not in self.lists.get(name, {}):
            return
        updated = {**self.lists, name: dict(self.lists[name]), target: dict(self.lists[target])}
        title = updated[name].pop(url)
        updated[target].setdefault(url, title)
        if not self.commit_list_change(updated, (name, target), f"Moved “{title}” to “{target}”"):
            return
        grid = self.rows[target]
        for index in range(grid.count()):
            item = grid.item(index)
            if item.data(Qt.ItemDataRole.UserRole) == url:
                grid.setCurrentItem(item)
                grid.scrollToItem(item)
                grid.setFocus()
                break

    def open_item(self,item):
        if item:
            self.room.open_saved(item.data(Qt.ItemDataRole.UserRole),item.text())
