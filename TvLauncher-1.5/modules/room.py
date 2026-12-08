import json
import base64
from PIL import Image, ImageFilter
import math
import random
import re
from hashlib import sha256
import sys
from datetime import datetime
from time import monotonic
from pathlib import Path

from .channelroom_release import ReleaseCheck, preferences, TUNING, complete_config
from .smooth_scroll import SmoothScroll
from .control_theme import SLIDERS
from PyQt6.QtCore import QVariantAnimation, QEasingCurve, QObject, QPoint, QRectF, Qt, QSize, QElapsedTimer, QTimer, QThreadPool, QUrl, QUrlQuery, pyqtSignal
from PyQt6.QtGui import QImage, QLinearGradient, QFont, QFontDatabase, QPainter,QPixmap,QColor,QCursor,QIcon, QShortcut, QKeySequence, QKeyEvent, QPainterPath, QTextLayout, QTextOption
from PyQt6.QtWidgets import (QWidget,QGridLayout,QVBoxLayout,QHBoxLayout,QStackedWidget,QLabel,QPushButton,
                             QLineEdit,QListWidget,QListWidgetItem,QListView,QAbstractItemView,QComboBox,QSlider,QInputDialog,QMessageBox,QMenu,QApplication,QProgressBar,QFrame,QScrollArea,QGraphicsDropShadowEffect,QSizePolicy)
from .control_theme import CONTROLS, MENU
from . import streaming, provider_backup
from .grid_card import GridCard
from .profile_backup import preserve_damaged_file
from .site_art import Artwork, cache_path

STAR_PREFIX = {2: "🌟  ", 1: "⭐  "}
ROLE = Qt.ItemDataRole.UserRole


def shelf_value(value, default, minimum, maximum):
    return max(minimum, min(maximum, value)) if type(value) is int else default


STYLE = """
QWidget#room {background:transparent;color:white;}
QLabel {color:#eef0f6;}
QLineEdit,QPushButton,QComboBox {color:#edf0f8;border:1px solid #414a5a;
 border-radius:9px;padding:8px 13px;font:500 17px 'DM Sans';background:#242b38;}
QLineEdit {background:#131923;selection-background-color:#505e89;}
QComboBox {background:#202733;}
QPushButton:disabled {color:#8992a3;background:#20252f;}

QPushButton:hover:enabled {background:#364158;border-color:#a9c5ff;}
QPushButton:checked {background:#34415f;} QPushButton:focus,QLineEdit:focus,QComboBox:focus {border:2px solid #c8cdff;padding:7px 12px;}
QListWidget {background:transparent;color:#ddd;border:0;outline:0;font:600 17px 'Segoe UI';}
QListWidget::item {background:#22252c;border:3px solid transparent;border-radius:14px;padding:4px;}
QListWidget::item:selected {border-color:white;background:#39414e;color:white;}
"""
def generic_title(title):
    return bool(re.match(r"^fly\s*stream\s*[-|–—:]\s*(?:watch|free|movies)", title or "", re.I))


def provider_search_title(*candidates):
    for value in candidates:
        if not isinstance(value, str):
            continue
        title = value.strip()
        if (title and not generic_title(title)
                and QUrl(title).scheme() not in ("http", "https")
                and not re.fullmatch(r"(?:[\w-]+\.)+[a-z]{2,}(?::\d+)?(?:[/?#].*)?", title, re.I)):
            return title
    return ""


def settings_page(address):
    url = QUrl(address)
    route = url.path() + "/" + url.fragment().split("?")[0]
    return "settings" in route.lower().split("/")


def watching_id(address):
    url = QUrl(address)
    query = QUrlQuery(url)
    for key in ("t", "start", "play", "timestamp", "source", "server", "provider", "quality", "lang", "language"):
        query.removeAllQueryItems(key)
    url.setQuery(query)
    parts = url.path().strip("/").split("/")
    if len(parts) >= 2 and parts[0] in ("tv", "show", "series") and parts[1]:
        return (url.host(), parts[0], parts[1])
    return url.toString()

def watching_keys(mark):
    address = mark["key"]
    keys = {watching_id(address)}
    title = provider_search_title(mark.get("title"))
    host = QUrl(address).host().lower().removeprefix("www.")
    if title and host:
        title = provider_backup.search_title(title).casefold()
        normalized = " ".join(re.findall(r"[^\W_]+", title))
        if normalized and normalized.replace(" ", "") not in (host.split(".")[0], re.sub(r"[^\w]", "", host)):
            keys.add((host, "title", normalized))
    return keys


def watching_title(address, title, catalog=""):
    title = " ".join((title or "").split())
    marker = provider_backup.EPISODE_SUFFIX.search(provider_backup.without_release_year(title))
    coordinates = None
    for url in (address, catalog):
        if not isinstance(url, str) or not url:
            continue
        try:
            coordinates = provider_backup.episode_coordinates(url, title)
        except ValueError:
            continue
        if coordinates:
            break
    if coordinates:
        season, episode = coordinates
        return provider_backup.search_title(title), f"Season {season} · Episode {episode}"
    if marker and marker.start() > 0:
        season = re.search(r"(?:season[\s.]*|s)(\d+)", marker[0], re.I)
        episode = re.search(r"(?:episode|ep|e)[\s.]*(\d+)", marker[0], re.I)
        parts = [f"{name} {int(match[1])}" for name, match in (("Season", season), ("Episode", episode)) if match]
        if parts:
            return provider_backup.search_title(title), " · ".join(parts)
    return title, ""


class ResumeArtwork(QWidget):
    def __init__(self):
        super().__init__()
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Expanding)
        self.setMinimumHeight(1)
        self.source = None
        self.pixmap = QPixmap()
        self.contain = False

    def set_artwork(self, path, contain):
        try:
            stamp = path.stat().st_mtime_ns
        except OSError:
            stamp = None
        source = (path, stamp, contain)
        if source != self.source:
            self.source = source
            self.contain = contain
            self.pixmap = QPixmap(str(path))
            self.update()

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        target = QRectF(self.rect())
        clip = QPainterPath()
        clip.addRoundedRect(target, 7, 7)
        painter.setClipPath(clip)
        painter.fillRect(target, QColor("#101d2e"))
        image = self.pixmap
        if image.isNull() or target.isEmpty():
            return
        source = QRectF(image.rect())
        if self.contain:
            size = image.size().scaled(self.size() * .82, Qt.AspectRatioMode.KeepAspectRatio)
            center = target.center()
            target.setSize(QRectF(0, 0, size.width(), size.height()).size())
            target.moveCenter(center)
        else:
            size = self.size().scaled(image.size(), Qt.AspectRatioMode.KeepAspectRatio)
            source = QRectF(0, 0, size.width(), size.height())
            source.moveCenter(QRectF(image.rect()).center())
        painter.drawPixmap(target, image, source)


def unique_history(entries):
    seen = set()
    result = []
    for mark in entries:
        keys = watching_keys(mark)
        if keys.isdisjoint(seen):
            result.append(mark)
        seen.update(keys)
    return result


def valid_progress(mark):
    return (isinstance(mark, dict) and isinstance(mark.get("key"), str) and bool(mark["key"])
            and isinstance(mark.get("title", ""), str)
            and all(type(mark.get(field)) in (int, float) and 0 <= mark[field] < float("inf")
                    for field in ("position", "duration"))
            and mark["duration"] > 0)


def movie_preview(address, duration):
    url = QUrl(address)
    return (url.host().lower() in ("flystream.net", "www.flystream.net")
            and url.path().startswith("/movie/") and 0 < duration < 120)


class LibraryScreensaver(QObject):
    def __init__(self, room, minutes):
        super().__init__(room)
        self.room = room
        self.minutes = minutes
        self.screen = QWidget()
        self.screen.setStyleSheet("background:#06080c")
        self.screen.setCursor(Qt.CursorShape.BlankCursor)
        self.backdrop = QLabel(self.screen)
        self.backdrop.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.wallpaper = None
        self.badge = QWidget(self.screen)
        self.badge.setStyleSheet("background:transparent")
        content = QVBoxLayout(self.badge)
        logo = QLabel()
        logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        logo.setPixmap(QPixmap(str(room.assets/"icons"/"channelroom.png")).scaled(
            132,132,Qt.AspectRatioMode.KeepAspectRatio,Qt.TransformationMode.SmoothTransformation))
        content.addWidget(logo)
        self.clock = QLabel()
        self.clock.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.clock.setStyleSheet("color:#e0e5ee;font:32px 'Segoe UI'")
        content.addWidget(self.clock)
        self.details = QLabel()
        self.details.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.details.setTextFormat(Qt.TextFormat.PlainText)
        self.details.setStyleSheet("color:#d1daec;font:19px 'Segoe UI'")
        content.addWidget(self.details)
        self.elapsed = QElapsedTimer()
        room.stack.addWidget(self.screen)
        self.idle = QTimer(self)
        self.idle.setSingleShot(True)
        self.idle.timeout.connect(self.start)
        self.tick = QTimer(self)
        self.tick.setInterval(33)
        self.tick.timeout.connect(self.refresh)
        room.stack.currentChanged.connect(self.reset)
        QApplication.instance().installEventFilter(self)
        self.reset()

    def reset(self):
        self.idle.stop()
        if self.minutes and self.room.stack.currentIndex() == 0:
            self.idle.start(self.minutes * 60000)

    def start(self):
        room = self.room
        if (not room.isVisible() or not room.launcher.isActiveWindow() or
                room.launcher.settings_menu.is_open or QApplication.activeModalWidget()):
            self.reset()
            return
        if room.stack.currentIndex() == 0:
            room.stack.setCurrentWidget(self.screen)
            choices = list((room.assets/"wallpapers").glob("*.jpg"))
            alternatives = [path for path in choices if path != self.wallpaper]
            if choices:
                self.wallpaper = random.choice(alternatives or choices)
                self.background = QPixmap(str(self.wallpaper))
            self.backdrop_size = QSize()
            self.motion = [(random.random(),random.choice((-1,1))*random.uniform(32,65)) for _ in range(2)]
            self.elapsed.start()
            self.refresh()
            self.tick.start()

    def refresh(self):
        now = datetime.now()
        time_text = now.strftime("%I:%M %p").lstrip("0")
        lines = [now.strftime("%A, %B %d, %Y").replace(" 0"," ")]
        launcher = self.room.launcher
        weather = getattr(launcher, "weather_widget", None)
        if weather and launcher.config_data.get("show_weather", False):
            lines.append(weather.city_label.text())
            lines.append(" · ".join(filter(None,(weather.temp_label.text(),weather.condition_label.text()))))
        detail = "\n".join(filter(None,lines))
        if self.clock.text() != time_text or self.details.text() != detail:
            self.clock.setText(time_text)
            self.details.setText(detail)
            self.badge.adjustSize()
        if self.backdrop_size != self.screen.size() and self.wallpaper:
            self.backdrop_size = self.screen.size()
            self.backdrop.setGeometry(self.screen.rect())
            image = self.background.scaled(self.backdrop_size,Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                                           Qt.TransformationMode.SmoothTransformation)
            if not image.isNull():
                painter = QPainter(image)
                painter.fillRect(image.rect(),QColor(0,0,0,165))
                painter.end()
                self.backdrop.setPixmap(image)
        seconds = self.elapsed.elapsed()/1000
        def bounce(limit, motion):
            phase,speed = motion
            if limit <= 0:
                return 0
            return round(limit - abs((seconds*speed + limit*phase) % (2*limit) - limit))
        self.badge.move(bounce(self.screen.width()-self.badge.width(),self.motion[0]),
                        bounce(self.screen.height()-self.badge.height(),self.motion[1]))

    def eventFilter(self, obj, event):
        kind = event.type()
        if kind in (event.Type.KeyPress,event.Type.ShortcutOverride) and (event.spontaneous() or getattr(event,"nativeScanCode",lambda:0)()):
            manager = self.room.launcher.joystick_manager
            manager.input_device = "keyboard"
            if kind == event.Type.KeyPress and event.text().isprintable() and not (
                    event.modifiers() & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.MetaModifier)):
                if self.room.physical_typing(obj, event):
                    return True
        if kind in (event.Type.KeyPress,event.Type.MouseMove,event.Type.MouseButtonPress,
                    event.Type.Wheel,event.Type.TouchBegin):
            if self.room.stack.currentWidget() is self.screen:
                self.tick.stop()
                self.room.stack.setCurrentIndex(0)
                self.room.active.setFocus()
                return True
            self.reset()
        return False


class LibraryPage(QWidget):
    def __init__(self, launcher):
        super().__init__()
        self.launcher = launcher
        manager = launcher.background_manager
        self.hover_frame = QPixmap()
        self.pending_hover = QPixmap()
        self.hover_opacity = 0.0
        self.last_hover_paint = 0.0
        self.fade = QVariantAnimation(self)
        self.fade.setEasingCurve(QEasingCurve.Type.InOutSine)
        self.fade.valueChanged.connect(self.set_hover_opacity)
        self.fade.finished.connect(self.finish_hover_fade)
        self.wallpaper_preview = QPixmap()
        self.set_wallpaper(manager.background_image or manager.default_wallpaper)

    def preview_wallpaper(self, path=None):
        self.wallpaper_preview = QPixmap(str(path)) if path else QPixmap()
        self.update()

    def set_wallpaper(self, path):
        self.wallpaper = QPixmap(str(path))
        if self.wallpaper.isNull():
            self.wallpaper = QPixmap(str(self.launcher.background_manager.default_wallpaper))
        self.update()

    def set_hover_opacity(self, value):
        self.hover_opacity = value
        now = monotonic()
        if now - self.last_hover_paint >= 1 / 30:
            self.last_hover_paint = now
            self.update()

    def animate_hover(self, target):
        self.fade.stop()
        self.fade.setStartValue(self.hover_opacity)
        self.fade.setEndValue(target)
        self.fade.setDuration(self.fade_ms)
        self.fade.setCurrentTime(0)
        self.fade.start()

    def draw_cover(self, painter, rect, image, opacity):
        if image.isNull() or opacity <= 0:
            return
        crop = image.rect()
        crop.setSize(rect.size().scaled(image.size(), Qt.AspectRatioMode.KeepAspectRatio))
        crop.moveCenter(image.rect().center())
        painter.setOpacity(opacity)
        painter.drawPixmap(rect, image, crop)

    def show_hover(self, image):
        if self.pending_hover.cacheKey() == image.cacheKey():
            return
        composite = self.pending_hover
        if self.fade.state() != QVariantAnimation.State.Stopped:
            # Freeze the current blend when the pointer changes cards mid-fade.
            size = self.size().scaled(QSize(640, 640), Qt.AspectRatioMode.KeepAspectRatio)
            if size.isEmpty():
                return
            composite = QPixmap(size)
            composite.fill(Qt.GlobalColor.transparent)
            painter = QPainter(composite)
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            previous = 1 if not self.pending_hover.isNull() else 1-self.hover_opacity
            self.draw_cover(painter, composite.rect(), self.hover_frame, previous)
            self.draw_cover(painter, composite.rect(), self.pending_hover, self.hover_opacity)
            painter.end()
        self.fade.stop()
        self.hover_frame = composite
        self.pending_hover = image
        self.hover_opacity = 0.0
        self.animate_hover(1.0)

    def finish_hover_fade(self):
        self.hover_frame = QPixmap()
        self.update()

    def paintEvent(self, event):
        super().paintEvent(event)
        video = self.launcher.video_wallpaper_manager.enabled
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        previewing = not self.wallpaper_preview.isNull()
        if previewing or not video:
            wallpaper = self.wallpaper_preview if previewing else self.wallpaper
            key = (wallpaper.cacheKey(), self.size(), self.devicePixelRatioF())
            if getattr(self, "_wallpaper_key", None) != key:
                self._wallpaper_key = key
                self._scaled_wallpaper = wallpaper.scaled(self.size() * self.devicePixelRatioF(),
                    Qt.AspectRatioMode.KeepAspectRatioByExpanding, Qt.TransformationMode.SmoothTransformation)
            self.draw_cover(painter, self.rect(), self._scaled_wallpaper, 1)
        if previewing:
            return
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)
        previous = 1 if not self.pending_hover.isNull() else 1-self.hover_opacity
        self.draw_cover(painter, self.rect(), self.hover_frame, previous)
        self.draw_cover(painter, self.rect(), self.pending_hover, self.hover_opacity)
        painter.setOpacity(1)
        shade = QLinearGradient(0,0,0,self.height())
        shade.setColorAt(0,QColor(10,14,23,64))
        shade.setColorAt(.48,QColor(10,14,23,140))
        shade.setColorAt(1,QColor(10,14,23,224))
        painter.fillRect(self.rect(),shade)


ASPECT_RATIOS = ("Auto", "4:3", "5:4", "3:2", "16:10", "16:9", "21:9", "32:9", "1:1", "9:16", "2.39:1")


class DisplayFrame(QWidget):
    def __init__(self, room):
        super().__init__()
        self.room = room
        room.setParent(self)
        self.ratio = "Auto"
        self.setObjectName("displayFrame")
        self.setStyleSheet("#displayFrame {background:black}")

    def fit(self):
        width, height = self.width(), self.height()
        if self.ratio != "Auto":
            x, y = map(float, self.ratio.split(":"))
            width = min(width, round(height * x / y))
            height = min(height, round(width * y / x))
        self.room.setGeometry((self.width()-width)//2, (self.height()-height)//2, width, height)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.fit()


class LibraryGrabTab(QPushButton):
    dragging = pyqtSignal(int)
    dropped = pyqtSignal()

    def __init__(self):
        super().__init__("━━━━")
        self.press_y = None
        self.dragged = False
        self.setAccessibleName("Resize Continue Watching and Favorites")
        self.setToolTip("Drag down for more shelf space or up for more Library space.")
        self.setStyleSheet("""
            QPushButton {background:transparent; border:0; padding:0; color:#c1ccdc;}
            QPushButton:hover, QPushButton:focus, QPushButton:pressed {color:white;}
        """)
        self.setCursor(Qt.CursorShape.SizeVerCursor)
        self.setFixedSize(88, 24)

    def start_drag(self, y):
        self.press_y = y
        self.dragged = False
        self.setDown(True)

    def drag_to(self, y):
        if self.press_y is None:
            return
        delta = round(y - self.press_y)
        if self.dragged or abs(delta) >= QApplication.startDragDistance():
            self.dragged = True
            self.dragging.emit(delta)

    def finish_drag(self, y):
        self.drag_to(y)
        self.press_y = None
        self.setDown(False)
        if self.dragged:
            self.dropped.emit()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.start_drag(event.globalPosition().y())
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        self.drag_to(event.globalPosition().y())
        event.accept()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.press_y is not None:
            self.finish_drag(event.globalPosition().y())
            event.accept()
            return
        super().mouseReleaseEvent(event)


class Room(QWidget):
    backdrop_ready = pyqtSignal(object, object, object)
    from PyQt6.QtCore import pyqtSignal
    catalog_changed = pyqtSignal()
    def paintEvent(self, event):
        super().paintEvent(event)
        if hasattr(self, "library_page") and self.stack.currentWidget() is not self.library_page:
            painter = QPainter(self)
            painter.fillRect(event.rect(), QColor("#191c21"))

    def __init__(self,launcher,assets,data):
        super().__init__()
        self.setParent(launcher)
        # The hidden carousel has a screen-wide minimum size; exclude it from layout.
        legacy_home = launcher.takeCentralWidget()
        legacy_home.setParent(self)
        legacy_home.hide()
        launcher.category_selector.setParent(legacy_home)
        launcher.category_selector.hide()
        self.display_frame = DisplayFrame(self)
        launcher.setCentralWidget(self.display_frame)
        launcher.setMinimumSize(760, 460)
        self.launcher,self.assets,self.data=launcher,Path(assets),data
        cursor_dir = self.assets / "cursors"
        pointer = QPixmap(str(cursor_dir / "azure.png"))
        self.browser_cursor = "auto"
        self.browser_busy_cursors = []
        self.browser_busy_css = "* { cursor: progress !important }"
        if not pointer.isNull():
            x, y = map(int, (cursor_dir / "hotspot.txt").read_text().split())
            launcher.setCursor(QCursor(pointer, x, y))
            png = base64.b64encode((cursor_dir / "azure.png").read_bytes()).decode("ascii")
            self.browser_cursor = f"url(data:image/png;base64,{png}) {x} {y}, auto"
        try:
            frames = json.loads((cursor_dir / "azure-working.json").read_text(encoding="utf-8"))
            duration = sum(ms for ms, *_ in frames)
            rules, elapsed = [], 0
            for ms, x, y, image in frames:
                rules.append(f"{100 * elapsed / duration:.3f}% {{ cursor: url(data:image/png;base64,{image}) {x} {y}, progress }}")
                cursor = QPixmap()
                if cursor.loadFromData(base64.b64decode(image)):
                    self.browser_busy_cursors.append((ms, QCursor(cursor, x, y)))
                elapsed += ms
            self.browser_busy_css = ("@keyframes crWorkingCursor {" + "".join(rules)
                + f"}} :root {{ animation: crWorkingCursor {duration}ms steps(1) infinite; cursor: progress }}"
                  " :root * { cursor: inherit !important }")
        except (OSError, ValueError, ZeroDivisionError):
            pass
        self.browser_busy_timer = QTimer(self)
        self.browser_busy_timer.setSingleShot(True)
        self.browser_busy_timer.timeout.connect(self.advance_loading_cursor)
        self.artdir=data/"site-backdrops-v2";self.artdir.mkdir(exist_ok=True)
        self.settings=data/"grid.json"
        self.grid_needs_recovery = False
        try:
            state = json.loads(self.settings.read_text(encoding="utf-8-sig"))
            if not isinstance(state, dict):
                raise ValueError("Expected a Channelroom settings object")
        except FileNotFoundError:
            state = {}
        except (OSError, ValueError):
            state = {}
            self.grid_needs_recovery = True
        self.display_frame.ratio = state.get("aspect_ratio", "Auto")
        if self.display_frame.ratio not in ASPECT_RATIOS:
            self.display_frame.ratio = "Auto"
        self.display_frame.fit()
        legacy_size = state.get("keyboard_percent")
        self.provider_favorites_first = state.get("provider_favorites_first", True)
        self.keyboard_size = state.get("keyboard_size", 1 if legacy_size in (25,50,75) else 2)
        if self.keyboard_size not in (1,2,3):
            self.keyboard_size = 2
        self.catalog_links = state.get("catalog_links", {})
        self.provider_links = state.get("provider_links", {})
        self.site_filters = state.get("site_filters", {})
        if not isinstance(self.site_filters, dict):
            self.site_filters = {}
        self.provider_chain_title = ""
        self.provider_chain_key = ""
        self.provider_chain_episode = None
        self.provider_episode_hint = None
        self.browse_entry = ""
        self.recovery = None
        self.removed = set(state.get("removed", []))
        self.resume_request = None
        self.list_playback = False
        self.last_page = state.get("last_page", "")
        self.resume_title = state.get("resume_title", "")
        if not isinstance(self.resume_title, str) or generic_title(self.resume_title):
            self.resume_title = ""
        self.current_media_page = None
        self.pending_provider_search = None
        self.web_pages = []
        self.web_list_playback = []
        self.web_index = -1
        self.web_restoring = False
        self.playback = state.get("playback", {})
        if self.playback != {} and not valid_progress(self.playback):
            self.playback = {}
            self.grid_needs_recovery = True
        if settings_page(self.playback.get("key", "")) or movie_preview(self.playback.get("key", ""), self.playback.get("duration", 0)):
            self.playback = {}
            self.resume_title = ""
        self.history_limit, heading_pixels, updates = preferences(data)
        self.config_history_limit = self.history_limit
        self.history_limit = shelf_value(state.get("history_limit"), self.history_limit, 1, 15)
        self.favorite_limit = shelf_value(state.get("favorite_limit"), 12, 1, 15)
        self.config_path = data / "channelroom.ini"
        self.load_snap_duration()
        self.setAcceptDrops(True)
        self.release_check = ReleaseCheck(self, updates)
        saved_history = state.get("watching_history", [])
        recovered_history = [mark for mark in saved_history if valid_progress(mark)] if isinstance(saved_history, list) else []
        if recovered_history != saved_history:
            self.grid_needs_recovery = True
        self.history = unique_history(recovered_history)[:15]
        if self.playback and not self.history:
            self.history = [dict(self.playback, title=self.resume_title)]
        self.resume_frames = data / "resume-frames"
        self.resume_frames.mkdir(exist_ok=True)
        self.capture_bucket = None
        self.preview_file = data / "resume-video-frame.jpg"
        self.preview_key = state.get("preview_key", "")
        if self.playback:
            old_frame = self.preview_file
            self.preview_file = cache_path(self.resume_frames, self.playback["key"])
            if old_frame.exists() and not self.preview_file.exists() and self.preview_key == sha256(self.playback["key"].encode()).hexdigest():
                old_frame.replace(self.preview_file)
        self.preview_timer = QTimer(self)
        self.preview_timer.setSingleShot(True)
        self.preview_timer.timeout.connect(self.capture_resume)
        self.category_overrides = state.get("tile_categories", {})
        self.start_category = state.get("start_category", "All categories")
        self.initial_category = True
        self.move_source = None
        self.notice_box = None
        self.custom=state.get("custom",{})
        self.opens=state.get("opens",{})
        self.order=state.get("order",[])
        self.favorites=set(state.get("favorites",[]))
        self.jobs={};self.attempted=set()
        self.pool=QThreadPool(self);self.pool.setMaxThreadCount(8)
        self.setObjectName("room");self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground,True);self.setStyleSheet(STYLE + CONTROLS + MENU)
        root=QHBoxLayout(self)
        root.setContentsMargins(0,0,0,0)
        self.stack=QStackedWidget()
        column_layout = QVBoxLayout()
        column_layout.setSpacing(0)
        root.addLayout(column_layout, 1)
        column_layout.addWidget(self.stack, 1)
        from .shortcut_icons import ShortcutStrip
        self.control_hints = ShortcutStrip()
        self.control_hints.row.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.control_hints.setStyleSheet("background:#151921;color:#d9dee6")
        column_layout.addWidget(self.control_hints)
        menu = launcher.settings_menu
        self.settings_width = menu.width()
        root.addWidget(menu)
        menu.hide()
        menu.menu_closed.connect(self.return_from_settings)
        home=LibraryPage(launcher);home.fade_ms=self.tuning["backdrop_fade_ms"];self.library_page=home;self.stack.addWidget(home);layout=QVBoxLayout(home)
        layout.setContentsMargins(32,22,32,16)
        home.setStyleSheet("""
            QFrame#homeShelf, QFrame#homeLibrary {
                background:rgba(18,25,35,224);border:1px solid rgba(164,181,206,56);border-radius:12px;
            }
            QScrollBar:horizontal, QScrollBar:vertical {background:#202a38;border:0;margin:0;}
            QScrollBar:horizontal {height:8px;}
            QScrollBar:vertical {width:8px;}
            QScrollBar::handle {background:#78899e;border-radius:4px;min-width:32px;min-height:32px;}
            QScrollBar::handle:hover {background:#bccbde;}
            QScrollBar::add-line, QScrollBar::sub-line {width:0;height:0;}
            QScrollBar::add-page, QScrollBar::sub-page {background:transparent;}
        """)
        launcher.original_header.hide()
        self.escape_fullscreen = QShortcut(QKeySequence("Esc"), self)
        self.remote_back = QShortcut(QKeySequence(Qt.Key.Key_Back), self)
        self.remote_back.activated.connect(self.remote_return)
        self.remote_forward = QShortcut(QKeySequence(Qt.Key.Key_Forward), self)
        self.remote_forward.activated.connect(self.go_forward)
        self.escape_fullscreen.setAutoRepeat(False)
        self.escape_fullscreen.setEnabled(launcher.isFullScreen())
        self.escape_fullscreen.activated.connect(self.escape_fullscreen_or_settings)
        self.playback_fullscreen_shortcut = QShortcut(QKeySequence("F"), self)
        self.playback_fullscreen_shortcut.setAutoRepeat(False)
        self.playback_fullscreen_shortcut.activated.connect(self.toggle_playback_fullscreen)
        self.playback_fullscreen_shortcut.setEnabled(False)
        self.window_buttons = []
        self.player_state = None
        self.player_expand_blocked_until = 0
        self.immersive = False
        self.normal_margins = root.contentsMargins()
        launcher.installEventFilter(self)
        self.stack.currentChanged.connect(self.playback_page_changed)
        self.stack.currentChanged.connect(lambda _: self.update())
        self.home_clock = QLabel()
        self.home_clock.setStyleSheet("font:600 17px 'Segoe UI';color:#edf2fa")
        layout.addWidget(self.home_clock, alignment=Qt.AlignmentFlag.AlignLeft)
        self.home_clock_timer = QTimer(self)
        self.home_clock_timer.timeout.connect(self.update_home_clock)
        self.home_clock_timer.start(1000)
        launcher.menu_container.hide()
        launcher.instructions_label.hide()
        masthead = QHBoxLayout()
        masthead.setSpacing(12)
        layout.addLayout(masthead)
        title = self.wordmark = QLabel("Channelroom")
        QFontDatabase.addApplicationFont(str(self.assets / "fonts" / "DMSans.ttf"))
        wordmark = QFont("DM Sans")
        wordmark.setPixelSize(42)
        wordmark.setWeight(QFont.Weight.DemiBold)
        wordmark.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, -1.3)
        title.setFont(wordmark)
        title.setStyleSheet("color:#f8faff")
        shadow = QGraphicsDropShadowEffect(title)
        shadow.setOffset(0,3)
        shadow.setBlurRadius(12)
        shadow.setColor(QColor(5,10,20,190))
        title.setGraphicsEffect(shadow)
        masthead.addWidget(title)
        from .watchlists import Watchlists
        self.watchlists = Watchlists(self)
        self.stack.addWidget(self.watchlists)
        self.lists_button(masthead)
        self.skip_exit_prompt = bool(state.get("skip_exit_prompt"))
        self.library_hidden = bool(state.get("library_hidden"))
        self.shelf_extra = max(-260, min(300, int(state.get("shelf_extra", 0))))
        self.shelf_drag_origin = None
        self.shelf_fit_timer = QTimer(self)
        self.shelf_fit_timer.setSingleShot(True)
        self.shelf_fit_timer.setInterval(20)
        self.shelf_fit_timer.timeout.connect(self.fit_grid)

        masthead.addStretch()
        gear = self.button(masthead, "", self.open_settings)
        gear.setAccessibleName("Settings")
        gear.setToolTip("Settings")
        gear.setIcon(QIcon(str(self.assets/"icons"/"channelroom-settings.png")))
        gear.setIconSize(QSize(23,23))
        gear.setFixedSize(42,36)
        gear.setStyleSheet("padding:0;")
        self.window_controls(masthead)
        self.search=QLineEdit();self.search.setProperty("controllerSearch",True);self.search.setPlaceholderText("Search library");self.search.setAccessibleName("Search library")
        self.search.installEventFilter(self)
        self.cat=QComboBox();self.cat.addItem("All categories")
        tools=QHBoxLayout()
        
        self.visibility = QComboBox()
        self.visibility.setAccessibleName("Show tiles")
        self.visibility.addItems(["All tiles", "Favorites only", "FMHY starred"])
        if self.removed:
            self.visibility.addItem("Removed providers")
        self.visibility.setCurrentText(state.get("visibility", "All tiles"))
        tools.addWidget(self.visibility)
        tools.addWidget(QLabel("Sort"))
        self.sort=QComboBox();self.sort.addItems(["Manual order","Most opened on this device","FMHY stars","A–Z","Z–A"])
        self.sort.setCurrentText(state.get("sort","Manual order"));tools.addWidget(self.sort)
        tools.addStretch();tools.addWidget(QLabel("Tile size"))
        self.size_slider=QSlider(Qt.Orientation.Horizontal);self.size_slider.setRange(160,520)
        self.size_slider.setSingleStep(20);self.size_slider.setValue(state.get("size",300))
        self.size_slider.setStyleSheet(SLIDERS + "QSlider {border:2px solid transparent;border-radius:5px;padding:3px} QSlider:focus {border-color:#a9cfff;background:#263649}")
        self.size_slider.setFixedWidth(112);self.size_slider.setAccessibleName("Tile size");tools.addWidget(self.size_slider)
        shelves = self.shelf_layout = QHBoxLayout()
        shelves.setSpacing(14)
        self.featured_column = QWidget()
        self.featured_layout = QVBoxLayout(self.featured_column)
        self.featured_layout.setContentsMargins(0,0,0,0)
        self.featured_layout.addLayout(shelves)
        self.content_layout = QVBoxLayout()
        self.content_layout.setSpacing(18)
        layout.addLayout(self.content_layout,1)
        self.content_layout.addWidget(self.featured_column)
        self.library_section = QFrame()
        self.library_section.setObjectName("homeLibrary")
        library_section_layout = QVBoxLayout(self.library_section)
        library_section_layout.setContentsMargins(14, 6, 14, 12)
        library_section_layout.setSpacing(6)
        self.library_controls = QWidget()
        library = QVBoxLayout(self.library_controls)
        library.setContentsMargins(0,0,0,0)

        self.library_controls.setHidden(self.library_hidden)
        self.resume_section = QFrame()
        self.resume_section.setObjectName("homeShelf")
        shelves.addWidget(self.resume_section, 1)
        column = QVBoxLayout(self.resume_section)
        column.setContentsMargins(12,8,12,10)
        column.setSpacing(8)
        heading = self.resume_heading = QLabel("Continue Watching")
        heading.setStyleSheet(f"font:600 {self.tuning['continue_watching_heading_pixels']}px 'Segoe UI'")
        heading.setFixedHeight(heading.sizeHint().height())
        history_header = QHBoxLayout()
        history_header.addWidget(heading)
        history_header.addStretch()
        self.history_rows = QComboBox()
        self.history_rows.addItems(["1 row", "2 rows"])
        self.history_rows.setAccessibleName("Continue watching rows")
        self.history_rows.setCurrentIndex(int(state.get("history_rows") == 2))
        history_header.addWidget(self.history_rows)
        manage_history = self.button(history_header, "Manage", self.manage_resume)
        manage_history.setAccessibleName("Manage Continue Watching")
        column.addLayout(history_header)
        self.history_tile_size = self.shelf_size_slider(column, "Continue Watching", state.get("history_tile_size"))
        self.history_scroll = QScrollArea()
        SmoothScroll(self.history_scroll, horizontal=True)
        self.history_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.history_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.history_scroll.setWidgetResizable(True)
        self.history_scroll.setMinimumWidth(0)
        self.history_scroll.setStyleSheet("QScrollArea, QWidget#historyCards {background:transparent}")
        column.addWidget(self.history_scroll, 1)
        contents = QWidget()
        contents.setObjectName("historyCards")
        self.card_row = QGridLayout(contents)
        self.card_row.setContentsMargins(0,0,0,0)
        self.card_row.setAlignment(Qt.AlignmentFlag.AlignLeft)
        self.history_scroll.setWidget(contents)
        self.backdrop_card = None
        self.backdrop_job = None
        self.backdrop_ready.connect(self.apply_card_backdrop)
        self.backdrop_dwell = QTimer(self)
        self.backdrop_dwell.setSingleShot(True)
        self.backdrop_dwell.setInterval(self.tuning["backdrop_hover_delay_ms"])
        self.backdrop_dwell.timeout.connect(lambda: self.show_card_backdrop(self.backdrop_card) if self.backdrop_card else None)
        self.backdrop_pointer_idle = QTimer(self)
        self.backdrop_pointer_idle.setSingleShot(True)
        self.backdrop_pointer_idle.setInterval(110)
        self.backdrop_pointer_idle.timeout.connect(self.library_page.fade.resume)
        self.backdrop_leave = QTimer(self)
        self.backdrop_leave.setSingleShot(True)
        self.backdrop_leave.setInterval(self.tuning["backdrop_leave_delay_ms"])
        self.backdrop_leave.timeout.connect(self.clear_backdrop)
        self.cards = []
        self.resume_providers = {}
        self.resume = self.make_resume_card()
        self.update_resume()
        self.favorites_section = QFrame()
        self.favorites_section.setObjectName("homeShelf")
        favorites = QVBoxLayout(self.favorites_section)
        favorites.setContentsMargins(12,8,12,10)
        favorites.setSpacing(8)
        shelves.addWidget(self.favorites_section,1)
        self.fav_label=QLabel("Favorites");self.fav_label.setStyleSheet(f"font:600 {heading_pixels}px 'Segoe UI'");favorite_header = QHBoxLayout()
        favorites.addLayout(favorite_header)
        favorite_header.addWidget(self.fav_label)
        favorite_header.addStretch()
        self.rows_toggle = QComboBox()
        self.rows_toggle.addItems(["1 row", "2 rows"])
        self.rows_toggle.setAccessibleName("Favorites rows")
        self.rows_toggle.setCurrentIndex(int(state.get("favorite_rows") == 2))
        favorite_header.addWidget(self.rows_toggle)
        self.favorite_manage = self.button(favorite_header, "Manage", lambda: self.manage_shelf(True))
        self.favorite_manage.setAccessibleName("Manage Favorites")
        self.favorite_tile_size = self.shelf_size_slider(favorites, "Favorites", state.get("favorite_tile_size"))
        self.history_rows.currentIndexChanged.connect(self.change_favorite_rows)
        self.rows_toggle.currentIndexChanged.connect(self.change_favorite_rows)
        self.fav_label.setMinimumHeight(self.fav_label.sizeHint().height())
        self.shelf=QListWidget();self.shelf.setViewMode(QListView.ViewMode.IconMode);self.shelf.setFlow(QListView.Flow.TopToBottom);self.shelf.setWrapping(True);self.shelf.setResizeMode(QListView.ResizeMode.Adjust);self.shelf.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.shelf.setFrameShape(QFrame.Shape.NoFrame)
        self.shelf.setMovement(QListView.Movement.Static);self.shelf.setItemDelegate(GridCard(self.shelf,self))
        self.shelf.setGridSize(QSize(220,125))
        self.favorite_scroll = QScrollArea()
        self.favorite_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.favorite_scroll.setStyleSheet("QScrollArea {background:transparent}")
        self.favorite_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.favorite_scroll.setWidgetResizable(True)
        self.favorite_scroll.setWidget(self.shelf)
        favorites.addWidget(self.favorite_scroll, 1)
        self.shelf.currentItemChanged.connect(self.reveal_favorite_row)
        library_row = QHBoxLayout()
        self.library_grab = LibraryGrabTab()
        self.library_grab.dragging.connect(self.resize_library_shelves)
        self.library_grab.dropped.connect(self.finish_library_drag)
        library_heading = self.library_heading = QLabel("Library")
        library_heading.setStyleSheet(f"font:600 {self.tuning['library_heading_pixels']}px 'Segoe UI'")
        library_row.addWidget(library_heading)
        self.library_toggle = self.button(library_row, "Show Library" if self.library_hidden else "Hide Library", self.toggle_library)
        self.button(library_row,"Add website",self.add_website)
        self.button(library_row,"Refresh",lambda:launcher.feed.start() if not launcher.feed.isRunning() else None)
        library_row.addStretch()
        self.search.setMaximumWidth(480)
        masthead.insertWidget(2, self.search, 1)
        tools.insertWidget(0,self.cat)
        library_section_layout.addWidget(self.library_grab, alignment=Qt.AlignmentFlag.AlignHCenter)
        library_section_layout.addLayout(library_row)
        library.addLayout(tools)
        library_section_layout.addWidget(self.library_controls, 1)
        self.content_layout.addWidget(self.library_section, 1)
        self.content_layout.setAlignment(Qt.AlignmentFlag.AlignTop if self.library_hidden else Qt.AlignmentFlag(0))
        self.active=self.shelf
        self.grid=QListWidget();self.grid.setViewMode(QListView.ViewMode.IconMode)
        self.grid.setFrameShape(QFrame.Shape.NoFrame)
        self.grid.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOn)
        self.grid.setMovement(QListView.Movement.Static);self.grid.setResizeMode(QListView.ResizeMode.Adjust)
        self.grid.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.grid.setItemDelegate(GridCard(self.grid,self));self.grid.setSpacing(0)
        SmoothScroll(self.grid)
        SmoothScroll(self.shelf, horizontal=True)
        for view in (self.grid, self.shelf):
            view.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            view.customContextMenuRequested.connect(lambda pos, v=view: self.tile_menu(v,pos))
            view.setMouseTracking(True)
            view.viewport().setAttribute(Qt.WidgetAttribute.WA_Hover)
            view.entered.connect(lambda index: self.launcher.sound_manager.navigate())
        self.grid.setMinimumHeight(116)
        self.grid.setIconSize(QSize(216,122));self.grid.setGridSize(QSize(244,176))
        library.addWidget(self.grid,1)
        self.grid.itemClicked.connect(lambda item:self.finish_move(True) if self.move_source else self.open_selected())
        self.active=self.grid
        self.shelf.itemClicked.connect(lambda _:self.finish_move(True) if self.move_source else self.open_selected())
        tile_actions = QHBoxLayout()
        tile_actions.addStretch()
        library_row.addLayout(tile_actions)
        self.star=self.button(tile_actions,"☆ Favorite",self.toggle)
        self.remove_button=self.button(tile_actions,"Remove tile",self.remove_selected)
        self.move=self.button(tile_actions,"Move tile",self.move_mode)
        self.move.setCheckable(True)
        self.nav_cursor = None
        self.star_press = None
        for view in (self.shelf, self.grid):
            view.installEventFilter(self)
            view.viewport().installEventFilter(self)
        for control in home.findChildren(QWidget):
            if isinstance(control, (QPushButton, QLineEdit, QComboBox, QSlider)):
                control.installEventFilter(self)
        self.config_stamp = None
        self.config_poll = QTimer(self)
        self.config_poll.timeout.connect(self.reload_config)
        self.config_poll.start(1000)
        self.timer=QTimer(self);self.timer.setSingleShot(True);self.timer.timeout.connect(self.load_art)
        self.grid.verticalScrollBar().valueChanged.connect(self.queue_art)
        self.grid.currentRowChanged.connect(self.selection);self.shelf.currentRowChanged.connect(self.selection)
        self.shelf.horizontalScrollBar().valueChanged.connect(self.queue_art);self.grid.horizontalScrollBar().valueChanged.connect(self.queue_art)
        self.cat.currentIndexChanged.connect(self.rebuild);self.search.textChanged.connect(self.rebuild)
        self.search.returnPressed.connect(self.finish_search)
        self.direct=None;self.browser=None;self.move.setEnabled(self.sort.currentIndex()==0);self.update_catalog()
        self.visibility.currentIndexChanged.connect(self.visibility_changed)
        self.sort.currentIndexChanged.connect(self.sort_changed)
        self.size_slider.valueChanged.connect(self.resize_tiles)
        self.size_slider.sliderReleased.connect(self.save)
        self.saver = LibraryScreensaver(self,state.get("screensaver_minutes",10))
        self.shortcuts=[]
        for key,fn in [("Ctrl+Shift+L",self.open_lists),("Ctrl+L",self.address_focus),("Alt+Home",self.home),("Ctrl+D",self.toggle),("Alt+Left",self.remote_return),("Alt+Right",self.go_forward)]:
            sh=QShortcut(QKeySequence(key),self);sh.activated.connect(fn);self.shortcuts.append(sh)

        self.set_tile_glow(launcher.config_data.get("tile_glow",True))
        self.hint_timer = QTimer(self)
        self.hint_timer.timeout.connect(self.update_control_hints)
        self.hint_timer.start(500)
        self.update_control_hints()

    def set_tile_glow(self, enabled):
        for view in (self.grid,self.shelf):
            view.itemDelegate().set_glow(enabled)
        for card in self.cards:
            card.setProperty("tileGlow", enabled)
            card.style().unpolish(card)
            card.style().polish(card)
            card.update()

    def update_control_hints(self):
        from .controller_layout import button_labels
        manager = self.launcher.joystick_manager
        home = self.stack.currentWidget() is self.library_page
        lists = self.stack.currentWidget() is self.watchlists
        web = self.browser and self.browser.isVisible()
        visible = (home or lists or web) and self.player_state is None
        self.control_hints.setVisible(bool(visible))
        if not visible:
            return
        gamepad = manager.joystick and manager.input_device == "pad"
        if gamepad:
            labels = button_labels(manager.joystick)
            actions = [("select","Select"),("keyboard","Keyboard"),("settings","Settings")]
            if home: actions[1] = ("context", "Tile menu")
            hints = []
            for action, caption in actions:
                slot = next((s for s,a in manager.layout.bindings.items() if a == action), None)
                if slot is not None:
                    hints.append((labels[slot],caption))
        elif home:
            mappings = self.launcher.key_mapper.get_current_mappings()
            hints = [(QKeySequence(mappings[key]).toString(),caption)
                     for key,caption in (("launch","Select"),("quick_search","Search"),("settings","Settings"))
                     if isinstance(mappings.get(key), int)]
        else:
            hints = [("Esc","Back")] if lists else [("Ctrl+L","Address"),("Alt+Home","Library")]
        if manager.joystick:
            hints.insert(0, ("Hold " + button_labels(manager.joystick)[6], "Controller bindings"))
        self.control_hints.set_hints(hints, "pad" if gamepad else "keyboard")
        if manager.keyboard_panel and manager.keyboard_panel.isVisible():
            manager.keyboard_panel.refresh()

    def configure_screensaver(self):
        from PyQt6.QtWidgets import QDialog, QDialogButtonBox, QFormLayout, QSpinBox
        dialog = QDialog(self.launcher)
        dialog.setWindowTitle("Screensaver")
        dialog.setProperty("screensaverChooser", True)
        dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        form = QFormLayout(dialog)
        idle = QSpinBox()
        idle.setRange(0, 240)
        idle.setSpecialValueText("Off")
        idle.setSuffix(" min")
        idle.setValue(self.saver.minutes)
        form.addRow("Idle time", idle)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        form.addRow(buttons)
        def save():
            self.saver.minutes = idle.value()
            self.saver.reset()
            self.save()
        dialog.accepted.connect(save)
        dialog.open()
        idle.setFocus()

    def band(self,layout):
        frame=QFrame();frame.setStyleSheet("QFrame {background:#171c28;border-radius:12px;} QLabel {border:none;}")
        layout.addWidget(frame);return QHBoxLayout(frame)

    def lists_button(self,row):
        button = self.button(row,"My Lists",self.open_lists)
        button.setObjectName("myListsButton")
        button.setToolTip("Browse saved lists (Ctrl+Shift+L)")
        return button

    def open_lists(self):
        if self.stack.currentWidget() is self.watchlists:
            self.watchlists.query.setFocus()
            return
        if self.launcher.settings_menu.is_open:
            self.launcher.settings_menu.close_menu()
        page = self.stack.currentWidget()
        anchor = page.findChild(QPushButton, "myListsButton")
        menu = QMenu(self)
        menu.setStyleSheet(MENU)
        for name, entries in self.watchlists.lists.items():
            shelf = menu.addMenu(name.replace("&", "&&"))
            for url, title in entries.items():
                action = shelf.addAction((title or url).replace("&", "&&"))
                action.triggered.connect(lambda checked=False, url=url, title=title: self.open_saved(url,title))
            if not entries:
                shelf.addAction("No saved titles").setEnabled(False)
        if self.watchlists.lists:
            menu.addSeparator()
        def manage():
            self.lists_origin = page
            self.stack.setCurrentWidget(self.watchlists)
            self.watchlists.query.setFocus()
        menu.addAction("Go to My Lists").triggered.connect(manage)
        self.pause_playback_for_lists(page)
        menu.aboutToHide.connect(lambda: QTimer.singleShot(0, lambda: self.resume_playback_from_lists(page)
                                        if self.stack.currentWidget() is page else None))
        menu.aboutToHide.connect(menu.deleteLater)
        point = anchor.mapToGlobal(anchor.rect().bottomLeft()) if anchor and anchor.isVisible() else QCursor.pos()
        menu.popup(point)
        menu.setActiveAction(menu.actions()[0])

    def leave_lists(self):
        origin = getattr(self, "lists_origin", None)
        self.lists_origin = None
        if origin is None or self.stack.indexOf(origin) < 0:
            origin = self.library_page
        self.stack.setCurrentWidget(origin)
        if self.browser and self.browser.isVisible() and hasattr(self.browser, "restore_player_focus"):
            self.browser.restore_player_focus()
        elif origin is self.library_page:
            self.active.setFocus()
        else:
            origin.setFocus()

    def dropped_setup(self, event):
        urls = event.mimeData().urls()
        if len(urls) == 1 and urls[0].isLocalFile():
            path = Path(urls[0].toLocalFile())
            if path.suffix.lower() == ".exe" and path.is_file():
                return path
        return None

    def dragEnterEvent(self, event):
        if self.dropped_setup(event):
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event):
        path = self.dropped_setup(event)
        if path:
            event.acceptProposedAction()
            self.release_check.drop_installer(path)
        else:
            event.ignore()

    def open_settings(self):
        menu=self.launcher.settings_menu
        if menu.is_open:
            menu.close_menu()
            return
        self.size_settings_panel()
        if not menu.is_open:
            menu.open_menu(self.launcher)
        self.layout().invalidate()
        self.layout().activate()
        menu.setFocus()

    def size_settings_panel(self):
        self.launcher.settings_menu.setFixedWidth(min(max(self.settings_width, round(self.width() * .35)), round(self.width() * .46)))

    def return_from_settings(self):
        self.update_catalog()
        if self.stack.currentWidget() is getattr(self, "browser_panel", None):
            self.browser.setFocus()
        else:
            self.active.setFocus()

    def shutdown(self):
        self.closing=True
        self.timer.stop()
        self.pool.clear()
        self.pool.waitForDone()
        if self.direct:self.direct.stop()
        self.close_browser()
        if hasattr(self,"profile"):
            from PyQt6 import sip
            sip.delete(self.profile)

    def close_browser(self):
        if getattr(self.notice_box, "recovery_buttons", None):
            self.dismiss_notice()
        self.provider_chain_title = ""
        self.provider_chain_episode = None
        self.provider_episode_hint = None
        self.pending_provider_search = None
        self.web_restoring = False
        self.browse_entry = ""
        from PyQt6 import sip
        if self.browser is None:
            return
        self.pending = None
        self.ready = False
        self.preview_timer.stop()
        panel = self.browser_panel
        self.set_browser_loading(False)
        if self.player_state is not None:
            self.player_fullscreen(False)
        self.stack.setCurrentIndex(0)
        self.window_buttons = [b for b in self.window_buttons if not panel.isAncestorOf(b)]
        if hasattr(self.browser, "dispose"):
            self.browser.dispose()
        else:
            self.guard_timer.stop()
            self.guard_timer.deleteLater()
            self.browser.stop()
            self.page.setParent(None)
            sip.delete(self.browser)
            sip.delete(self.page)
        self.browser = None
        self.stack.removeWidget(panel)
        panel.deleteLater()
        self.protection.deleteLater()

    def window_controls(self,row):
        mode = self.button(row, self.mode_label(), self.toggle_window)
        mode.setToolTip("Toggle window mode")
        self.window_buttons.append(mode)
        self.button(row,"Exit",self.launcher.close)

    def leave_fullscreen(self):
        if self.player_state is not None or self.launcher.isFullScreen():
            self.toggle_window()

    def escape_fullscreen_or_settings(self):
        if self.launcher.settings_menu.is_open:
            self.launcher.settings_menu.close_menu()
        elif self.move_source:
            self.finish_move(False)
        else:
            self.leave_fullscreen()

    def toggle_window(self):
        if self.exit_playback_fullscreen():
            return
        if self.launcher.isFullScreen():
            self.launcher.showNormal()
        else:
            self.launcher.showFullScreen()

    def playback_page_changed(self, _):
        current = self.stack.currentWidget()
        previous = getattr(self, "previous_playback_page", None)
        self.previous_playback_page = current
        if current is not getattr(self, "browser_panel", None) and getattr(getattr(self, "notice_box", None), "recovery_buttons", None):
            self.dismiss_notice()
        lists = getattr(self, "watchlists", None)
        if lists and current is lists and previous is not lists:
            self.pause_playback_for_lists(previous)
        elif lists and previous is lists:
            self.resume_playback_from_lists(current)
        self.playback_fullscreen_shortcut.setEnabled(
            current in (getattr(self, "browser_panel", None), getattr(self, "direct", None)))
        self.sync_player_layout()

    def pause_playback_for_lists(self, page):
        if page is not None and getattr(self, "lists_paused_page", None) is page:
            return
        self.lists_paused_page = None
        direct = getattr(self, "direct", None)
        if direct and page is direct and direct.media.isPlaying():
            self.lists_paused_page = page
            direct.media.pause()
        elif getattr(self, "browser", None) and page is getattr(self, "browser_panel", None):
            self.lists_paused_page = page
            self.browser_script("window.__channelroomListsPlayback?.(true)")

    def resume_playback_from_lists(self, page):
        paused = getattr(self, "lists_paused_page", None)
        self.lists_paused_page = None
        if paused is None or paused is not page:
            return
        if page is self.direct:
            self.direct.media.play()
        elif self.browser and page is self.browser_panel:
            self.browser_script("window.__channelroomListsPlayback?.(false)")

    def exit_playback_fullscreen(self):
        if self.player_state is None:
            return False
        if self.browser and self.browser.isVisible():
            self.browser_script("window.__channelroomSetPlaybackFullscreen?.(false)")
        self.player_fullscreen(False)
        return True

    def playback_active(self):
        return bool(self.direct and self.direct.isVisible() or self.browser and self.browser.isVisible()
                    and (self.player_state is not None or self.last_page and self.current_media_page == self.last_page))

    def playback_back(self):
        self.player_expand_blocked_until = monotonic() + .35
        if self.exit_playback_fullscreen():
            return True
        # Back stays on the current player after it returns to its windowed view.
        if self.browser and self.browser.isVisible() and self.playback_active():
            self.browser_script("window.__channelroomSetPlaybackFullscreen?.(false)")
            return True
        return False

    def toggle_playback_fullscreen(self):
        if self.exit_playback_fullscreen():
            self.player_expand_blocked_until = monotonic() + .35
            return
        self.player_expand_blocked_until = 0
        if self.direct and self.direct.isVisible():
            self.player_fullscreen(True)
        elif self.browser and self.browser.isVisible():
            self.browser_script("window.__channelroomSetPlaybackFullscreen?.(true)")

    def mode_label(self):
        return "Fullscreen" if self.launcher.isFullScreen() else "Windowed"

    def player_fullscreen(self, enabled):
        if enabled:
            if (self.stack.currentWidget() not in (getattr(self, "browser_panel", None), self.direct)
                    or self.player_state is not None):
                return
            self.player_state = self.launcher.windowState()
            if not self.launcher.isFullScreen():
                self.launcher.showFullScreen()
        elif self.player_state is not None:
            state = self.player_state
            self.player_state = None
            self.launcher.setWindowState(state)
        self.sync_player_layout()

    def sync_player_layout(self):
        web = getattr(self, "browser", None) and self.stack.currentWidget() == getattr(self, "browser_panel", None)
        direct = getattr(self, "direct", None) and self.stack.currentWidget() is self.direct
        active = bool(self.player_state is not None and self.launcher.isFullScreen() and (web or direct))
        if active == self.immersive:
            return
        self.immersive = active
        if getattr(self, "direct", None):
            self.direct.set_playback_fullscreen(active and bool(direct))
        if active:
            self.layout().setContentsMargins(0, 0, 0, 0)
        else:
            self.layout().setContentsMargins(self.normal_margins)
        if web and hasattr(self.browser, "sync_view"):
            self.browser_row.parentWidget().setVisible(not active)
            QTimer.singleShot(0, self.browser.sync_view)

    def choose_display(self):
        screens = QApplication.screens()
        names = [f"Display {i} · {screen.name()}" for i,screen in enumerate(screens,1)]
        current = self.launcher.screen()
        from PyQt6.QtWidgets import QDialog, QDialogButtonBox, QFormLayout
        dialog = QDialog(self)
        dialog.setWindowTitle("Display")
        dialog.setStyleSheet(CONTROLS + "QDialog {background:#1c1f25;} QLabel {color:#f2f5fb;}")
        form = QFormLayout(dialog)
        monitor = QComboBox()
        monitor.addItems(names)
        monitor.setCurrentIndex(screens.index(current) if current in screens else 0)
        ratio = QComboBox()
        ratio.addItems(ASPECT_RATIOS)
        ratio.setCurrentText(self.display_frame.ratio)
        form.addRow("Screen", monitor)
        form.addRow("App aspect ratio", ratio)
        form.addRow(QLabel("Auto fills the screen. Other ratios center the app with black bars."))
        if self.launcher.joystick_manager.joystick:
            form.addRow(QLabel("D-pad up/down moves between controls. Left/right changes a selection."))
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        form.addRow(buttons)
        dialog.setProperty("displayChooser", True)
        monitor.setFocus()
        if dialog.exec():
            target = screens[monitor.currentIndex()]
            if target is not current:
                self.move_screen(target)
            self.display_frame.ratio = ratio.currentText()
            self.display_frame.fit()
            self.save()

    def tv_setup(self):
        from PyQt6.QtWidgets import QDialog, QDialogButtonBox
        from .controller_layout import button_labels

        dialog = QDialog(self.launcher)
        dialog.setWindowTitle("TV setup")
        dialog.setProperty("tvSetup", True)
        dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        dialog.setStyleSheet(CONTROLS + "QDialog {background:#1c1f25;} QLabel {color:#f2f5fb;}")
        layout = QVBoxLayout(dialog)
        layout.setContentsMargins(20, 18, 20, 16)
        layout.setSpacing(12)
        screen = self.launcher.screen()
        bounds = screen.availableGeometry()
        dialog.resize(min(760, bounds.width() - 32), min(660, bounds.height() - 56))
        display_details = QLabel()
        display_details.setObjectName("tvDisplayDetails")
        display_details.setWordWrap(True)
        layout.addWidget(display_details)
        preview = QLabel()
        preview.setObjectName("tvHomePreview")
        preview.setAccessibleName("Home layout preview")
        preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        preview.setMinimumHeight(min(160, max(70, bounds.height() // 5)))
        from PyQt6.QtWidgets import QSizePolicy
        preview.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)
        layout.addWidget(preview, 1)
        snapshot = QPixmap()
        displayed = None
        rendered = None

        def refresh_preview():
            nonlocal snapshot, displayed, rendered
            screen = self.launcher.screen()
            size = screen.geometry().size() * screen.devicePixelRatio()
            scale = round(screen.devicePixelRatio() * 100)
            display_details.setText(f"{screen.name()} · {size.width()} × {size.height()} · {scale}% scaling")
            stamp = (screen, self.library_page.size(), self.shelf_extra, self.display_frame.ratio,
                     self.history_tile_size.value(), self.favorite_tile_size.value(), self.size_slider.value())
            if snapshot.isNull() or displayed != stamp:
                snapshot = self.library_page.grab()
                displayed = stamp
            pixels = preview.size() * preview.devicePixelRatioF()
            key = (snapshot.cacheKey(), pixels, preview.devicePixelRatioF())
            if not snapshot.isNull() and key != rendered:
                image = snapshot.scaled(pixels, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
                image.setDevicePixelRatio(preview.devicePixelRatioF())
                preview.setPixmap(image)
                rendered = key

        def reset_shelves():
            self.shelf_extra = 0
            self.fit_grid(preview_home=True)
            self.save()
            refresh_preview()
            feedback.setText("Shelf heights reset")

        refresh_timer = QTimer(dialog)
        refresh_timer.setInterval(350)
        refresh_timer.timeout.connect(refresh_preview)
        dialog.finished.connect(refresh_timer.stop)
        manager = self.launcher.joystick_manager
        pad = manager.joystick
        label = QLabel(f"Controller connected · Hold {button_labels(pad)[6]} for bindings" if pad
                       else "Connect a controller to use it with Channelroom.")
        layout.addWidget(label)

        keybinds = self.button(layout, "Keybinds", lambda: manager.toggle_controller_guide(self))
        self.button(layout, "Customize controller", lambda: self.launcher.settings_menu.open_controller_layout(dialog))
        if sys.platform == "win32":
            self.button(layout, "Windows On-Screen Keyboard", self.open_windows_keyboard)
        self.button(layout, "Reset shelf heights", reset_shelves)
        feedback = QLabel()
        feedback.setObjectName("tvSetupFeedback")
        layout.addWidget(feedback)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)
        dialog.open()
        refresh_preview()
        refresh_timer.start()
        keybinds.setFocus()

    def open_windows_keyboard(self):
        import os
        import subprocess
        keyboard = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "osk.exe"
        try:
            subprocess.Popen([str(keyboard)])
        except OSError:
            self.notice("Open the Windows keyboard with Win + Ctrl + O.", corner=True, timeout=4200)

    def choose_rendering(self):
        marker = self.data/"software-browser"
        mode, ok = QInputDialog.getItem(self,"Browser rendering","Standard uses graphics acceleration for websites. Try Compatibility if a page is black or flickers.\nThe change takes effect after restarting Channelroom.",
                                        ["Standard","Compatibility"],int(marker.exists()),False)
        if ok:
            if mode == "Compatibility":
                marker.touch()
            else:
                marker.unlink(missing_ok=True)

    def move_screen(self,screen):
        w=self.launcher;full=w.isFullScreen();w.showNormal();w.windowHandle().setScreen(screen)
        bounds=screen.availableGeometry();size=bounds.size()*.8
        w.resize(size);w.move(bounds.center()-w.rect().center())
        if full:w.showFullScreen()

    def button(self,row,label,fn):
        b=QPushButton(label)
        b.installEventFilter(self)
        b.clicked.connect(self.launcher.sound_manager.select)
        b.clicked.connect(fn)
        row.addWidget(b)
        return b

    def home_button(self, row):
        button = self.button(row, "", self.home)
        button.setIcon(QIcon(str(self.assets / "icons" / "channelroom-home.png")))
        button.setIconSize(QSize(22, 22))
        button.setAccessibleName("Home")
        button.setToolTip("Home (Alt+Home)")
        return button

    def update_catalog(self):
        apps=getattr(self.launcher,"_all_apps_backup",self.launcher.apps)
        self.apps={a["path"]:a for a in apps}
        for url,name in self.custom.items():
            key=streaming.PREFIX+url
            self.apps.setdefault(key,dict(path=key,name=name,category="My websites",icon=""))
        self.resume_providers.clear()
        for key, app in self.apps.items():
            if key.startswith(streaming.PREFIX):
                url = QUrl(key.removeprefix(streaming.PREFIX))
                host = url.host().lower().removeprefix("www.")
                if host and (host not in self.resume_providers or url.path() in ("", "/") and not url.hasQuery()):
                    self.resume_providers[host] = app["name"]
        for key, category in self.category_overrides.items():
            if key in self.apps:
                self.apps[key] = dict(self.apps[key], category=category, sections=())
        self.stills={key:self.assets/"stills"/f"{i%9}.jpg" for i,key in enumerate(self.apps)}
        self.order=list(dict.fromkeys([k for k in self.order if k in self.apps]+list(self.apps)))
        old=self.cat.currentText();self.cat.blockSignals(True);self.cat.clear()
        self.cat.addItems(["All categories"] + sorted(self.library_categories()))
        self.cat.setCurrentText(self.start_category if self.initial_category else old);self.initial_category=False;self.cat.blockSignals(False);self.rebuild()
        self.catalog_changed.emit()

    def library_categories(self):
        return set().union(*(streaming.categories(app) for app in self.apps.values()))

    def save(self):
        if self.grid_needs_recovery:
            preserve_damaged_file(self.settings)
            self.grid_needs_recovery = False
        tmp=self.settings.with_suffix(".tmp")
        tmp.write_text(json.dumps(dict(tile_layout="Landscape tiles",tile_categories=self.category_overrides,start_category=self.start_category,aspect_ratio=self.display_frame.ratio,provider_favorites_first=self.provider_favorites_first,keyboard_size=self.keyboard_size,catalog_links=self.catalog_links,provider_links=self.provider_links,site_filters=self.site_filters,library_hidden=self.library_hidden,shelf_extra=self.shelf_extra,skip_exit_prompt=self.skip_exit_prompt,watching_history=self.history,history_rows=self.history_rows.currentIndex()+1,history_limit=self.history_limit,favorite_limit=self.favorite_limit,history_tile_size=self.history_tile_size.value(),favorite_tile_size=self.favorite_tile_size.value(),favorite_rows=self.rows_toggle.currentIndex()+1,screensaver_minutes=self.saver.minutes,playback=self.playback,last_page=self.last_page,resume_title=self.resume_title,preview_key=self.preview_key,removed=sorted(self.removed),visibility=self.visibility.currentText(),order=self.order,favorites=sorted(self.favorites),custom=self.custom,opens=self.opens,sort=self.sort.currentText(),size=self.size_slider.value()), indent=2, ensure_ascii=True))
        tmp.replace(self.settings)

    def selected(self):
        item=self.active.currentItem()
        return item.data(ROLE) if item else None

    def rebuild(self,*args):
        keep=self.selected();self.grid.clear();self.shelf.clear();self.items={}
        order=self.order
        mode=self.sort.currentText()
        if mode=="Most opened on this device":order=sorted(order,key=lambda k:-self.opens.get(k,0))
        if mode=="FMHY stars":order=sorted(order,key=lambda k:-self.apps[k].get("stars",0))
        if mode in ("A–Z","Z–A"):order=sorted(order,key=lambda k:self.apps[k]["name"].casefold(),reverse=mode=="Z–A")
        query = self.search.text().strip().casefold()
        for key in order:
            a=self.apps[key]
            mode = self.visibility.currentText()
            in_shelf = key in self.favorites and key not in self.removed
            if not in_shelf:
                if self.library_hidden or (key in self.removed) != (mode == "Removed providers"):
                    continue
                if mode == "Favorites only":
                    continue
                if mode == "FMHY starred" and not (key.startswith(streaming.PREFIX) and a.get("stars",0)):
                    continue
                if self.cat.currentIndex()>0 and self.cat.currentText() not in streaming.categories(a):
                    continue
            if query not in a["name"].casefold():continue
            item=QListWidgetItem(STAR_PREFIX.get(a.get("stars",0),"")+a["name"])
            item.setData(ROLE + 1, key in self.favorites)
            item.setData(ROLE, key)
            if in_shelf and self.shelf.count() >= self.favorite_limit and self.library_hidden:
                continue
            (self.shelf if in_shelf and self.shelf.count() < self.favorite_limit else self.grid).addItem(item)
            self.items[key] = item
        for view in (self.shelf,self.grid):
            if view.count():view.setCurrentRow(0)
        if keep in self.items:
            item=self.items[keep];self.active=item.listWidget();self.active.setCurrentItem(item)
        elif not self.active.count():self.active=self.grid if self.grid.count() else self.shelf
        self.selection();self.queue_art()
        QTimer.singleShot(0,self.fit_grid)

    def queue_art(self,*args):
        if not getattr(self,"closing",False):self.timer.start(70)

    def load_art(self):
        for key,item in self.items.items():
            view=item.listWidget()
            if not view.visualItemRect(item).intersects(view.viewport().rect()):continue
            a=self.apps[key];url=key.removeprefix(streaming.PREFIX)
            dest=cache_path(self.artdir,url)
            seed=self.assets/"site-covers"/dest.name
            override = cache_path(self.data/"custom-art", key)
            if override.is_file():
                if item.icon().isNull():item.setIcon(QIcon(str(override)))
                continue
            if item.icon().isNull():
                path=dest if dest.exists() else seed if seed.exists() else a.get("icon") or self.stills[key]
                if path:item.setIcon(QIcon(str(path)))
            if self.launcher.config_data.get("auto_download", True) and key.startswith(streaming.PREFIX) and not dest.exists() and not seed.exists() and url not in self.attempted and len(self.jobs)<8:
                job=Artwork(url,dest);self.jobs[url]=job;self.attempted.add(url)
                job.signals.done.connect(self.art_done);self.pool.start(job)

    def art_done(self,url,path):
        self.jobs.pop(url,None);item=self.items.get(streaming.PREFIX+url)
        if path and item and not cache_path(self.data/"custom-art", streaming.PREFIX+url).exists():item.setIcon(QIcon(path))
        self.queue_art()

    def showEvent(self,e):
        super().showEvent(e);QTimer.singleShot(0,self.fit_grid)

    def resizeEvent(self,e):
        super().resizeEvent(e)
        if hasattr(self, "settings_width") and self.launcher.settings_menu.is_open:
            self.size_settings_panel()
        if hasattr(self,"timer"):QTimer.singleShot(0,self.fit_grid)

    def toggle_library(self):
        self.library_hidden = not self.library_hidden
        self.content_layout.setAlignment(Qt.AlignmentFlag.AlignTop if self.library_hidden else Qt.AlignmentFlag(0))
        self.library_controls.setHidden(self.library_hidden)
        self.library_toggle.setText("Show Library" if self.library_hidden else "Hide Library")
        self.rebuild()
        self.fit_grid()
        self.save()

    def load_snap_duration(self):
        import configparser
        cfg = configparser.ConfigParser(interpolation=None)
        self.tuning = {key: bounds[0] for key, bounds in TUNING.items()}
        self.snap_ms = 80
        try:
            cfg.read(self.config_path, encoding="utf-8")
            for key, (default, lower, upper) in TUNING.items():
                try:
                    self.tuning[key] = max(lower, min(upper, cfg.getint("Tuning", key, fallback=default)))
                except ValueError:
                    pass
            self.snap_ms = max(20, min(500, cfg.getint("Controller", "snap_duration_ms", fallback=80)))
        except (ValueError, OSError, configparser.Error):
            pass

    def validate_config(self, content):
        import configparser
        cfg = configparser.ConfigParser(interpolation=None)
        cfg.read_string(content)
        for key, (default, lower, upper) in TUNING.items():
            if not lower <= cfg.getint("Tuning", key, fallback=default) <= upper:
                raise ValueError(f"{key} must be between {lower} and {upper}.")
        if not 20 <= cfg.getint("Controller", "snap_duration_ms", fallback=80) <= 500:
            raise ValueError("Use a snap duration between 20 and 500 milliseconds.")
        cfg.getboolean("Updates","check_for_releases",fallback=True)
        for key, low, high, default in (("continue_watching_limit",1,15,12),("favorites_heading_pixels",16,64,30)):
            if not low <= cfg.getint("Library",key,fallback=default) <= high:
                raise ValueError(f"{key} must be between {low} and {high}.")

    def reload_config(self):
        import configparser
        try:
            stamp = self.config_path.stat().st_mtime_ns
            if stamp == self.config_stamp:
                return
            self.validate_config(self.config_path.read_text(encoding="utf-8"))
        except (OSError, ValueError, configparser.Error):
            return
        self.config_stamp = stamp
        self.load_snap_duration()
        configured_history, pixels, self.release_check.automatic = preferences(self.data)
        if configured_history != self.config_history_limit:
            self.config_history_limit = self.history_limit = configured_history
            self.save()
        self.fav_label.setStyleSheet(f"font:600 {pixels}px 'Segoe UI'")
        self.library_heading.setStyleSheet(f"font:600 {self.tuning['library_heading_pixels']}px 'Segoe UI'")
        self.resume_heading.setStyleSheet(f"font:600 {self.tuning['continue_watching_heading_pixels']}px 'Segoe UI'")
        self.resume_heading.setFixedHeight(self.resume_heading.sizeHint().height())
        self.backdrop_dwell.setInterval(self.tuning["backdrop_hover_delay_ms"])
        self.backdrop_leave.setInterval(self.tuning["backdrop_leave_delay_ms"])
        self.library_page.fade_ms = self.tuning["backdrop_fade_ms"]
        for card in self.cards:
            card.backdrop_stamp = None
        self.fit_grid()

    def config_enter(self, dialog):
        from PyQt6.QtWidgets import QDialogButtonBox
        panel = self.launcher.joystick_manager.keyboard_panel
        if panel and panel.isVisible():
            panel.close()
        else:
            dialog.findChild(QDialogButtonBox).button(QDialogButtonBox.StandardButton.Save).click()

    def edit_config(self):
        import configparser
        from PyQt6.QtWidgets import QDialog, QPlainTextEdit, QDialogButtonBox
        dialog = QDialog(self)
        manager = self.launcher.joystick_manager
        manager.reveal_pointer()
        manager.snap_motion = None
        dialog.setProperty("keepPointerVisible", True)
        dialog.setCursor(self.launcher.cursor())
        dialog.setWindowTitle("Channelroom configuration")
        dialog.resize(660, 460)
        layout = QVBoxLayout(dialog)
        layout.addWidget(QLabel(str(self.config_path)))
        editor = QPlainTextEdit()
        editor.setProperty("channelroomConfig", True)
        editor.installEventFilter(self)
        dialog.setProperty("channelroomConfig", True)
        try:
            text = self.config_path.read_text(encoding="utf-8")
        except OSError as error:
            QMessageBox.warning(self, "Configuration", str(error))
            return
        existing = configparser.ConfigParser(interpolation=None)
        try:
            text = complete_config(text)
            existing.read_string(text)
            if not existing.has_section("Controller"):
                text += "\n[Controller]\nsnap_duration_ms = 80\n"
        except configparser.Error:
            pass
        editor.setPlainText(text)
        layout.addWidget(editor)
        layout.addWidget(QLabel("Enter saves. Shift+Enter adds a line."))
        dialog.installEventFilter(self)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        layout.addWidget(buttons)
        def save():
            content = editor.toPlainText()
            try:
                self.validate_config(content)
                tmp = self.config_path.with_suffix(".ini.tmp")
                tmp.write_text(content, encoding="utf-8")
                tmp.replace(self.config_path)
            except (configparser.Error, ValueError, OSError) as error:
                QMessageBox.warning(dialog, "Configuration", str(error))
                return
            self.reload_config()
            dialog.accept()
        buttons.accepted.connect(save)
        buttons.rejected.connect(dialog.reject)
        dialog.exec()

    def change_favorite_rows(self):
        self.fit_grid()
        self.save()

    def shelf_size_slider(self, layout, label, value):
        row = QHBoxLayout()
        row.addStretch()
        row.addWidget(QLabel("Tile size"))
        slider = QSlider(Qt.Orientation.Horizontal)
        slider.setAccessibleName(f"{label} tile size")
        slider.setRange(60, 150)
        slider.setValue(shelf_value(value, 100, 60, 150))
        slider.setFixedWidth(100)
        slider.setStyleSheet(SLIDERS)
        row.addWidget(slider)
        layout.addLayout(row)
        slider.valueChanged.connect(self.change_favorite_rows)
        return slider

    def resize_library_shelves(self, delta):
        if self.shelf_drag_origin is None:
            self.shelf_drag_origin = getattr(self, "visible_shelf_offset", self.shelf_extra)
        size = max(-260, min(300, self.shelf_drag_origin + delta))
        if size != self.shelf_extra:
            self.shelf_extra = size
            if not self.shelf_fit_timer.isActive():
                self.shelf_fit_timer.start()

    def finish_library_drag(self):
        self.shelf_drag_origin = None
        if self.shelf_fit_timer.isActive():
            self.shelf_fit_timer.stop()
            self.fit_grid()
        self.save()

    def update_home_clock(self):
        if self.library_page.isVisible():
            parts = []
            if self.launcher.config_data.get("show_clock",True):
                parts.extend((self.launcher.time_label.text(),self.launcher.date_label.text()))
            weather = getattr(self.launcher,"weather_widget",None)
            if weather and self.launcher.config_data.get("show_weather",True):
                parts.extend(label.text() for label in weather.findChildren(QLabel) if label.text() and "<" not in label.text())
            self.home_clock.setToolTip(weather.toolTip() if weather and self.launcher.config_data.get("show_weather", True) else "")
            self.home_clock.setText("   ".join(part for part in parts if part))
            self.home_clock.setVisible(bool(self.home_clock.text()))

    def fit_grid(self, preview_home=False):
        if preview_home or self.library_page.isVisible():
            has_featured = not self.resume_section.isHidden() or not self.shelf.isHidden()
            self.featured_column.setVisible(has_featured)
            page_width = self.library_page.width()
            inset = max(8, min(32, page_width // 45))
            compact = self.library_page.height() < 800
            self.update_home_clock()
            for control in (self.star,self.remove_button,self.move):
                control.setVisible(page_width >= 1250 or (control is self.move and self.move_source is not None))
            self.content_layout.setSpacing(8 if compact else 14)
            font = self.wordmark.font()
            font.setPixelSize(34 if compact else 42)
            if self.wordmark.font() != font:
                self.wordmark.setFont(font)
            top = 4 if compact else min(22, self.library_page.height() // 42)
            self.library_page.layout().setContentsMargins(inset,top,inset,top)
            shelf_budget = max(160, self.library_page.height() - self.content_layout.geometry().top()
                               - (155 if self.library_hidden else 245))
            rows = self.rows_toggle.currentIndex() + 1
            available_width = self.library_page.width() - 2 * inset
            favorite_share = self.tuning["favorites_expanded_share_percent" if self.library_hidden else "favorites_home_share_percent"]
            self.shelf_layout.setStretch(0, 100 - favorite_share)
            self.shelf_layout.setStretch(1, favorite_share)
            has_history = not self.resume_section.isHidden()
            favorite_width = available_width * (favorite_share / 100 if has_history else 1)
            history_width = available_width * (1 - favorite_share / 100)
            favorite_scale = self.tuning["favorites_hidden_library_scale_percent" if self.library_hidden else "favorites_scale_percent"]
            sw = min(round(280 * favorite_scale * self.favorite_tile_size.value() / 10000),
                     max(130, int(favorite_width - 36)))
            featured_width = min(round(300 * self.tuning["continue_watching_width_percent"] * self.history_tile_size.value() / 10000),
                                 max(132, int(history_width - 36)))
            self.shelf.setGridSize(QSize(sw,int(sw*.54)))
            self.shelf.setFixedHeight(int(sw*.54)*rows + 4 + self.shelf.horizontalScrollBar().sizeHint().height() + 2*self.shelf.frameWidth())
            self.history_card_size = QSize(featured_width, max(162, round(featured_width * .53) + 74))
            self.update_resume()
            heights = []
            # Allow for the scrollbar and the styled viewport edges.
            history_bar = self.history_scroll.horizontalScrollBar().sizeHint().height() + 6
            favorite_bar = self.shelf.horizontalScrollBar().sizeHint().height() + 6
            for section, row_height, content_height in (
                    (self.resume_section, self.cards[0].height() + history_bar,
                     self.card_row.minimumSize().height() + history_bar),
                    (self.favorites_section, self.shelf.gridSize().height() + favorite_bar + 4,
                     self.shelf.height())):
                if not section.isHidden():
                    layout = section.layout()
                    margins = layout.contentsMargins()
                    chrome = margins.top() + margins.bottom() + 2 * layout.spacing()
                    chrome += sum(layout.itemAt(i).sizeHint().height() for i in (0, 1))
                    heights.append((chrome + row_height, chrome + max(row_height, content_height)))
            if heights:
                minimum = max(row for row, _ in heights)
                natural_height = max(content for _, content in heights)
                height = max(minimum, min(shelf_budget, natural_height + self.shelf_extra))
                self.visible_shelf_offset = height - natural_height
                self.featured_column.setFixedHeight(height)
            self.library_page.layout().activate()
            self.fit_library_tiles()
            self.library_page.update()
            for view in (self.grid, self.shelf):
                view.viewport().update()
            self.queue_art()

    def fit_library_tiles(self):
        if self.library_hidden:
            return
        viewport = self.grid.viewport()
        width = max(1, viewport.width() - 14)
        preferred = self.size_slider.value()
        columns = max(1, round(width / preferred))
        cell = min(max(1, width // columns), round(preferred * 1.08))
        grid_size = QSize(cell, max(1, round(cell * .54)))
        if self.grid.gridSize() != grid_size:
            self.grid.setGridSize(grid_size)

    def reveal_favorite_row(self, item, _previous):
        if item is not None:
            rect = self.shelf.visualItemRect(item)
            self.favorite_scroll.ensureVisible(0, rect.center().y(), 0, rect.height() // 2)

    def selection(self,*args):
        if getattr(self,"notice_box",None): self.dismiss_notice()
        self.remove_button.setEnabled(bool(self.selected()))
        self.remove_button.setText("Restore tile" if self.visibility.currentText()=="Removed providers" else "Remove tile")
        self.star.setText("★ Unfavorite" if self.selected() in self.favorites else "☆ Favorite")

    def toggle(self):
        key=self.selected()
        if key:
            self.favorites.symmetric_difference_update([key]);self.save();self.rebuild()

    def show_context_menu(self, menu, position, origin):
        from PyQt6 import sip
        menu.setProperty("tileContext", True)
        def restore():
            if sip.isdeleted(origin) or not origin.isVisible() or QApplication.activeModalWidget() or QApplication.activePopupWidget():
                return
            if QApplication.activeWindow() is self.launcher:
                origin.setFocus(Qt.FocusReason.PopupFocusReason)
        menu.aboutToHide.connect(lambda: None if menu.property("typingDismissed") else QTimer.singleShot(0, restore))
        menu.aboutToHide.connect(menu.deleteLater)
        menu.popup(position)

    def physical_typing(self, receiver=None, event=None):
        from PyQt6.QtCore import QCoreApplication
        from PyQt6.QtWidgets import QPlainTextEdit, QTextEdit
        manager = self.launcher.joystick_manager
        manager.input_device = "keyboard"
        panel = manager.keyboard_panel
        popup = QApplication.activePopupWidget()
        popup = popup if isinstance(popup, QMenu) and popup.property("tileContext") else None
        if not popup and not (panel and panel.isVisible()):
            return False
        target = panel.target if panel and panel.isVisible() else QApplication.focusWidget()
        if popup:
            popup.setProperty("typingDismissed", True)
            popup.close()
        if panel and panel.isVisible():
            panel.retain_text_focus = True
            panel.close()
        if event is None:
            return False
        editors = (QLineEdit, QPlainTextEdit, QTextEdit)
        if isinstance(receiver, editors):
            return False
        if not isinstance(target, editors) or not target.isVisible():
            if self.stack.currentWidget() is not self.library_page or QApplication.activeModalWidget():
                return False
            target = self.search
        target.setFocus(Qt.FocusReason.OtherFocusReason)
        QCoreApplication.postEvent(target, QKeyEvent(event.type(), event.key(), event.modifiers(),
                                                    event.text(), event.isAutoRepeat(), event.count()))
        return True

    def tile_menu(self, view, point):
        item = view.itemAt(point)
        if item is None:
            return
        view.setFocus()
        view.setCurrentItem(item)
        self.active = view
        menu = QMenu(self)
        menu.setMinimumWidth(204)
        menu.setStyleSheet(MENU)
        key = item.data(ROLE)
        favorite = menu.addAction("Remove from Favorites" if key in self.favorites else "Add to Favorites")
        if self.sort.currentIndex() == 0:
            menu.addAction("Move tile", self.move.click)
        self.artwork_actions(menu, key)
        menu.addAction("Assign category…", lambda: self.assign_category(key))
        action = menu.addAction(self.remove_button.text())
        def toggle_favorite():
            self.favorites.symmetric_difference_update([key])
            self.save()
            self.rebuild()
        favorite.triggered.connect(toggle_favorite)
        action.triggered.connect(lambda: self.remove_tile(key))
        self.show_context_menu(menu, view.viewport().mapToGlobal(point), view)
        menu.setActiveAction(favorite)

    def visibility_changed(self):
        self.rebuild()
        self.save()

    def remove_selected(self):
        self.remove_tile(self.selected())

    def remove_tile(self, key):
        if not key:
            return
        if key in self.removed:
            self.removed.remove(key)
        else:
            name = self.apps[key]["name"]
            if QMessageBox.question(self, "Remove tile", f"Remove {name} from your library?",
                                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                                    QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
                return
            self.favorites.discard(key)
            self.opens.pop(key, None)
            if key.startswith(streaming.PREFIX):
                self.custom.pop(key[len(streaming.PREFIX):], None)
                catalog = getattr(self.launcher, "_all_apps_backup", self.launcher.apps)
                if any(app["path"] == key for app in catalog):
                    self.removed.add(key)
            else:
                launcher = self.launcher
                for entries in (launcher.apps, getattr(launcher, "_all_apps_backup", [])):
                    entries[:] = [app for app in entries if app["path"] != key]
                launcher.current_index = min(launcher.current_index, max(0,len(launcher.apps)-1))
                launcher.save_config()
                launcher.build_infinite_carousel()
        removed_index = self.visibility.findText("Removed providers")
        self.visibility.blockSignals(True)
        if self.removed and removed_index < 0:
            self.visibility.addItem("Removed providers")
        elif not self.removed and removed_index >= 0:
            if self.visibility.currentIndex() == removed_index:
                self.visibility.setCurrentIndex(0)
            self.visibility.removeItem(removed_index)
        self.visibility.blockSignals(False)
        self.update_catalog()
        self.save()

    def resize_tiles(self):
        self.fit_grid()
        if not self.size_slider.isSliderDown():
            self.save()

    def sort_changed(self):
        self.move.setChecked(False)
        self.move_mode()
        self.move.setEnabled(self.sort.currentIndex()==0)
        self.rebuild();self.save()

    def add_website(self):
        from PyQt6.QtWidgets import QDialog, QDialogButtonBox, QFormLayout
        from .controller_layout import button_labels

        dialog = QDialog(self)
        dialog.setWindowTitle("Add website")
        dialog.setProperty("channelroomAddWebsite", True)
        form = QFormLayout(dialog)
        address_field = QLineEdit()
        address_field.setMinimumWidth(360)
        address_field.setPlaceholderText("https://example.com")
        name_field = QLineEdit()
        name_field.setPlaceholderText("Optional")
        for field in (address_field, name_field):
            field.setProperty("controllerSearch", True)
            field.installEventFilter(self)
        form.addRow("Website address", address_field)
        form.addRow("Tile name", name_field)
        status = QLabel()
        status.setWordWrap(True)
        form.addRow(status)
        manager = self.launcher.joystick_manager
        if manager.joystick:
            status.setText(f"Press {button_labels(manager.joystick)[6]} to add the website.")
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("Add website")
        form.addRow(buttons)
        address = name = ""

        def submit():
            nonlocal address, name
            url = QUrl.fromUserInput(address_field.text().strip())
            if url.scheme() not in ("https", "http") or not url.host() or url.userInfo():
                status.setText("Enter an HTTP or HTTPS website address.")
                address_field.setFocus()
                return
            address = url.toString()
            name = name_field.text().strip() or url.host()
            dialog.accept()

        buttons.accepted.connect(submit)
        buttons.rejected.connect(dialog.reject)
        address_field.setFocus()
        try:
            if not dialog.exec():
                return
        finally:
            panel = manager.keyboard_panel
            if panel and panel.target in (address_field, name_field):
                panel.close()
            dialog.deleteLater()
        self.custom[address]=name.strip()
        self.removed.discard(streaming.PREFIX+address)
        if self.library_hidden:
            self.toggle_library()
        self.visibility.setCurrentIndex(0)
        self.search.clear();self.cat.setCurrentIndex(0);self.update_catalog();self.save()
        item=self.items[streaming.PREFIX+address]
        view=item.listWidget();view.setCurrentItem(item);view.setFocus();view.scrollToItem(item)

    def artwork_actions(self, menu, key):
        menu.addAction("Change artwork…", lambda: self.tile_artwork(key))
        if cache_path(self.data/"custom-art", key).exists():
            menu.addAction("Reset artwork", lambda: self.tile_artwork(key, True))

    def tile_artwork(self, key, reset=False):
        from PyQt6.QtWidgets import QFileDialog
        dest = cache_path(self.data/"custom-art", key)
        try:
            if reset:
                dest.unlink(missing_ok=True)
            else:
                source, _ = QFileDialog.getOpenFileName(self, "Choose tile artwork", "", "Images (*.png *.jpg *.jpeg *.webp)")
                if not source:
                    return
                with Image.open(source) as image:
                    image.thumbnail((1920, 1080))
                    dest.parent.mkdir(exist_ok=True)
                    temp = dest.with_suffix(".tmp")
                    image.convert("RGB").save(temp, "JPEG", quality=92)
                    temp.replace(dest)
            self.rebuild()
            for card in self.cards:
                if getattr(card,"mark",{}).get("key") == key:
                    self.draw_resume_card(card, card.mark)
            self.watchlists.poster_ready(key, None)
        except (OSError, ValueError, Image.DecompressionBombError) as error:
            QMessageBox.warning(self, "Tile artwork", str(error))

    def assign_category(self, key):
        names = sorted(set(self.launcher.category_manager.get_category_names()) |
                       self.library_categories())
        category, ok = QInputDialog.getItem(self, "Assign category", self.apps[key]["name"],
                                             names, names.index(self.apps[key].get("category","Other")), False)
        if ok:
            self.category_overrides[key] = category
            self.update_catalog()
            self.save()

    def choose_start_category(self):
        names = [self.cat.itemText(i) for i in range(self.cat.count())]
        category, ok = QInputDialog.getItem(self, "Startup category", "Show when Channelroom opens",
                                             names, names.index(self.start_category) if self.start_category in names else 0, False)
        if ok:
            self.start_category = category
            self.save()

    def move_mode(self):
        if self.move.isChecked() and self.selected():
            self.move_source = self.selected()
            self.move.setText("Choose position · A / Enter to place · B / Esc to cancel")
        else:
            self.move.setChecked(False)
            self.move_source = None
            self.move.setText("Move tile")
        self.active.setFocus()
        self.active.viewport().update()

    def finish_move(self, commit):
        source, target = self.move_source, self.selected()
        self.move.setChecked(False)
        self.move_mode()
        if commit and source != target and source in self.order and target in self.order:
            slot = self.order.index(target)
            self.order.remove(source)
            self.order.insert(slot, source)
            self.save()
            self.rebuild()
        if source in self.items:
            self.active.setCurrentItem(self.items[source])
            self.active.scrollToItem(self.items[source])

    def focus_neighbor(self, origin, key):
        page = self.stack.currentWidget()
        box = origin.rect()
        surface = origin
        if isinstance(origin, QListWidget) and origin.currentItem():
            box = origin.visualItemRect(origin.currentItem())
            surface = origin.viewport()
        center = surface.mapTo(page, box.center())
        horizontal = key in (Qt.Key.Key_Left, Qt.Key.Key_Right)
        sign = -1 if key in (Qt.Key.Key_Left, Qt.Key.Key_Up) else 1
        candidates = []
        for other in page.findChildren(QWidget):
            if not isinstance(other,(QPushButton,QSlider,QLineEdit,QComboBox,QListWidget)):
                continue
            if other is origin or not other.isVisible() or not other.isEnabled() or not other.focusPolicy():
                continue
            surface = other
            entries = [(other.rect(), None)]
            if isinstance(other, QListWidget):
                surface = other.viewport()
                entries = [(other.visualItemRect(other.item(i)).intersected(surface.rect()), other.item(i))
                           for i in range(other.count())]
            for rect, item in entries:
                if rect.isEmpty():
                    continue
                bounds = rect.translated(surface.mapTo(page, surface.rect().topLeft()))
                delta = bounds.center() - center
                forward, side = (delta.x(), delta.y()) if horizontal else (delta.y(),delta.x())
                if forward * sign <= 0:
                    continue
                cross = (center.y(), bounds.top(), bounds.bottom()) if horizontal else (
                    center.x(), bounds.left(), bounds.right())
                gap = max(0, cross[1]-cross[0], cross[0]-cross[2])
                candidates.append(((gap > 0, abs(forward) + 3*gap, abs(side)), other, item))
        if candidates:
            _, target, item = min(candidates,key=lambda entry:entry[0])
            target.setFocus()
            self.launcher.sound_manager.navigate()
            if item is not None:
                target.setCurrentItem(item)
                target.scrollToItem(item)

    def navigate_favorites(self, key):
        shelf = self.shelf
        current = shelf.currentRow()
        if current < 0:
            return
        rows = self.rows_toggle.currentIndex() + 1
        column, row = divmod(current, rows)
        target = None
        if key in (Qt.Key.Key_Left, Qt.Key.Key_Right):
            adjacent = column + (-1 if key == Qt.Key.Key_Left else 1)
            if 0 <= adjacent * rows < shelf.count():
                target = min(adjacent * rows + row, shelf.count() - 1)
        elif key == Qt.Key.Key_Up:
            if row:
                target = current - 1
            else:
                self.rows_toggle.setFocus()
                self.launcher.sound_manager.navigate()
        elif row + 1 < rows and current + 1 < shelf.count():
            target = current + 1
        else:
            self.focus_neighbor(shelf, key)
        if target is not None:
            shelf.setCurrentRow(target)
            shelf.scrollToItem(shelf.currentItem())
            self.launcher.sound_manager.navigate()

    def focus_search_results(self):
        if not self.search.text().strip() or self.stack.currentWidget() is not self.library_page:
            return False
        for view in (self.active,self.grid,self.shelf):
            if view.isVisible() and view.count():
                if view.currentRow() < 0:
                    view.setCurrentRow(0)
                self.active = view
                view.setFocus()
                view.scrollToItem(view.currentItem())
                self.nav_cursor = QCursor.pos()
                self.launcher.joystick_manager.pointer_mode = False
                return True
        for card in self.cards:
            if card.isVisible():
                card.setFocus()
                self.launcher.joystick_manager.pointer_mode = False
                return True
        return False

    def finish_search(self):
        panel = self.launcher.joystick_manager.keyboard_panel
        if panel and panel.isVisible() and panel.target is self.search:
            panel.close()
        self.focus_search_results()

    def pointer_origin(self, current):
        position = QCursor.pos()
        if position == self.nav_cursor:
            return current
        self.nav_cursor = position
        page = self.stack.currentWidget()
        hit = page.childAt(page.mapFromGlobal(position))
        for view in (self.grid, self.shelf):
            if hit is view.viewport():
                item = view.itemAt(hit.mapFromGlobal(position))
                if item:
                    view.setFocus()
                    view.setCurrentItem(item)
                    return view
        if isinstance(hit,(QPushButton,QComboBox,QSlider,QLineEdit)) and hit.isEnabled():
            hit.setFocus()
            return hit
        return current

    def clear_backdrop(self):
        self.backdrop_card = None
        self.library_page.show_hover(QPixmap())

    def show_card_backdrop(self, card):
        manager = self.launcher.joystick_manager
        if manager.stick_moving or manager.snap_motion is not None or self.backdrop_job is not None:
            self.backdrop_dwell.start()
            return
        path = cache_path(self.resume_frames, card.mark.get("key", ""))
        try:
            stamp = (path, path.stat().st_mtime_ns)
        except OSError:
            self.library_page.show_hover(QPixmap())
            return
        stamp += (self.tuning["backdrop_blur_pixels"],)
        if getattr(card, "backdrop_stamp", None) == stamp:
            self.library_page.show_hover(card.backdrop_image)
            return
        self.backdrop_job = stamp

        def load():
            image = QImage()
            try:
                with Image.open(path) as frame:
                    frame.thumbnail((400, 240))
                    blurred = frame.convert("RGB").filter(ImageFilter.GaussianBlur(stamp[2]))
                image = QImage(blurred.tobytes(), blurred.width, blurred.height, blurred.width * 3,
                               QImage.Format.Format_RGB888).copy()
            except OSError:
                pass
            self.backdrop_ready.emit(card, stamp, image)

        self.pool.start(load)

    def backdrop_pointer_moved(self):
        if self.library_page.fade.state() == QVariantAnimation.State.Running:
            self.library_page.fade.pause()
        if self.library_page.fade.state() == QVariantAnimation.State.Paused:
            self.backdrop_pointer_idle.start()

    def apply_card_backdrop(self, card, stamp, image):
        self.backdrop_job = None
        if cache_path(self.resume_frames, card.mark.get("key", "")) != stamp[0]:
            return
        if self.tuning["backdrop_blur_pixels"] != stamp[2]:
            return
        card.backdrop_stamp = stamp
        card.backdrop_image = QPixmap.fromImage(image)
        if card is self.backdrop_card and not self.backdrop_leave.isActive():
            self.show_card_backdrop(card)

    def eventFilter(self,obj,event):
        if (isinstance(obj, QLineEdit) and obj.property("controllerSearch")
                and event.type() == event.Type.MouseButtonRelease and event.button() == Qt.MouseButton.LeftButton):
            self.launcher.joystick_manager.activate_search(self, obj)
        if obj.property("channelroomConfig") and event.type()==event.Type.KeyPress and event.key() in (Qt.Key.Key_Enter,Qt.Key.Key_Return) and not event.modifiers():
            if not event.isAutoRepeat():
                self.config_enter(obj.window())
            return True
        if not hasattr(self, "grid"):
            return super().eventFilter(obj,event)
        if event.type() == event.Type.Resize and obj is self.grid.viewport():
            QTimer.singleShot(0, self.fit_library_tiles)
        if obj in self.cards:
            if event.type() == event.Type.MouseMove:
                self.backdrop_pointer_moved()
            elif event.type() in (event.Type.Enter, event.Type.FocusIn):
                self.backdrop_leave.stop()
                if event.type() == event.Type.FocusIn:
                    self.history_scroll.ensureWidgetVisible(obj, 4, 0)
                if obj is not self.backdrop_card:
                    self.backdrop_card = obj
                    self.backdrop_dwell.start()
            elif obj is self.backdrop_card and event.type() in (event.Type.Leave, event.Type.FocusOut, event.Type.Hide):
                self.backdrop_dwell.stop()
                self.backdrop_leave.start()
        if obj is self.launcher and event.type() == event.Type.WindowStateChange:
            self.escape_fullscreen.setEnabled(self.launcher.isFullScreen())
            for button in self.window_buttons:
                button.setText(self.mode_label())
            self.sync_player_layout()
        if event.type() in (event.Type.MouseButtonPress, event.Type.MouseButtonRelease,
                            event.Type.MouseButtonDblClick) and event.button() == Qt.MouseButton.LeftButton:
            for view in (self.grid, self.shelf):
                if obj is not view.viewport():
                    continue
                point = event.position().toPoint()
                item = view.itemAt(point)
                key = item.data(ROLE) if item and GridCard.star_rect(view.visualItemRect(item)).contains(point) else None
                if event.type() == event.Type.MouseButtonRelease and self.star_press is not None:
                    pressed, self.star_press = self.star_press, None
                    if pressed == key:
                        view.setCurrentItem(item)
                        self.active = view
                        self.toggle()
                        self.active.setFocus()
                    return True
                if key and event.type() != event.Type.MouseButtonRelease:
                    self.star_press = key
                    return True
        if event.type() == event.Type.KeyPress and obj in (self.grid,self.shelf) and self.move_source:
            key = event.key()
            if key in (Qt.Key.Key_Escape, Qt.Key.Key_Back, Qt.Key.Key_Space, Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Select):
                if not event.isAutoRepeat():
                    self.finish_move(key not in (Qt.Key.Key_Escape, Qt.Key.Key_Back))
                return True
            if key in (Qt.Key.Key_Left,Qt.Key.Key_Right,Qt.Key.Key_Up,Qt.Key.Key_Down):
                obj.keyPressEvent(event)
                return True
        if (event.type() == event.Type.KeyPress and not getattr(self, "dispatching_binding", False) and not event.modifiers()
                and self.stack.currentWidget() is self.library_page and not self.launcher.settings_menu.is_open
                and not isinstance(obj, QLineEdit) and not QApplication.activeModalWidget()
                and not QApplication.activePopupWidget()):
            mapper = self.launcher.key_mapper
            action = mapper.get_action_for_key(event.key())
            if action and event.key() != mapper.DEFAULT_KEYBOARD.get(action):
                commands = {"settings": self.open_settings, "launch": self.open_selected,
                            "quick_search": self.search.setFocus, "change_category": self.cat.showPopup,
                            "delete": self.remove_selected, "reorder_mode": self.move.click,
                            "edit": lambda: self.tile_menu(self.active, self.active.visualItemRect(self.active.currentItem()).center()) if self.active.currentItem() else None}
                if action in commands:
                    if not event.isAutoRepeat():
                        commands[action]()
                    return True
                from PyQt6.QtGui import QKeyEvent
                translated = QKeyEvent(event.type(), mapper.ACTION_TO_DEFAULT_KEY[action], event.modifiers())
                self.dispatching_binding = True
                try:
                    QApplication.sendEvent(obj, translated)
                finally:
                    self.dispatching_binding = False
                return True
        if (event.type() == event.Type.KeyPress and self.stack.currentIndex() == 0
                and not self.launcher.settings_menu.is_open and obj is not self.search
                and not QApplication.activePopupWidget() and not QApplication.activeModalWidget()
                and event.modifiers() in (Qt.KeyboardModifier.NoModifier, Qt.KeyboardModifier.ShiftModifier)
                and event.text().isprintable() and event.text().strip()):
            self.search.setFocus()
            self.search.insert(event.text())
            return True
        if event.type() == event.Type.KeyPress and not event.modifiers():
            key = event.key()
            arrows = (Qt.Key.Key_Left, Qt.Key.Key_Right, Qt.Key.Key_Up, Qt.Key.Key_Down)
            menu = self.launcher.settings_menu
            if obj is self.launcher and menu.is_open:
                menu.keyPressEvent(event)
                return True
            if isinstance(obj,QPushButton) and self.stack.currentIndex()!=0 and not menu.is_open:
                if key in arrows:
                    self.focus_neighbor(obj,key)
                    return True
                if key in (Qt.Key.Key_Return,Qt.Key.Key_Enter):
                    obj.click()
                    return True
            if self.stack.currentIndex() == 0 and not menu.is_open:
                if key in arrows and not self.move.isChecked() and not QApplication.activePopupWidget():
                    if obj is self.search and key == Qt.Key.Key_Down and self.focus_search_results():
                        return True
                    editing = isinstance(obj,QLineEdit) and obj.hasFocus() and key in arrows[:2]
                    if not editing:
                        origin = obj if obj in (self.grid,self.shelf) and obj.hasFocus() else self.pointer_origin(obj)
                        if origin is self.launcher:
                            origin = self.active
                            origin.setFocus()
                        if isinstance(origin,QListWidget):
                            if origin is self.shelf and origin.currentItem():
                                self.navigate_favorites(key)
                                return True
                            previous = origin.currentRow()
                            if origin is self.grid or key in arrows[:2] or self.rows_toggle.currentIndex() == 1:
                                origin.keyPressEvent(event)
                            if previous == origin.currentRow():
                                self.focus_neighbor(origin,key)
                            else:
                                self.launcher.sound_manager.navigate()
                        elif isinstance(origin,(QLineEdit,QSlider)) and key in arrows[:2]:
                            origin.keyPressEvent(event)
                        else:
                            self.focus_neighbor(origin,key)
                        return True
                if obj in (self.grid,self.shelf) and key == Qt.Key.Key_Delete:
                    if not event.isAutoRepeat():
                        self.remove_selected()
                    return True
                if obj in (self.grid,self.shelf) and key in (Qt.Key.Key_Space,Qt.Key.Key_Return,Qt.Key.Key_Enter,Qt.Key.Key_Select):
                    if not event.isAutoRepeat():
                        if self.move.isChecked():
                            self.move.setChecked(False)
                            self.move_mode()
                        else:
                            self.open_selected()
                    return True
                if isinstance(obj, QPushButton) and key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                    obj.click()
                    return True
        if obj is self.launcher:
            return super().eventFilter(obj,event)
        if obj in (self.shelf,self.grid) and event.type()==event.Type.FocusIn:
            self.active=obj;self.selection()
        return super().eventFilter(obj,event)

    def remote_return(self):
        if self.move_source:
            self.finish_move(False)
        elif self.launcher.settings_menu.is_open:
            self.launcher.settings_menu.close_menu()
        elif self.stack.currentWidget() is self.watchlists:
            self.leave_lists()
        elif self.stack.currentWidget() is not self.library_page:
            if self.browser and self.browser.isVisible() and self.move_web_history(-1):
                return
            if getattr(self,"website_origin_lists",False):
                self.stack.setCurrentWidget(self.watchlists)
                self.watchlists.query.setFocus()
            else:
                self.home()

    def go_forward(self):
        if self.browser and self.browser.isVisible():
            self.move_web_history(1)

    def update_web_history_controls(self):
        self.prev.setEnabled(True)
        self.next.setEnabled(self.web_index + 1 < len(self.web_pages))

    def remember_web_page(self, address):
        url = QUrl(address)
        restoring, self.web_restoring = self.web_restoring, False
        if url.scheme() not in ("https", "http") or not url.host() or url.userInfo():
            return
        items = QUrlQuery(url).queryItems()
        if any(key.startswith("__cf_chl") for key, _ in items):
            return
        if self.google_search_host(url):
            if url.path() == "/url":
                return
            query = QUrlQuery(url)
            for tracking in ("ved", "ei", "sei", "oq", "uact", "sclient", "sourceid", "iflsig",
                             "gs_lcrp", "sca_esv", "sxsrf", "biw", "bih", "dpr"):
                query.removeAllQueryItems(tracking)
            url.setQuery(query if not query.isEmpty() else QUrlQuery())
            address = bytes(url.toEncoded()).decode("ascii")
        if restoring and self.web_index >= 0:
            _, search = self.web_pages[self.web_index]
            self.web_pages[self.web_index] = (address, search)
        elif self.web_index < 0 or self.web_pages[self.web_index][0] != address:
            self.web_pages = self.web_pages[:self.web_index + 1] + [(address, None)]
            self.web_pages = self.web_pages[-100:]
            self.web_list_playback = (self.web_list_playback[:self.web_index + 1] + [self.list_playback])[-100:]
            self.web_index = len(self.web_pages) - 1
        else:
            self.web_list_playback[self.web_index] = self.list_playback
        self.update_web_history_controls()

    @staticmethod
    def google_search_host(url):
        host = url.host().casefold().removeprefix("www.")
        return bool(re.fullmatch(r"google\.(?:com|[a-z]{2}|(?:com|co)\.[a-z]{2})", host))

    def remember_web_search(self, address, query):
        if (self.web_restoring or not isinstance(address, str) or not isinstance(query, str)
                or QUrl(address) != QUrl(self.last_page)):
            return
        if self.google_search_host(QUrl(address)):
            return
        self.remember_web_page(self.last_page)
        if self.web_index < 0 or self.web_pages[self.web_index][0] != self.last_page:
            return
        entry = (self.last_page, query[:300])
        if self.web_pages[self.web_index][1] is None:
            self.web_pages = (self.web_pages[:self.web_index+1] + [entry])[-100:]
            self.web_list_playback = (self.web_list_playback[:self.web_index+1] + [self.list_playback])[-100:]
            self.web_index = len(self.web_pages) - 1
        elif self.web_pages[self.web_index] != entry:
            self.web_pages[self.web_index] = entry
            self.web_pages = self.web_pages[:self.web_index+1]
            self.web_list_playback = self.web_list_playback[:self.web_index+1]
        self.update_web_history_controls()

    def move_web_history(self, delta):
        if self.web_restoring:
            return True
        index = self.web_index + delta
        if not 0 <= index < len(self.web_pages):
            return False
        from time import monotonic
        from uuid import uuid4
        self.web_index = index
        self.list_playback = self.web_list_playback[index]
        self.web_restoring = True
        address, query = self.web_pages[index]
        restore = None if query is None else (QUrl(address).host().lower().removeprefix("www."),
            query, uuid4().hex, monotonic()+18, True)
        from_lists = getattr(self, "website_origin_lists", False)
        self.navigate(address, provider_search=restore, history=True)
        self.website_origin_lists = from_lists
        self.update_web_history_controls()
        return True

    def dismiss_notice(self, *args):
        if self.notice_box:
            self.notice_box.hide()
            self.notice_box.deleteLater()
            self.notice_box = None

    def notice(self, text, action=None, callback=None, top=False, timeout=6500, corner=False, recovery_actions=()):
        self.dismiss_notice()
        box = self.notice_box = QFrame(self)
        if (top or corner) and self.browser and self.browser.isVisible():
            flags = (Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint) if action or recovery_actions else (
                Qt.WindowType.ToolTip | Qt.WindowType.WindowTransparentForInput | Qt.WindowType.WindowDoesNotAcceptFocus)
            box.setWindowFlags(flags)
            box.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        box.setStyleSheet("QFrame {background:#19293a;border:2px solid #9dc9ed;border-radius:12px} QLabel {border:none;color:white;font:600 23px 'Segoe UI';padding:10px}")
        layout = QVBoxLayout(box)
        label = QLabel(text)
        label.setTextFormat(Qt.TextFormat.PlainText)
        if corner:
            box.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            label.setStyleSheet("font:600 17px 'Segoe UI';padding:4px 8px;")
            label.setMaximumWidth(min(480, self.width()-48))
            label.setWordWrap(True)
        layout.addWidget(label)
        if action:
            button = QPushButton(action)
            button.clicked.connect(self.dismiss_notice)
            button.clicked.connect(callback)
            layout.addWidget(button)
        if recovery_actions:
            label.setMaximumWidth(max(240, min(590, self.width() - 24)))
            label.setWordWrap(True)
            row = QHBoxLayout()
            layout.addLayout(row)
            box.recovery_buttons = []
            box.recovery_index = None
            for title, run in recovery_actions:
                button = QPushButton(title)
                button.clicked.connect(self.dismiss_notice)
                button.clicked.connect(run)
                row.addWidget(button)
                box.recovery_buttons.append(button)
            if self.launcher.joystick_manager.joystick:
                hint = QLabel("↑  Choose an action")
                hint.setStyleSheet("font-size:15px;padding:0px 5px;color:#b8cce0;")
                layout.addWidget(hint)
        box.adjustSize()
        if corner:
            point = QPoint(max(0,self.width()-box.width()-24), max(0,self.height()-box.height()-24))
        else:
            point = QPoint(max(0,(self.width()-box.width())//2), 18 if top else max(0,(self.height()-box.height())//2))
        box.move(self.mapToGlobal(point) if box.isWindow() else point)
        box.show()
        box.raise_()
        QTimer.singleShot(timeout, lambda: self.dismiss_notice() if self.notice_box is box else None)

    def recovery_key(self, key):
        box = self.notice_box
        buttons = getattr(box, "recovery_buttons", ())
        if not buttons or not box.isVisible():
            return False
        index = box.recovery_index
        if index is None and key != Qt.Key.Key_Up:
            return False
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Space):
            buttons[index].click()
            return True
        if key in (Qt.Key.Key_Escape, Qt.Key.Key_Down):
            self.dismiss_notice()
            return True
        if key not in (Qt.Key.Key_Left, Qt.Key.Key_Right, Qt.Key.Key_Up):
            return False
        if index is not None:
            buttons[index].setStyleSheet("")
        index = 0 if index is None else (index + int(key == Qt.Key.Key_Right) - int(key == Qt.Key.Key_Left)) % len(buttons)
        box.recovery_index = index
        buttons[index].setStyleSheet("border:2px solid #a7daff;background:#345472;")
        return True

    def caption_recovery(self, menu_open=False):
        if menu_open:
            text = "Choose a track in the subtitles menu."
            actions = (("Open subtitles", self.open_subtitles_menu),)
        else:
            text = "Use the player’s CC control or try another provider."
            actions = (("Try another provider", self.choose_from_page),)
        self.notice(text, top=True, timeout=8500, recovery_actions=actions)

    def open_subtitles_menu(self):
        if self.browser and self.browser.isVisible():
            if hasattr(self.browser, "restore_player_focus"):
                self.browser.restore_player_focus()
            self.browser_script("window.__channelroomOpenCaptions?.()")

    def home(self):
        if self.player_state is not None:self.player_fullscreen(False)
        if self.direct:self.direct.stop()
        self.close_browser()
        self.list_playback = False
        self.stack.setCurrentIndex(0);self.show();self.raise_()
        if self.launcher.settings_menu.is_open:self.launcher.settings_menu.close_menu()
        self.active.setFocus();self.queue_art()
        self.fit_grid()
        QTimer.singleShot(0, self.fit_grid)

    def open_selected(self):
        self.dismiss_notice()
        key=self.selected()
        if not key:return
        if key in self.removed:
            self.remove_selected()
            return
        self.launcher.sound_manager.select()
        self.opens[key]=self.opens.get(key,0)+1;self.save()
        if self.sort.currentIndex()==1:self.rebuild()
        if key.startswith(streaming.PREFIX):
            address = key[len(streaming.PREFIX):]
            route, filters = provider_backup.filter_route(address)
            self.navigate(address if filters or QUrl(address).hasQuery() else self.site_filters.get(route, address),
                          browse_entry=route)
        else:self.launcher.launch_entry(self.apps[key])

    def browser_script(self, script):
        if hasattr(self.browser, "command"):
            self.browser.command(9, script)
        else:
            self.page.runJavaScript(script)

    def select_captions(self):
        if self.browser:
            self.browser_script("window.__channelroomToggleCaptions?.()")

    def address_focus(self):
        if self.browser and self.stack.currentWidget()==self.browser_panel:
            self.browser_row.parentWidget().show()
            self.address.setFocus()
            self.address.selectAll()

    def play_direct(self,target):
        self.lists_paused_page = None
        from .direct_player import DirectPlayer
        self.close_browser()
        if self.direct is None:
            self.direct=DirectPlayer(self);self.stack.addWidget(self.direct)
        self.page_changed(target)
        self.stack.setCurrentWidget(self.direct)
        self.direct.open(target)
        self.direct.setFocus()

    def make_resume_card(self):
        button = QPushButton()
        button.setObjectName("resumeCard")
        button.setProperty("tileGlow", self.launcher.config_data.get("tile_glow", True))
        button.setStyleSheet("""
            QPushButton#resumeCard {
                background:#0d1a2a; border:3px solid #24374b; border-radius:11px; padding:0;
            }
            QPushButton#resumeCard:hover {background:#13263a; border-color:#50728f;}
            QPushButton#resumeCard:focus {background:#122439; border-color:#add9ff;}
            QPushButton#resumeCard[tileGlow="true"]:focus {background:#142c44; border-color:#49baff;}
            QLabel {background:transparent; border:0; padding:0;}
        """)
        self.card_row.addWidget(button, 0, len(self.cards))
        button.installEventFilter(self)
        button.clicked.connect(self.launcher.sound_manager.select)
        button.clicked.connect(lambda: self.resume_playback(button.mark))
        button.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        button.customContextMenuRequested.connect(lambda point: self.resume_menu(button, point))
        button.setFixedSize(360,240)
        card = QVBoxLayout(button)
        card.setContentsMargins(8,6,8,6)
        card.setSpacing(2)
        button.image = ResumeArtwork()
        button.caption = QLabel()
        button.episode = QLabel()
        button.provider = QLabel()
        button.time = QLabel()
        button.time.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        button.provider.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        button.bar = QProgressBar()
        button.bar.setRange(0,1000)
        button.bar.setTextVisible(False)
        button.bar.setFixedHeight(6)
        button.bar.setStyleSheet("QProgressBar {background:#30445a;border:0;border-radius:3px}"
                                 "QProgressBar::chunk {background:#29b7fa;border-radius:3px}")
        for child in (button.caption, button.episode, button.provider, button.time):
            child.setTextFormat(Qt.TextFormat.PlainText)
        for child in (button.image, button.caption, button.episode, button.provider, button.time, button.bar):
            child.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        for child in (button.image, button.caption, button.episode):
            card.addWidget(child)
        card.addSpacing(1)
        metadata = button.metadata = QHBoxLayout()
        metadata.setSpacing(7)
        metadata.addWidget(button.provider, 1)
        metadata.addWidget(button.time)
        card.addLayout(metadata)
        card.addWidget(button.bar)
        button.mark = {}
        self.cards.append(button)
        return button

    def library_context_at(self, point):
        hit = QApplication.widgetAt(point)
        if hit is None:
            return False
        for card in self.cards:
            if card.mark and card.isVisible() and (hit is card or card.isAncestorOf(hit)):
                self.resume_menu(card, card.mapFromGlobal(point))
                return True
        for view in (self.grid, self.shelf):
            if hit is view.viewport():
                self.tile_menu(view, view.viewport().mapFromGlobal(point))
                return True
        return False

    def resume_menu(self, button, point):
        mark = button.mark
        menu = QMenu(self)
        menu.setStyleSheet(MENU)
        self.artwork_actions(menu, mark["key"])
        remove = menu.addAction("Remove from Continue Watching")
        backup = menu.addAction("Other ways to watch…")
        backup.triggered.connect(lambda: self.try_provider(mark["key"],mark.get("title",""),mark))
        remove.triggered.connect(lambda: self.remove_resume(mark))
        self.show_context_menu(menu,button.mapToGlobal(point),button)
        menu.setActiveAction(remove)

    def remove_resume(self, mark):
        self.remove_resume_entries((mark,))

    def manage_resume(self):
        self.manage_shelf(False)

    def manage_shelf(self, favorites):
        from PyQt6.QtWidgets import QDialog, QDialogButtonBox

        name = "Favorites" if favorites else "Continue Watching"
        dialog = QDialog(self)
        dialog.setWindowTitle("Manage " + name)
        dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        dialog.setProperty("shelfManager", True)
        dialog.setCursor(self.launcher.cursor())
        dialog.setStyleSheet(CONTROLS + "QDialog {background:#1c1f25;} QListWidget {background:#16191f;}")
        layout = QVBoxLayout(dialog)
        count_row = QHBoxLayout()
        label = QLabel()
        count_row.addWidget(label)
        limit = QSlider(Qt.Orientation.Horizontal)
        limit.setAccessibleName(name + " visible tile limit")
        limit.setRange(1, 15)
        count_row.addWidget(limit, 1)
        layout.addLayout(count_row)

        def render_limit(value):
            label.setText(f"Visible tiles   {value} / 15")
            warning = "More than 12 tiles may reduce performance" if value > 12 else ""
            limit.setToolTip(warning)
            limit.setStyleSheet(SLIDERS + ("QSlider::sub-page:horizontal {background:#d75762;}" if warning else ""))

        limit.setValue(self.favorite_limit if favorites else self.history_limit)
        render_limit(limit.value())

        def update_limit(value):
            render_limit(value)
            if favorites:
                self.favorite_limit = value
                self.rebuild()
            else:
                self.history_limit = value
                self.update_resume()
                self.fit_grid()
            self.save()

        limit.valueChanged.connect(update_limit)
        entries = QListWidget()
        entries.setAccessibleName(name + " entries")
        layout.addWidget(entries)
        records = ((self.apps[key]["name"], key) for key in self.order if key in self.favorites and key in self.apps) if favorites else (
            (mark.get("title") or mark["key"], mark) for mark in self.history)
        for title, record in records:
            item = QListWidgetItem(title, entries)
            item.setData(ROLE, record)
            item.setCheckState(Qt.CheckState.Unchecked)
        entries.setCurrentRow(0)

        actions = QHBoxLayout()
        layout.addLayout(actions)
        def select_all():
            for index in range(entries.count()):
                entries.item(index).setCheckState(Qt.CheckState.Checked)
            entries.setFocus()

        self.button(actions, "Select all", select_all)
        actions.addStretch()
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        remove = buttons.addButton("Remove selected", QDialogButtonBox.ButtonRole.ActionRole)
        remove.setEnabled(False)
        buttons.rejected.connect(dialog.reject)
        actions.addWidget(buttons)

        def checked():
            return [entries.item(index) for index in range(entries.count())
                    if entries.item(index).checkState() == Qt.CheckState.Checked]

        def update_remove(*_):
            selected = len(checked())
            remove.setText(f"Remove selected ({selected})" if selected else "Remove selected")
            remove.setEnabled(bool(selected))

        def remove_selected():
            items = checked()
            values = [item.data(ROLE) for item in items]
            if favorites:
                self.favorites.difference_update(values)
                self.save()
                self.rebuild()
            else:
                self.remove_resume_entries(values)
            for item in items:
                entries.takeItem(entries.row(item))
            update_remove()

        entries.itemChanged.connect(update_remove)
        remove.clicked.connect(remove_selected)
        screen = self.screen().availableGeometry()
        dialog.resize(min(630, screen.width() - 48), min(460, screen.height() - 48))
        dialog.open()
        limit.setFocus()

    def remove_resume_entries(self, entries):
        identities = set().union(*(watching_keys(mark) for mark in entries))
        if not identities:
            return
        self.history = [entry for entry in self.history if watching_keys(entry).isdisjoint(identities)]
        if self.resume_request and not watching_keys(self.resume_request).isdisjoint(identities):
            self.resume_request = None
        if self.playback and not watching_keys(dict(self.playback, title=self.resume_title)).isdisjoint(identities):
            self.preview_timer.stop()
            self.capture_bucket = None
            self.playback = self.history[0].copy() if self.history else {}
            self.resume_title = self.playback.pop("title", "")
            key = self.playback.get("key", "")
            self.preview_file = cache_path(self.resume_frames, key)
            self.preview_key = sha256(key.encode()).hexdigest() if self.preview_file.exists() else ""
        self.clear_backdrop()
        while len(self.cards) > max(1, len(self.history)):
            card = self.cards.pop()
            self.card_row.removeWidget(card)
            card.hide()
            card.deleteLater()
        self.update_resume()
        self.save()

    def resume_playback(self, mark=None):
        mark = mark or self.playback
        if not mark:
            return
        self.open_saved(mark["key"],mark.get("title",""),mark)

    def open_saved(self, address, title="", mark=None):
        from_list = mark is None
        self.launch_provider(address, title, mark or {}, set(), from_list=from_list)

    def remember_catalog(self,address,link):
        if isinstance(link,str) and len(link)<1024 and QUrl(link).host() in ("themoviedb.org","www.themoviedb.org") and provider_backup.media_id(link):
            self.catalog_links[provider_backup.page_key(address)] = link

    def backup_for(self,address):
        key = provider_backup.page_key(address)
        return self.provider_links.get(key) or provider_backup.alternate(address) or provider_backup.alternate(self.catalog_links.get(key,""))

    def choose_from_page(self):
        from .watchlists import PAGE_INFO
        from uuid import uuid4
        request = uuid4().hex
        self.provider_title_request = (request,self.last_page)
        if hasattr(self.browser,"command"):
            self.browser.command(9,"chrome.webview.postMessage({providerRequest:"+json.dumps(request)+",page:"+PAGE_INFO+"})")
        else:
            self.page.runJavaScript(PAGE_INFO,lambda info:self.provider_title_ready(request,info))
        QTimer.singleShot(1200,lambda:self.provider_title_ready(request,{}))

    def provider_title_ready(self, request, info):
        if getattr(self,"provider_title_request",None) != (request,self.last_page):
            return
        self.provider_title_request = None
        if not self.browser or not self.browser.isVisible():
            return
        title = ""
        if isinstance(info,dict) and QUrl(info.get("url","")) == QUrl(self.last_page):
            title = info.get("title","")
        inherited = self.provider_chain_title if provider_backup.page_key(self.last_page) == self.provider_chain_key else ""
        path = QUrl(self.last_page).path().strip("/").split("/")
        if inherited and (path == [""] or "search" in path):
            self.try_provider(self.last_page, provider_search_title(inherited, title))
        else:
            self.try_provider(self.last_page, provider_search_title(title, inherited))

    def sync_browser_cursor(self, hidden):
        if not self.browser or not self.browser.isVisible():
            return
        if hidden:
            style = "* { cursor: none !important }"
        elif self.loading:
            style = self.browser_busy_css
        else:
            style = f"html, body, a, button {{ cursor: {self.browser_cursor} }}"
        script = """(() => {
          if (!document.documentElement) return;
          let node = document.getElementById('channelroom-pointer-style');
          if (!node) {
            node = document.createElement('style');
            node.id = 'channelroom-pointer-style';
            document.documentElement.appendChild(node);
          }
          const style = %s;
          if (node.textContent !== style) node.textContent = style;
          window.__channelroomCursorSnap?.(%s);
        })()""" % (json.dumps(style), json.dumps(self.launcher.config_data.get("gamepad_cursor_snap", False)))
        if hasattr(self.browser, "command"):
            self.browser.command(9, script)
        else:
            self.page.runJavaScript(script)

    def advance_loading_cursor(self):
        if self.loading and self.browser_busy_cursors and self.browser and self.browser.isVisible():
            delay, cursor = self.browser_busy_cursors[self.browser_busy_index]
            self.browser_panel.setCursor(cursor)
            if hasattr(self.browser, "show_working_cursor"):
                self.browser.show_working_cursor()
            self.browser_busy_index = (self.browser_busy_index + 1) % len(self.browser_busy_cursors)
            self.browser_busy_timer.start(delay)

    def set_browser_loading(self, loading):
        was_loading = self.loading
        self.loading = loading
        self.update_browser_load_button()
        if loading:
            if not was_loading:
                self.browser_busy_index = 0
                self.browser_panel.setCursor(Qt.CursorShape.BusyCursor)
                self.advance_loading_cursor()
        else:
            self.browser_busy_timer.stop()
            self.browser_panel.unsetCursor()
            if hasattr(self.browser, "release_working_cursor"):
                self.browser.release_working_cursor()
        QTimer.singleShot(0, lambda: self.sync_browser_cursor(
            self.launcher.joystick_manager.hidden_pointer_at is not None))

    def fill_provider_search(self):
        from time import monotonic
        self.sync_browser_cursor(getattr(self.launcher.joystick_manager, "hidden_pointer_at", None) is not None)
        if self.provider_episode_hint and self.browser and hasattr(self.browser, "command"):
            host, title, season, episode, request, deadline = self.provider_episode_hint
            if monotonic() < deadline and provider_backup.search_host_matches(host, QUrl(self.last_page).host()):
                self.browser_script(provider_backup.episode_link_script(title, season, episode, request))
        pending = getattr(self,"pending_provider_search",None)
        if not pending:
            return
        host, title, request, deadline, *restore = pending
        remaining = round((deadline - monotonic()) * 1000)
        if remaining <= 0 or not provider_backup.search_host_matches(host, QUrl(self.last_page).host()):
            return
        self.browser_script(provider_backup.fill_search_script(host, title, request, remaining, bool(restore)))
        if not hasattr(self.browser, "command"):
            def check():
                if self.pending_provider_search != pending or not self.browser:
                    return
                def received(result):
                    if self.pending_provider_search != pending:
                        return
                    if isinstance(result, dict) and result.get("request") == request and result.get("state"):
                        self.provider_search_finished(request, result["state"])
                    else:
                        QTimer.singleShot(400, check)
                self.page.runJavaScript(
                    "(({request,state} = {}) => ({request,state}))(window.__channelroomProviderSearch)", received)
            QTimer.singleShot(400, check)

    def provider_search_running(self):
        return bool(self.pending_provider_search and monotonic() < self.pending_provider_search[3])

    def cancel_provider_search(self):
        self.provider_episode_hint = None
        pending, self.pending_provider_search = self.pending_provider_search, None
        if pending and self.browser:
            request = json.dumps(pending[2])
            self.browser_script(f"""(() => {{
                const task = window.__channelroomProviderSearch;
                if (task?.request === {request} && task.active) task.stop();
            }})()""")
            self.update_browser_load_button()

    def update_browser_load_button(self):
        self.reload.setText("Stop" if self.loading or self.pending_provider_search else "Reload")

    def expire_provider_search(self, pending):
        if self.pending_provider_search is pending:
            self.cancel_provider_search()

    def toggle_browser_loading(self):
        if not (self.loading or self.pending_provider_search):
            self.browser.reload()
            return
        self.cancel_provider_search()
        self.pending = None
        self.web_restoring = False
        self.browser.stop()
        self.set_browser_loading(False)

    def provider_search_finished(self, request, state, point=None):
        pending = self.pending_provider_search
        if not pending or pending[2] != request:
            return
        host, title, *_ = pending
        if state not in ("done", "search-open", "cancelled", "fill", "enter", "open", "unavailable"):
            return
        if state in ("fill", "enter", "open"):
            if (not self.browser or not self.browser.isVisible() or not hasattr(self.browser, "command")
                    or not provider_backup.search_host_matches(host, QUrl(self.last_page).host())):
                return
            if state == "open":
                if (host == "movy.sx" and isinstance(point, list) and len(point) == 2
                        and all(type(v) in (int, float) and 0 <= v < 12000 for v in point)
                        and not QApplication.activeModalWidget() and not self.launcher.settings_menu.is_open):
                    x, y = point
                    for event_type, buttons in (("mousePressed", 1), ("mouseReleased", 0)):
                        self.browser.command(13, json.dumps(dict(type=event_type, x=x, y=y, button="left",
                                                                 buttons=buttons, clickCount=1)))
                return
            if state == "fill":
                self.browser.command(10, json.dumps({"text": title}))
                return
        self.pending_provider_search = None
        self.update_browser_load_button()
        if not self.browser or not self.browser.isVisible():
            return
        if state == "search-open" and len(pending) == 4:
            self.remember_web_search(self.last_page, title)
        if state == "enter":
            for event_type in ("rawKeyDown", "char", "keyUp"):
                self.browser.command(11, json.dumps(dict(type=event_type, key="Enter", code="Enter",
                    windowsVirtualKeyCode=13, **({"text": "\r"} if event_type == "char" else {}))))
        elif state == "unavailable" and len(pending) == 4:
            recovery = self.recovery
            self.notice("Couldn’t find this provider’s search box.", top=True, timeout=9500, recovery_actions=(
                ("Copy title", lambda: QApplication.clipboard().setText(title)),
                ("Try another provider", lambda: self.try_provider(self.last_page,
                    recovery["title"] if recovery else title, tried=recovery["tried"] if recovery else None)),
            ))

    def offer_provider_episode(self, request, page, address):
        hint = self.provider_episode_hint
        if not (hint and isinstance(page, str) and isinstance(address, str)
                and hint[4] == request and monotonic() < hint[5] and self.browser and self.browser.isVisible()):
            return
        current, link = QUrl(page), QUrl(address)
        if (current != QUrl(self.last_page) or not provider_backup.search_host_matches(hint[0], current.host())
                or not link.isValid() or link.userInfo() or link == current
                or (link.scheme(), link.host(), link.port()) != (current.scheme(), current.host(), current.port())):
            return
        _, title, season, episode, *_ = hint
        self.provider_episode_hint = None
        self.notice(f"{title} · Season {season}, Episode {episode}", "Open episode",
                    lambda: self.navigate(address, from_list=self.list_playback)
                    if current == QUrl(self.last_page) else None, top=True, timeout=9500)

    def try_provider(self,address,title,mark=None,tried=None):
        from PyQt6.QtWidgets import QDialog, QDialogButtonBox
        key = provider_backup.page_key(address)
        excluded = set(tried or ()) | {key}
        source = QUrl(address).host().lower().removeprefix("www.")
        saved = self.provider_links.get(key)
        catalog = self.catalog_links.get(key, "")
        exact = provider_backup.alternate(address) or provider_backup.alternate(catalog)
        destinations = {provider_backup.page_key(u) for u in (address,saved,exact) if u}
        mark = mark or next((m for m in self.history if provider_backup.page_key(m["key"]) in destinations), {})
        title = provider_search_title(title, mark.get("title"),
            *(entries.get(address) for entries in self.watchlists.lists.values()))
        dialog = QDialog(self)
        dialog.setWindowTitle("Other ways to watch")
        dialog.setProperty("providerChooser", True)
        dialog.setStyleSheet(MENU + " QDialog {background:#18202b;color:white} QListWidget{padding:5px;background:#202a36;color:white} QListWidget::item{padding:10px} QListWidget::item:selected{background:#385572} QListWidget::item:hover{background:#4a6b89}")
        dialog.resize(min(self.width()-30,620),390)
        layout = QVBoxLayout(dialog)
        heading = QLabel(title or "Choose a provider")
        heading.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(heading)
        filters = QHBoxLayout()
        layout.addLayout(filters)
        query = QLineEdit()
        query.setPlaceholderText("Search providers")
        query.setAccessibleName("Search providers")
        query.setProperty("controllerSearch",True)
        query.installEventFilter(self)
        filters.addWidget(query,1)
        favorite_sort = QPushButton("Favorites first")
        favorite_sort.setCheckable(True)
        favorite_sort.setChecked(self.provider_favorites_first)
        filters.addWidget(favorite_sort)
        options = QListWidget()
        options.setObjectName("providerOptions")
        options.setMouseTracking(True)
        options.viewport().setMouseTracking(True)
        options.setAccessibleName("Providers")
        options.setIconSize(QSize(24,24))
        layout.addWidget(options)
        heart = QPixmap(24,24)
        heart.fill(Qt.GlobalColor.transparent)
        painter = QPainter(heart)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        painter.setFont(QFont("Segoe UI Symbol", 15))
        painter.setPen(QColor("#ff769c"))
        painter.drawText(heart.rect(), Qt.AlignmentFlag.AlignCenter, "♥")
        painter.end()
        heart_icon = QIcon(heart)
        heart_icon.addPixmap(heart, QIcon.Mode.Selected)
        def add(label,kind,url="",favorite=False):
            item = QListWidgetItem(label,options)
            item.setData(ROLE,(kind,url))
            if favorite:
                item.setIcon(heart_icon)
        suffix = ""
        if mark.get("position"):
            minutes, seconds = divmod(int(mark["position"]),60)
            hours, minutes = divmod(minutes,60)
            timestamp = f"{hours}:{minutes:02d}:{seconds:02d}" if hours else f"{minutes}:{seconds:02d}"
            suffix = "  ·  Resume at " + timestamp
        identity = provider_backup.media_id(address) or provider_backup.media_id(catalog)
        reason = "Exact episode match" if identity and identity[0]=="tv" else "Exact movie match"
        candidates = [(saved,"Your saved backup"), (exact,reason)]
        if exact:
            candidates.append((provider_backup.alternate(exact),reason))
        def populate():
            selected = options.currentItem().data(ROLE) if options.currentItem() else None
            options.clear()
            matches = {}
            for url, detail in candidates:
                if url and provider_backup.page_key(url) not in excluded:
                    matches.setdefault(QUrl(url).host().lower().removeprefix("www."),(url,detail))
            ranked = {}
            term = re.sub(r"[^\w]+", "", query.text().casefold())
            for path in self.order:
                if not path.startswith(streaming.PREFIX) or path in self.removed:
                    continue
                url = path[len(streaming.PREFIX):]
                host = QUrl(url).host().lower().removeprefix("www.")
                name = self.apps[path]["name"]
                searchable = re.sub(r"[^\w]+", "", (name+" "+host).casefold())
                if not host or host == source or term not in searchable:
                    continue
                favorite = path in self.favorites
                stars = self.apps[path].get("stars",0)
                rank = (favorite_sort.isChecked() and favorite, stars)
                if host in ranked and ranked[host][0] >= rank:
                    continue
                target,detail = matches.get(host,(url,"Search website"))
                if provider_backup.page_key(target) in excluded:
                    continue
                label = STAR_PREFIX.get(stars, "") + name
                ranked[host] = (rank,label+"  ·  "+detail+(suffix if host in matches else ""),
                                "direct" if host in matches else "website",target,favorite)
            for _,label,kind,url,favorite in sorted(ranked.values(),key=lambda row:row[0],reverse=True):
                add(label,kind,url,favorite)
            add("Paste a title link…","paste")
            options.setCurrentRow(next((i for i in range(options.count()) if options.item(i).data(ROLE)==selected),0))
        def sort_changed(value):
            self.provider_favorites_first = value
            self.save()
            populate()
        query.textChanged.connect(populate)
        favorite_sort.toggled.connect(sort_changed)
        self.catalog_changed.connect(populate)
        dialog.finished.connect(lambda: self.catalog_changed.disconnect(populate))
        populate()
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Open | QDialogButtonBox.StandardButton.Cancel)
        layout.addWidget(buttons)
        buttons.rejected.connect(dialog.reject)
        shortcut = QShortcut(QKeySequence("Space"),options)
        shortcut.setContext(Qt.ShortcutContext.WidgetShortcut)
        options.setFocus()
        entry = QLineEdit()
        layout.insertWidget(layout.count()-1,entry)
        entry.hide()
        selection = None
        def advance():
            nonlocal title, selection
            if not dialog.isVisible():
                return
            item = options.currentItem()
            if item is None:
                return
            kind,target = selection or item.data(ROLE)
            if kind == "paste" and not options.isHidden():
                selection = kind, target
                options.hide()
                entry.show()
                query.hide()
                favorite_sort.hide()
                heading.setText("Link a backup on another provider")
                entry.setPlaceholderText("Paste the movie or episode URL")
                entry.setFocus()
                return
            if kind == "website":
                if not title:
                    if entry.isHidden():
                        selection = kind, target
                        options.hide()
                        query.hide()
                        favorite_sort.hide()
                        heading.setText("Enter the movie or episode title")
                        entry.setPlaceholderText("Movie or episode title")
                        entry.setAccessibleName("Movie or episode title")
                        entry.setProperty("controllerSearch", True)
                        entry.installEventFilter(self)
                        entry.show()
                        entry.setFocus()
                        return
                    title = provider_search_title(entry.text())
                    if not title:
                        entry.setFocus()
                        return
                from time import monotonic
                from uuid import uuid4
                coordinates = provider_backup.episode_coordinates(address, title)
                if not coordinates and provider_backup.page_key(address) == self.provider_chain_key:
                    coordinates = self.provider_chain_episode
                dialog.accept()
                waves_url = provider_backup.waves_search_url(target, title, address)
                if waves_url:
                    self.launch_provider(waves_url, title, {}, excluded, episode=coordinates, from_list=self.list_playback)
                    return
                pending = (QUrl(target).host().lower().removeprefix("www."),
                           provider_backup.search_title(title)[:300], uuid4().hex, monotonic()+24)
                self.launch_provider(target, title, {}, excluded, pending, episode=coordinates, from_list=self.list_playback)
                QTimer.singleShot(24100, lambda: self.provider_search_finished(pending[2], "unavailable"))
                return
            if kind == "paste":
                url = QUrl(entry.text().strip())
                if url.scheme() not in ("https","http") or not url.host() or url.userInfo() or url.host().lower().removeprefix("www.")==source:
                    heading.setText("Enter an HTTP or HTTPS title link on a different website.")
                    entry.setFocus()
                    return
                target = url.toString()
                self.provider_links[key] = target
                self.provider_links.setdefault(provider_backup.page_key(target),address)
                self.save()
            dialog.accept()
            self.launch_provider(target, title, mark, excluded, from_list=self.list_playback)
        buttons.accepted.connect(advance)
        entry.returnPressed.connect(advance)
        options.itemActivated.connect(advance)
        options.itemClicked.connect(advance)
        shortcut.activated.connect(advance)
        dialog.finished.connect(dialog.deleteLater)
        dialog.open()

    def provider_failed(self,address):
        recovery = self.recovery
        if not recovery or provider_backup.page_key(address) != recovery["key"] or not self.browser or not self.browser.isVisible():
            return
        tried = recovery["tried"] | {recovery["key"]}
        self.recovery = None
        self.notice("This provider couldn’t open the page.", top=True, timeout=9500, recovery_actions=(
            ("Try another provider", lambda: self.try_provider(address, recovery["title"], recovery["mark"], tried)),
        ))

    def launch_provider(self,address,title,mark,tried,search=None,*,episode=None,from_list=False):
        panel = self.launcher.joystick_manager.keyboard_panel
        if panel and panel.isVisible():
            panel.retain_text_focus = True
            panel.close()
        url = QUrl(address)
        if from_list:
            url = self.watchlists.without_timestamp(url)
            mark = {}
        if mark and url.host().lower() in ("flystream.net","www.flystream.net") and url.path().startswith(("/movie/","/tv/","/show/")):
            query = QUrlQuery(url)
            for key, value in (("play","1"),("t",str(int(mark["position"])))):
                query.removeAllQueryItems(key)
                query.addQueryItem(key,value)
            url.setQuery(query)
        target = bytes(url.toEncoded()).decode("ascii")
        recovery = dict(key=provider_backup.page_key(target), title=title, mark=mark, tried=tried, episode=episode)
        self.navigate(target, recovery=recovery, bookmark=dict(mark,key=target) if mark else None,
                      provider_search=search, from_list=from_list)

    def update_resume(self):
        query = self.search.text().strip().casefold()
        records = [entry for entry in self.history[:self.history_limit]
                   if query in (entry.get("title", "") + " " + entry["key"]).casefold()]
        self.resume_section.setVisible(bool(records))
        self.featured_column.setVisible(bool(records) or (hasattr(self,"shelf") and not self.shelf.isHidden()))
        for button in self.cards[len(records):]:
            button.hide()
        if not records:
            return
        base = getattr(self, "history_card_size", QSize(360, 240))
        width, height = base.width(), base.height()
        rows = min(len(records), self.history_rows.currentIndex() + 1)
        if rows == 2:
            width = min(width, max(175, round(width * .52)))
            height = max(122, round(width * .36) + 54)
        while len(self.cards) < len(records):
            self.make_resume_card()
        for index, (button, mark) in enumerate(zip(self.cards, records)):
            position = (index % rows, index // rows)
            if self.card_row.itemAtPosition(*position) is None or self.card_row.itemAtPosition(*position).widget() is not button:
                self.card_row.addWidget(button, *position)
            button.show()
            provider = QUrl(mark["key"]).host().lower().removeprefix("www.")
            provider = self.resume_providers.get(provider, provider)
            if (button is self.resume or button.mark != mark or button.size() != QSize(width,height)
                    or getattr(button,"compact",None) != (rows == 2) or getattr(button,"provider_name",None) != provider):
                button.mark = mark
                button.compact = rows == 2
                button.provider_name = provider
                card = button.layout()
                card.setContentsMargins(7,6,7,6) if button.compact else card.setContentsMargins(9,8,9,8)
                title_pixels = max(14, min(18, width // 16)) if button.compact else max(16, min(24, width // 17))
                meta_pixels = max(11, min(13, width // 19)) if button.compact else max(12, min(16, width // 26))
                title_font = QFont("Segoe UI")
                title_font.setPixelSize(title_pixels)
                title_font.setWeight(QFont.Weight.DemiBold)
                button.caption.setFont(title_font)
                meta_font = QFont("Segoe UI")
                meta_font.setPixelSize(meta_pixels)
                for label, color in ((button.episode, "#e4eefb"), (button.provider, "#bdd1e6"), (button.time, "#edf7ff")):
                    label.setFont(meta_font)
                    label.setStyleSheet(f"color:{color};")
                button.setFixedSize(width, height)
                self.draw_resume_card(button, mark)

    def draw_resume_card(self, button, mark):
        address = mark["key"]
        url = QUrl(address)
        saved_title = provider_search_title(mark.get("title"))
        catalog = self.catalog_links.get(provider_backup.page_key(address), "") if url.isValid() else ""
        title, episode = watching_title(address, saved_title, catalog)
        title = title or url.host() + url.path().rstrip("/") or address
        card = button.layout()
        margins = card.contentsMargins()
        width = max(1, button.width() - margins.left() - margins.right() - 6)
        label = QTextLayout(title, button.caption.font())
        wrap = QTextOption()
        wrap.setWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
        label.setTextOption(wrap)
        label.beginLayout()
        first = label.createLine()
        first.setLineWidth(width)
        text_units = title.encode("utf-16-le", errors="surrogatepass")
        prefix = text_units[:first.textLength() * 2].decode("utf-16-le", errors="surrogatepass")
        split = len(prefix)
        label.endLayout()
        title_lines = prefix.rstrip()
        if split < len(title):
            title_lines += "\n" + button.caption.fontMetrics().elidedText(title[split:].lstrip(), Qt.TextElideMode.ElideRight, width)
        button.caption.setText(title_lines)
        button.episode.setText(button.episode.fontMetrics().elidedText(episode, Qt.TextElideMode.ElideRight, width))
        button.episode.setVisible(bool(episode))
        position, duration = mark["position"], mark["duration"]
        button.bar.setValue(round(1000 * min(position, duration) / duration))

        def timestamp(seconds):
            minutes, sec = divmod(int(seconds), 60)
            hours, minutes = divmod(minutes, 60)
            return f"{hours}:{minutes:02d}:{sec:02d}" if hours else f"{minutes}:{sec:02d}"

        time = f"{timestamp(position)} / {timestamp(duration)}"
        button.time.setText(time)
        provider_width = max(1, width - button.time.fontMetrics().horizontalAdvance(time) - button.metadata.spacing())
        provider = button.provider_name
        button.provider.setText(button.provider.fontMetrics().elidedText(provider, Qt.TextElideMode.ElideRight, provider_width))
        info = "\n".join(part for part in (title, episode, f"{provider} · {time}", address) if part)
        button.setToolTip(info)
        button.setAccessibleName("Continue watching: " + ", ".join(part for part in (title, episode, provider, time) if part))
        art = cache_path(self.data/"custom-art", address)
        if not art.exists():
            art = cache_path(self.resume_frames, address)
        if not art or not art.exists():
            root = url.scheme() + "://" + url.authority()
            candidates = [cache_path(folder, address) for folder in (self.artdir,self.assets/"site-covers")
                          for address in (root,root+"/")]
            art = next((path for path in candidates if path.exists()), self.assets/"icons"/"channelroom.png")
        button.image.set_artwork(art, contain=art == self.assets/"icons"/"channelroom.png")

    def resume_message(self):
        mark = self.resume_request or {}
        saved = {k: mark[k] for k in ("position","duration")} if mark.get("key") == self.last_page else None
        if saved and self.recovery and self.recovery["tried"]:
            saved["transferred"] = True
        return json.dumps(dict(url=self.last_page,saved=saved, fresh=self.list_playback))

    def record_progress(self, progress):
        if not isinstance(progress,dict) or progress.get("key") != self.last_page:
            return
        if settings_page(self.last_page):
            return
        position, duration = progress.get("position"), progress.get("duration")
        if not all(isinstance(v,(float,int)) and math.isfinite(v) for v in (position,duration)) or not 0 <= position <= duration or duration <= 0:
            return
        self.current_media_page = self.last_page
        if self.list_playback:
            title = progress.get("title")
            if isinstance(title, str) and not generic_title(title):
                self.watchlists.repair_title(self.last_page, title.strip())
            return
        if not position:
            return
        if movie_preview(self.last_page, duration):
            return
        self.remember_catalog(self.last_page,progress.get("catalog"))
        mark = dict(key=self.last_page, position=round(position,1), duration=duration)
        if mark == self.playback and not (progress.get("title") and progress["title"] != self.resume_title):
            return
        if self.playback.get("key") != self.last_page:
            self.resume_title = ""
        if isinstance(progress.get("title"), str) and progress["title"].strip() and not generic_title(progress["title"]):
            title = progress["title"].strip()
            if title != self.resume_title:
                self.watchlists.repair_title(self.last_page, title)
            self.resume_title = title
        keys = watching_keys(dict(mark, title=self.resume_title))
        previous = next((entry for entry in self.history if not watching_keys(entry).isdisjoint(keys)), {})
        if not self.resume_title and previous and not generic_title(previous.get("title", "")):
            self.resume_title = previous.get("title", "")
        recovery = self.recovery
        if recovery and recovery["key"] == provider_backup.page_key(self.last_page) and recovery["tried"]:
            self.resume_title = recovery["title"] or self.resume_title
            if abs(duration-recovery["mark"].get("duration",duration)) < min(90,duration*.02):
                self.history = [entry for entry in self.history if provider_backup.page_key(entry["key"]) not in recovery["tried"]]
        self.history = unique_history([dict(mark, title=self.resume_title), *self.history])[:15]
        self.preview_file = cache_path(self.resume_frames, self.last_page)
        self.playback = mark
        self.resume_request = None
        bucket = (self.last_page,int(position//30))
        if self.capture_bucket != bucket:
            self.capture_bucket = bucket
            thumbnail = progress.get("thumbnail")
            if isinstance(thumbnail, str) and thumbnail.startswith("data:image/jpeg;base64,") and len(thumbnail) < 1500000:
                image = QPixmap()
                try:
                    data = base64.b64decode(thumbnail.partition(",")[2], validate=True)
                except ValueError:
                    data = b""
                if image.loadFromData(data, "JPEG"):
                    self.store_preview(image)
            elif self.direct and self.direct.isVisible():
                self.preview_timer.start(100)
        self.update_resume()
        self.save()

    def capture_resume(self):
        if self.playback.get("key") != self.last_page:
            return
        if self.direct and self.direct.isVisible():
            frame = self.direct.video.videoSink().videoFrame().toImage()
            if not frame.isNull():
                self.store_preview(QPixmap.fromImage(frame))
            return

    def store_preview(self, picture):
        if not picture.isNull():
            thumb = picture.scaled(800,450,Qt.AspectRatioMode.KeepAspectRatio,
                                   Qt.TransformationMode.SmoothTransformation)
            sample = thumb.scaled(24, 16, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation).toImage()
            if all(sample.pixelColor(x, y).value() < 12 for y in range(sample.height()) for x in range(sample.width())):
                return
            temp = self.preview_file.with_suffix(".tmp")
            if thumb.save(str(temp),"JPEG",85):
                temp.replace(self.preview_file)
                self.preview_key = sha256(self.last_page.encode()).hexdigest()
        self.update_resume()
        self.save()

    def page_changed(self, url):
        if url.toString() != self.last_page:
            if getattr(self.notice_box, "recovery_buttons", None):
                self.dismiss_notice()
            if self.player_state is not None:
                self.exit_playback_fullscreen()
            self.current_media_page = None
        if hasattr(self,"address") and self.browser is not None:
            self.address.setText(url.toString())
            self.update_waves_search_action(url)
        if url.scheme() not in ("http", "https") or not url.host() or url.userInfo():
            return
        address = bytes(url.toEncoded()).decode("ascii")
        if address != self.last_page:
            route, filtered = provider_backup.filter_route(address)
            previous_route, previous_filtered = provider_backup.filter_route(self.last_page)
            if filtered:
                if len(self.site_filters) >= 160 and route not in self.site_filters:
                    self.site_filters.pop(next(iter(self.site_filters)))
                self.site_filters[route] = filtered
                entry = QUrl(self.browse_entry)
                if (self.browse_entry and entry.scheme() == url.scheme() and entry.port() == url.port()
                        and entry.host().removeprefix("www.") == url.host().removeprefix("www.")):
                    self.site_filters[self.browse_entry] = filtered
            elif route == previous_route and previous_filtered:
                self.site_filters.pop(route, None)
                if self.site_filters.get(self.browse_entry) == previous_filtered:
                    self.site_filters.pop(self.browse_entry, None)
            self.last_page = address
            self.update_resume()
            self.save()

    def navigate(self,url, recovery=None, bookmark=None, provider_search=None, browse_entry="", history=False,
                 from_list=False):
        if not history:
            self.web_restoring = False
            self.list_playback = from_list
        self.lists_paused_page = None
        self.provider_chain_title = provider_search_title((recovery or {}).get("title"))
        self.provider_chain_key = (recovery or {}).get("key", "")
        self.provider_chain_episode = (recovery or {}).get("episode")
        self.cancel_provider_search()
        self.pending_provider_search = provider_search
        self.browse_entry = browse_entry
        if self.stack.currentWidget() is not getattr(self,"browser_panel",None):
            self.website_origin_lists = self.stack.currentWidget() is self.watchlists
        self.recovery, self.resume_request = recovery, bookmark
        target=QUrl.fromUserInput(url)
        if target.scheme() not in ("https","http") or not target.host():return
        if self.provider_chain_episode and self.provider_chain_title:
            from uuid import uuid4
            self.provider_episode_hint = (target.host().lower().removeprefix("www."),
                provider_backup.search_title(self.provider_chain_title), *self.provider_chain_episode,
                uuid4().hex, monotonic() + 45)
        from .direct_player import DirectPlayer, MEDIA_SUFFIXES
        if target.path().lower().endswith(MEDIA_SUFFIXES):
            self.play_direct(target);return
        if self.direct:self.direct.stop()
        if self.browser is None:self.build_browser()
        self.show();self.raise_();self.stack.setCurrentWidget(self.browser_panel)
        self.pending=target
        self.update_browser_load_button()
        if provider_search:
            delay = max(0, math.ceil((provider_search[3] - monotonic()) * 1000))
            # Let the page report its final result before cleaning up a missing reply.
            QTimer.singleShot(delay + 1000, lambda: self.expire_provider_search(provider_search))
        if self.ready:self.browser.setUrl(target)
        self.browser.setFocus()

    def update_waves_search_action(self, url):
        from urllib.parse import unquote_plus

        query = QUrlQuery(url)
        text = unquote_plus(query.queryItemValue("query", QUrl.ComponentFormattingOption.FullyEncoded)).strip()
        path = url.path().rstrip("/")
        is_waves = url.host().lower().removeprefix("www.") == "1waves.gd"
        is_movie_search = path == "/search"
        has_filters = any(key != "query" for key, _ in query.queryItems())
        show = bool(is_waves and text and (is_movie_search or (path == "/tv/search" and has_filters)))
        self.waves_button.setVisible(show)
        if show:
            self.waves_button.setText("Search TV" if is_movie_search else "Reset search filters")
            self.waves_search_target = provider_backup.waves_search_url("https://1waves.gd/tv/search", text)

    def build_browser(self):
        from PyQt6.QtWebEngineCore import QWebEnginePage,QWebEngineProfile,QWebEngineSettings
        from PyQt6.QtWebEngineWidgets import QWebEngineView
        from .built_in_guard import Guard, ProtectedPage
        self.ready=False;self.pending=None
        panel=QWidget();self.browser_panel=panel;layout=QVBoxLayout(panel);layout.setContentsMargins(0,0,0,0)
        toolbar = QFrame()
        layout.addWidget(toolbar)
        toolbar_layout = QVBoxLayout(toolbar)
        toolbar_layout.setContentsMargins(0, 0, 0, 0)
        toolbar_layout.setSpacing(0)
        row = QHBoxLayout()
        actions = QHBoxLayout()
        toolbar_layout.addLayout(row)
        toolbar_layout.addLayout(actions)
        toolbar.setObjectName("websiteBar")
        row.setContentsMargins(8,5,8,5)
        row.setSpacing(5)
        actions.setContentsMargins(8,0,8,5)
        actions.setSpacing(5)
        toolbar.setStyleSheet(CONTROLS + """
            QFrame#websiteBar {background:#202329;border:0;border-bottom:2px solid #8a8d93;}
            QLineEdit {background:#eaedf3;color:#1d2026;border:2px solid #eaedf3;border-radius:18px;padding:5px 14px;}
            QLineEdit:focus {border-color:#abaeb4;}
            QPushButton#homeAction {background:#45484e;}
        """)
        if sys.platform == "win32":
            # Give the controls their own HWND beside the native playback surface.
            row.parentWidget().setAttribute(Qt.WidgetAttribute.WA_NativeWindow)
            layout.setStretchFactor(row.parentWidget(), 0)
        home = self.home_button(row)
        home.setObjectName("homeAction")
        home.setFixedWidth(44)
        self.prev=self.button(row,"←",self.remote_return)
        self.next=self.button(row,"→",self.go_forward)
        for button, name in ((self.prev,"Back"),(self.next,"Forward")):
            button.setFixedSize(52,44)
            button.setStyleSheet("QPushButton {font: bold 28px 'Segoe UI Symbol'; padding:0;}")
            button.setToolTip(name)
            button.setAccessibleName(name)
        self.prev.setEnabled(True);self.next.setEnabled(False)
        self.reload=self.button(row,"Reload",self.toggle_browser_loading)
        self.address=QLineEdit();self.address.setMinimumWidth(170);self.address.setAccessibleName("Website address");row.addWidget(self.address,1)
        self.address.setProperty("controllerSearch", True)
        self.address.installEventFilter(self)
        self.waves_button = self.button(actions, "Search TV", lambda: self.navigate(self.waves_search_target))
        self.waves_button.hide()
        self.lists_button(actions)
        self.button(actions,"Other ways to watch",self.choose_from_page)
        list_button = self.button(actions,"Add to List ▾",lambda:self.watchlists.menu(list_button))
        actions.addStretch()
        self.address.returnPressed.connect(lambda:self.navigate(self.address.text()))
        self.protection=QLabel(self);self.protection.hide()
        gear = QPushButton()
        gear.clicked.connect(self.open_settings)
        gear.installEventFilter(self)
        gear.setIcon(QIcon(str(self.assets / "icons" / "channelroom-settings.png")))
        gear.setIconSize(QSize(23,23))
        gear.setAccessibleName("Settings")
        gear.setToolTip("Settings")
        gear.setStyleSheet("padding:0;")
        gear.setFixedSize(40, 40)
        self.browser_row = row
        self.window_controls(actions)
        actions.addWidget(gear)
        if sys.platform=="win32":
            from .edge_player import EdgePlayer
            self.loading=False;self.browser_row=row
            self.protection.setText("Starting playback")
            self.browser=EdgePlayer(self);layout.addWidget(self.browser,1);self.stack.addWidget(panel)
            return
        self.browser=QWebEngineView();layout.addWidget(self.browser,1);self.stack.addWidget(panel)
        reuse_profile = hasattr(self, "profile")
        if not reuse_profile:
            self.profile=QWebEngineProfile("Channelroom",self)
            self.guard=Guard(self.assets/"adguard-hosts.txt",self.profile);self.profile.setUrlRequestInterceptor(self.guard)
        self.page=ProtectedPage(self.profile,self.browser);self.page.guard=self.guard;self.browser.setPage(self.page)
        from PyQt6.QtWebEngineCore import QWebEngineScript
        keys = QWebEngineScript()
        keys.setName("Channelroom player keys")
        keys.setInjectionPoint(QWebEngineScript.InjectionPoint.DocumentCreation)
        keys.setRunsOnSubFrames(True)
        keys.setSourceCode((self.assets / "player-keys.js").read_text(encoding="utf-8"))
        self.page.scripts().insert(keys)
        self.page.settings().setAttribute(QWebEngineSettings.WebAttribute.FullScreenSupportEnabled,True)
        self.page.settings().setAttribute(QWebEngineSettings.WebAttribute.PlaybackRequiresUserGesture,False)
        self.page.setBackgroundColor(self.palette().window().color())
        self.page.fullScreenRequested.connect(lambda request:(request.accept(),self.player_fullscreen(request.toggleOn())))
        # QWebEngine rejects new windows by default. Do not forward click-triggered popups.
        self.page.settings().setAttribute(QWebEngineSettings.WebAttribute.JavascriptCanOpenWindows,False)
        watch_timer = QTimer(self.browser)
        watch_timer.timeout.connect(lambda: self.page.runJavaScript(f"window.__channelroomInitialize?.({self.resume_message()}); window.__channelroomProgress || null", QWebEngineScript.ScriptWorldId.ApplicationWorld.value, self.record_progress))
        watch_timer.start(1000)
        def web_source_changed(url):
            self.page_changed(url)
            if not self.loading and not self.web_restoring:
                self.remember_web_page(self.last_page)
        self.browser.urlChanged.connect(web_source_changed)
        self.loading=False;self.browser.loadStarted.connect(lambda:self.progress(True));self.browser.loadFinished.connect(lambda ok:self.progress(False))
        def web_page_finished(ok):
            if ok:
                self.remember_web_page(self.last_page)
                self.fill_provider_search()
            else:
                self.web_restoring = False
        self.browser.loadFinished.connect(web_page_finished)
        manager=self.profile.extensionManager()
        self.guard_timer=QTimer(self);self.guard_timer.setInterval(100)
        self.guard_ticks=0
        def enable_loaded():
            self.guard_ticks+=1
            for extension in manager.extensions():
                if extension.isLoaded() and not extension.isEnabled():
                    manager.setExtensionEnabled(extension,True)
                if extension.isEnabled():
                    self.protection.setText("AdGuard");self.ready=True;break
            if self.ready or self.guard_ticks>=100:
                self.guard_timer.stop()
                if not self.ready:self.protection.setText("AdGuard DNS only")
                self.ready=True
                if self.pending:
                    target,self.pending=self.pending,None
                    self.browser.setUrl(target)
        self.guard_timer.timeout.connect(enable_loaded);self.guard_timer.start()
        if not reuse_profile or not manager.extensions():
            manager.loadExtension(str(self.assets/"adguard"))

    def toolbar_visible(self,row,visible):
        for i in range(row.count()):row.itemAt(i).widget().setVisible(visible)

    def progress(self,loading):
        self.set_browser_loading(loading)
        history=self.browser.history();self.prev.setEnabled(True);self.next.setEnabled(history.canGoForward())
