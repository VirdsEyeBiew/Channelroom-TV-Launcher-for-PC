"""Qt window for Channelroom's native Win32 WebView2 controller."""
import ctypes as ct
from ctypes import wintypes
import json
import tempfile
import uuid
from PyQt6.QtGui import QCursor, QPixmap
from time import monotonic
import os
import sys
from pathlib import Path
from PyQt6.QtCore import QPoint, Qt, QTimer, QUrl
from PyQt6.QtWidgets import QApplication, QWidget, QVBoxLayout, QLabel
from .built_in_guard import Guard, advertising_link


class EdgePlayer(QWidget):
    def __init__(self, room):
        super().__init__(room.browser_panel)
        self.room = room
        self.handle = ct.c_void_p()
        self.disposed = False
        self.vivarium_session = False
        self.provider_pages = []
        self.native_back = False
        self.snap_sample = None
        self.link_intent = None
        self.password_saving = None
        self.working_cursor = None
        self.setAttribute(Qt.WidgetAttribute.WA_NativeWindow)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.label = QLabel("Starting Microsoft Edge WebView2…", self)
        self.label.setWordWrap(True)
        QVBoxLayout(self).addWidget(self.label)
        self.guard = Guard(room.assets/"adguard-hosts.txt", self)
        self.hit_check = QTimer(self)
        self.hit_check.setInterval(2500)
        self.hit_check.timeout.connect(self.record_toolbar_hits)
        self.last_hits = None
        self.client_size = None
        self.bounds_timer = QTimer(self)
        self.bounds_timer.setInterval(250)
        self.bounds_timer.timeout.connect(self.check_bounds)
        QTimer.singleShot(0, self.initialize)

    def record_toolbar_hits(self):
        if not self.isVisible() or self.disposed:
            return
        user = ct.windll.user32
        user.WindowFromPoint.argtypes = [wintypes.POINT]
        user.WindowFromPoint.restype = wintypes.HWND
        user.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ct.c_int]
        user.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ct.POINTER(wintypes.DWORD)]
        user.ClientToScreen.argtypes = [wintypes.HWND, ct.POINTER(wintypes.POINT)]
        toolbar = self.room.browser_row.parentWidget()
        handle = int(toolbar.winId())
        results = []
        for label, control in (("Library", self.room.browser_row.itemAt(0).widget()),
                               ("Address", self.room.address)):
            center = control.mapTo(toolbar, control.rect().center())
            scale = toolbar.devicePixelRatioF()
            point = wintypes.POINT(round(center.x()*scale), round(center.y()*scale))
            if not user.ClientToScreen(handle, ct.byref(point)):
                continue
            hit = user.WindowFromPoint(point)
            name = ct.create_unicode_buffer(256)
            pid = wintypes.DWORD()
            user.GetClassNameW(hit, name, len(name))
            user.GetWindowThreadProcessId(hit, ct.byref(pid))
            widget = QWidget.find(hit) if hit and pid.value == os.getpid() else None
            chain = []
            while widget is not None:
                geometry = widget.geometry()
                chain.append((type(widget).__name__, widget.objectName(),
                              geometry.getRect()))
                widget = widget.parentWidget()
            results.append((label, name.value, pid.value, hit == handle, chain))
        if results != self.last_hits:
            print("Toolbar hit targets (control, class, PID, toolbar match, Qt ancestry); app PID", os.getpid(),
                  results, flush=True)
            self.last_hits = results

    def initialize(self):
        if self.disposed:
            return
        try:
            directory = Path(sys.executable).parent / "webview2"
            self.loader = ct.WinDLL(str(directory/"WebView2Loader.dll"))
            self.dll = ct.WinDLL(str(directory/"ChannelroomWebView.dll"))
            pointer, string, integer = ct.c_void_p, ct.c_wchar_p, ct.c_int
            notify = ct.WINFUNCTYPE(integer, string, string, ct.c_long)
            self.callback = notify(self.event_received)
            self.dll.cr_create.argtypes = [pointer,pointer,string,string,integer,notify,ct.POINTER(pointer)]
            self.dll.cr_create.restype = ct.c_long
            self.dll.cr_view.argtypes = [pointer,integer]
            self.dll.cr_command.argtypes = [pointer,integer,string]
            self.dll.cr_close.argtypes = [pointer]
            for method in (self.dll.cr_view,self.dll.cr_command,self.dll.cr_close):
                method.restype = None
            profile = Path(os.environ["LOCALAPPDATA"])/"Channelroom"/"EdgeProfile"
            result = self.dll.cr_create(int(self.winId()),
                ct.cast(self.loader.CreateCoreWebView2EnvironmentWithOptions,pointer),
                str(profile),str(self.room.assets/"adguard"),
                (self.room.data/"software-browser").exists(),self.callback,ct.byref(self.handle))
            if result < 0:
                self.failed(f"WebView2 initialization (0x{result & 0xffffffff:08X})")
        except (OSError, AttributeError) as exc:
            self.failed(str(exc))

    def failed(self,reason):
        from .diagnostics import recent_errors
        recent_errors.note("WebView2 initialization failed")
        if self.handle:
            self.dll.cr_view(self.handle,False)
        self.label.setText("Playback could not start.\n"+reason)
        self.label.show()
        self.room.protection.setText("Playback unavailable")

    def event_received(self,event,text,value):
        if self.disposed:
            return 1
        if event == "starting":
            url = QUrl(text)
            if url.scheme() not in ("http","https") or advertising_link(url) or self.guard.blocked(url.host()):
                return 1
            if self.vivarium_session and not self.is_vivarium(url):
                return 1
            self.snap_sample = None
            self.link_intent = None
            self.room.set_browser_loading(True)
        elif event == "open-link":
            # The page's trusted anchor event can arrive just after the WebView callback.
            QTimer.singleShot(90, lambda: self.open_user_link(text))
        elif event == "preview":
            if (text, self.room.last_page) == self.preview_request:
                self.room.store_preview(QPixmap(text))
        elif event == "ready":
            self.room.ready = True
            self.apply_password_preference()
            self.hit_check.start()
            self.label.hide()
            self.room.protection.setText("AdGuard")
            self.sync_view()
            QTimer.singleShot(0,self.start_pending)
        elif event == "error":
            self.failed(f"{text} (0x{value & 0xffffffff:08X})")
        elif event == "password-saving":
            self.password_saving = None if value < 0 else bool(value)
        elif event == "source":
            url = QUrl(text)
            if self.is_vivarium(url):
                self.vivarium_session = True
                if not self.provider_pages or self.provider_pages[-1] != text:
                    self.provider_pages.append(text)
                self.room.prev.setEnabled(True)
            self.room.page_changed(url)
            if not value and not self.room.web_restoring:
                self.room.remember_web_page(self.room.last_page)
        elif event == "history":
            self.native_back = bool(value & 1)
            self.room.prev.setEnabled(True)
            self.room.update_web_history_controls()
        elif event == "complete":
            if not value:
                self.room.remember_web_page(self.room.last_page)
                QTimer.singleShot(0, self.send_resume_settings)
                QTimer.singleShot(0,self.room.fill_provider_search)
            if value:
                self.room.web_restoring = False
            if value == 1 and text:
                from .diagnostics import recent_errors
                recent_errors.note("Website navigation failed")
                QTimer.singleShot(0,lambda:self.room.provider_failed(text) if not self.disposed else None)
            self.room.set_browser_loading(False)
        elif event == "escape":
            if self.room.launcher.settings_menu.is_open:
                QTimer.singleShot(0, self.room.launcher.settings_menu.close_menu)
                return 1
            if self.room.playback_active():
                QTimer.singleShot(0,self.room.playback_back)
                return 1
        elif event == "shortcut":
            QTimer.singleShot(0,self.room.address_focus if value == 76 else self.room.home)
        elif event == "fullscreen":
            self.room.player_fullscreen(bool(value))
            QTimer.singleShot(0, self.restore_player_focus)
        elif event == "media":
            try:
                message=json.loads(text)
                if isinstance(message,dict) and "providerRequest" in message:
                    self.room.provider_title_ready(message["providerRequest"],message.get("page"))
                elif isinstance(message, dict) and "channelroomProviderSearch" in message:
                    self.room.provider_search_finished(message["channelroomProviderSearch"], message.get("state"), message.get("point"))
                elif isinstance(message, dict) and "channelroomEpisodeMatch" in message:
                    self.room.offer_provider_episode(message["channelroomEpisodeMatch"], message.get("page"), message.get("link"))
                elif isinstance(message,dict) and "channelroomList" in message:
                    self.room.watchlists.metadata(message["channelroomList"])
                elif isinstance(message, dict) and "channelroomInitialize" in message:
                    if message["channelroomInitialize"] == self.room.last_page:
                        self.command(8,self.room.resume_message())
                    self.refresh_pointer_style()
                elif isinstance(message, dict) and message.get("channelroomPointerReady") is True:
                    self.refresh_pointer_style()
                elif isinstance(message, dict) and message.get("channelroomPhysicalTyping") is True:
                    if self.isVisible() and not QApplication.activeModalWidget():
                        self.room.physical_typing()
                elif isinstance(message, dict) and message.get("channelroomPageClick") is True:
                    menu = self.room.launcher.settings_menu
                    if (menu.is_open and self.isVisible() and not QApplication.activeModalWidget()
                            and self.rect().contains(self.mapFromGlobal(QCursor.pos()))):
                        QTimer.singleShot(0, menu.close_menu)
                elif isinstance(message, dict) and isinstance(message.get("channelroomLinkIntent"), str):
                    self.link_intent = (QUrl(message["channelroomLinkIntent"]), monotonic())
                elif isinstance(message, dict) and "channelroomWebSnap" in message:
                    self.save_snap_sample(message["channelroomWebSnap"])
                elif isinstance(message, dict) and "channelroomProgress" in message:
                    self.room.record_progress(message["channelroomProgress"])
                elif isinstance(message, dict) and message.get("channelroomCaptionsUnavailable") == self.room.last_page:
                    if self.isVisible():
                        self.room.caption_recovery()
                elif isinstance(message, dict) and message.get("channelroomCaptionsManual") == self.room.last_page:
                    if self.isVisible():
                        self.room.caption_recovery(menu_open=True)
                elif isinstance(message, dict) and message.get("channelroomCaptionsMenuUnavailable") == self.room.last_page:
                    if self.isVisible():
                        self.room.notice("Use the player’s CC control to open subtitles.", top=True, timeout=4200)
                elif isinstance(message, dict) and message.get("channelroomSearchField") is True:
                    if self.room.provider_search_running():
                        return 0
                    self.room.remember_web_search(message.get("searchAddress"), message.get("searchQuery"))
                    if self.isVisible() and not self.room.launcher.settings_menu.is_open:
                        if not QApplication.activeModalWidget():
                            self.room.launcher.joystick_manager.open_keyboard(self.room, self, preserve_focus=True)
                            self.update_keyboard_prefix(message.get("prefix"))
                elif isinstance(message, dict) and "channelroomKeyboardPrefix" in message:
                    if not self.room.pending_provider_search:
                        self.room.remember_web_search(message.get("searchAddress"), message.get("searchQuery"))
                    self.update_keyboard_prefix(message["channelroomKeyboardPrefix"])
                elif isinstance(message, dict) and message.get("channelroomPlaybackVisible") is True:
                    if self.isVisible():
                        self.room.current_media_page = self.room.last_page
                        self.sync_view()
                elif isinstance(message, dict) and message.get("channelroomExpandPlayer") is True:
                    if self.isVisible() and not QApplication.activeModalWidget():
                        QTimer.singleShot(0, self.expand_player)
                elif isinstance(message, dict) and message.get("channelroomExitPlayer") is True:
                    QTimer.singleShot(0, self.room.exit_playback_fullscreen)
            except ValueError:
                pass
        return 0

    def expand_player(self):
        if not self.disposed and self.isVisible() and monotonic() >= self.room.player_expand_blocked_until:
            self.room.player_fullscreen(True)
            self.restore_player_focus()

    def refresh_pointer_style(self):
        if self.isVisible():
            self.room.sync_browser_cursor(self.room.launcher.joystick_manager.hidden_pointer_at is not None)

    def send_resume_settings(self):
        if not self.disposed and self.isVisible():
            self.command(8, self.room.resume_message())

    def show_working_cursor(self):
        if (not self.isVisible() or not self.rect().contains(self.mapFromGlobal(QCursor.pos()))
                or self.room.launcher.joystick_manager.hidden_pointer_at is not None):
            return
        user = ct.windll.user32
        user.GetForegroundWindow.restype = wintypes.HWND
        user.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
        user.GetAncestor.restype = wintypes.HWND
        foreground = user.GetForegroundWindow()
        if not foreground or user.GetAncestor(foreground, 3) != int(self.room.launcher.winId()):
            return
        point = wintypes.POINT()
        if not user.GetCursorPos(ct.byref(point)):
            return
        user.WindowFromPoint.argtypes = [wintypes.POINT]
        user.WindowFromPoint.restype = wintypes.HWND
        user.IsChild.argtypes = [wintypes.HWND, wintypes.HWND]
        hit = user.WindowFromPoint(point)
        parent = int(self.winId())
        if hit != parent and not user.IsChild(parent, hit):
            return
        if self.working_cursor is None:
            user.LoadCursorFromFileW.argtypes = [wintypes.LPCWSTR]
            user.LoadCursorFromFileW.restype = wintypes.HANDLE
            self.working_cursor = user.LoadCursorFromFileW(str(self.room.assets / "cursors" / "azure-working.ani")) or 0
        if self.working_cursor:
            user.SetCursor.argtypes = [wintypes.HANDLE]
            user.SetCursor.restype = wintypes.HANDLE
            user.SetCursor(self.working_cursor)

    def release_working_cursor(self):
        if not self.working_cursor:
            return
        user = ct.windll.user32
        user.GetCursor.restype = wintypes.HANDLE
        if (QApplication.applicationState() == Qt.ApplicationState.ApplicationActive
                and user.GetCursor() == self.working_cursor):
            user.LoadCursorW.argtypes = [wintypes.HINSTANCE, ct.c_void_p]
            user.LoadCursorW.restype = wintypes.HANDLE
            user.SetCursor(user.LoadCursorW(None, 32512))

    def open_user_link(self, address):
        if self.disposed or not self.isVisible() or not self.link_intent:
            return
        intended, when = self.link_intent
        url = QUrl(address)
        if (monotonic() - when <= 0.9 and url == intended and url.scheme() in ("http", "https")
                and url.host() and not url.userInfo() and not advertising_link(url)
                and not self.guard.blocked(url.host()) and (not self.vivarium_session or self.is_vivarium(url))):
            self.link_intent = None
            self.room.navigate(address, from_list=self.room.list_playback)

    def save_snap_sample(self, sample):
        manager = self.room.launcher.joystick_manager
        if not self.isVisible() or manager.input_device != "pad" or not self.room.launcher.config_data.get("gamepad_cursor_snap", False):
            return
        self.snap_sample = None
        if not isinstance(sample, list) or len(sample) != 3:
            return
        x, y, scale = sample
        if not (all(type(v) in (int, float) for v in sample) and abs(x) <= 48 and abs(y) <= 48 and 0.5 <= scale <= 5):
            return
        point = QCursor.pos()
        if self.rect().contains(self.mapFromGlobal(point)):
            ratio = scale / self.devicePixelRatioF()
            self.snap_sample = (point, point + QPoint(round(x * ratio), round(y * ratio)), monotonic())

    def snap_target(self, point, radius):
        if self.snap_sample:
            origin, target, timestamp = self.snap_sample
            delta = target - point
            if (monotonic() - timestamp <= .23 and (origin - point).manhattanLength() <= 10
                    and delta.x() ** 2 + delta.y() ** 2 <= min(radius, 42) ** 2
                    and self.rect().contains(self.mapFromGlobal(target))):
                return target
        return None

    def update_keyboard_prefix(self, prefix):
        panel = self.room.launcher.joystick_manager.keyboard_panel
        if panel and panel.isVisible() and panel.target is self:
            panel.native_prefix = prefix[-80:] if isinstance(prefix, str) else None
            panel.refresh_suggestions()

    def start_pending(self):
        if not self.disposed and self.room.pending:
            self.setUrl(self.room.pending)

    def controller_key(self, key):
        codes = {Qt.Key.Key_PageUp:0x21, Qt.Key.Key_PageDown:0x22, Qt.Key.Key_Left: 0x25, Qt.Key.Key_Up: 0x26, Qt.Key.Key_Right: 0x27,
                 Qt.Key.Key_Down: 0x28, Qt.Key.Key_Space: 0x20, Qt.Key.Key_Escape: 0x1b,
                 Qt.Key.Key_Minus: 0xBD, Qt.Key.Key_Equal: 0xBB}
        user = ct.windll.user32
        user.GetFocus.restype = wintypes.HWND
        user.IsChild.argtypes = [wintypes.HWND, wintypes.HWND]
        user.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
        focus = user.GetFocus()
        if not focus or not user.IsChild(int(self.winId()), focus):
            if not self.hasFocus():
                return False
            self.command(6)
            focus = user.GetFocus()
            if not focus or not user.IsChild(int(self.winId()), focus):
                return False
        code = codes.get(key, int(key))
        if not 0 < code < 256:
            return False
        scan = user.MapVirtualKeyW(code, 0) << 16
        if 0x25 <= code <= 0x28:
            scan |= 1 << 24
        user.PostMessageW(focus, 0x100, code, scan | 1)
        user.PostMessageW(focus, 0x101, code, scan | 0xc0000001)
        return True

    def capture_resume(self):
        path = str(Path(tempfile.gettempdir()) / ("channelroom-" + uuid.uuid4().hex + ".jpg"))
        self.preview_request = (path, self.room.last_page)
        self.command(7, path)

    def restore_player_focus(self):
        if self.isVisible() and not self.room.launcher.settings_menu.is_open and not self.disposed:
            self.setFocus()
            self.command(6)

    def check_bounds(self):
        if self.disposed or not self.isVisible() or not self.handle or not self.room.ready:
            return
        rect = wintypes.RECT()
        if ct.windll.user32.GetClientRect(wintypes.HWND(int(self.winId())), ct.byref(rect)):
            size = (rect.right, rect.bottom)
            if size != self.client_size:
                self.sync_view()
                self.client_size = size

    def sync_view(self):
        if self.handle:
            self.dll.cr_view(self.handle,self.isVisible() and self.room.ready)

    def resizeEvent(self,event):
        super().resizeEvent(event)
        self.sync_view()

    def showEvent(self,event):
        super().showEvent(event)
        self.client_size = None
        self.bounds_timer.start()
        self.sync_view()

    def hideEvent(self,event):
        self.release_working_cursor()
        self.command(9, "window.channelroomCloseFloatingVideo?.()")
        self.bounds_timer.stop()
        if self.handle:
            self.dll.cr_view(self.handle,False)
        super().hideEvent(event)

    def command(self,number,url=None):
        if self.handle:
            self.dll.cr_command(self.handle,number,url)

    def apply_password_preference(self):
        self.command(12, "on" if self.room.launcher.config_data.get("save_website_passwords", False) else "off")

    @staticmethod
    def is_vivarium(url):
        host = url.host().lower().rstrip(".")
        return host == "vivarium.st" or host.endswith(".vivarium.st")

    def setUrl(self, url):
        # A launcher action or typed address explicitly selects a destination.
        protected = self.is_vivarium(url)
        if protected != self.vivarium_session:
            self.provider_pages.clear()
        self.vivarium_session = protected
        self.command(0, url.toString())
        self.restore_player_focus()
    def stop(self):
        self.command(1)
    def back(self):
        if self.vivarium_session and len(self.provider_pages) == 1 and QUrl(self.provider_pages[0]).path().strip("/") == "":
            self.room.home()
        elif self.vivarium_session and len(self.provider_pages) > 1:
            self.provider_pages.pop()
            if self.native_back:
                self.command(2)
            else:
                self.command(0, self.provider_pages[-1])
        elif self.vivarium_session and not self.native_back:
            if self.provider_pages and QUrl(self.provider_pages[-1]).path().strip("/"):
                self.command(0, "https://vivarium.st/")
                self.provider_pages.clear()
            else:
                self.room.home()
        else:
            self.command(2)
    def forward(self):self.command(3)
    def reload(self):self.command(4)

    def dispose(self):
        self.release_working_cursor()
        if self.working_cursor:
            ct.windll.user32.DestroyCursor.argtypes = [wintypes.HANDLE]
            ct.windll.user32.DestroyCursor(self.working_cursor)
            self.working_cursor = 0
        self.bounds_timer.stop()
        self.hit_check.stop()
        self.disposed=True
        if self.handle:
            self.dll.cr_close(self.handle)
            self.handle=ct.c_void_p()
