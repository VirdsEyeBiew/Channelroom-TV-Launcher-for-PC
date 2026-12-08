"""
Modulo per la gestione completa del joystick
Gestisce inizializzazione, polling, mappatura pulsanti e notifiche
"""

from PyQt6.QtCore import QTimer, Qt, QCoreApplication
from PyQt6.QtGui import QKeyEvent
from time import monotonic
from PyQt6.QtCore import QPoint
import ctypes
from math import hypot
from PyQt6.QtGui import QCursor
import os
import sys
from PyQt6.QtWidgets import QApplication, QAbstractScrollArea, QAbstractItemView, QComboBox, QFileDialog, QMenu, QAbstractSlider, QPushButton
os.environ.setdefault("SDL_JOYSTICK_ALLOW_BACKGROUND_EVENTS", "1")
from pygame._sdl2 import controller as sdl_controller

DESKTOP_SHELL_CLASSES = ("CabinetWClass", "ExploreWClass", "Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd")


def stick_axes(pad, mapped, first_axis):
    axes = (first_axis, first_axis + 1)
    if mapped:
        return tuple(mapped.get_axis(axis) / 32768 for axis in axes)
    if pad is None:
        return 0.0, 0.0
    return tuple(pad.get_axis(axis) if axis < pad.get_numaxes() else 0.0 for axis in axes)


def adjusted_stick(x, y, percent):
    magnitude = hypot(x, y)
    deadzone = percent / 100
    if magnitude <= deadzone:
        return 0.0, 0.0
    scale = (min(1.0, magnitude) - deadzone) / ((1 - deadzone) * magnitude)
    return x * scale, y * scale

def preferred_pad(active_id=None):
    sdl_controller.init()
    choices = []
    for index in range(pygame.joystick.get_count()):
        pad = pygame.joystick.Joystick(index)
        name = pad.get_name().casefold()
        if "keychron" in name or "keyboard" in name:
            continue
        rank = (any(part in name for part in ("flydigi", "vader", "apex")), sdl_controller.is_controller(index))
        choices.append((rank, index, pad))
    for choice in choices:
        if choice[2].get_instance_id() == active_id:
            return choice
    return max(choices, key=lambda entry: entry[0]) if choices else None

try:
    import pygame
    JOYSTICK_AVAILABLE = True
except ImportError:
    JOYSTICK_AVAILABLE = False
    print("Warning: pygame not installed. Joystick support disabled.")


class JoystickManager:
    """Gestisce tutte le funzionalità del joystick"""
    
    def __init__(self, parent, scaling):
        self.parent = parent
        self.scaling = scaling
        self.hidden_pointer_at = None
        self.input_device = "keyboard"
        self.stick_moving = False
        self.snap_motion = None
        self.active_id = None
        self.connected_pads = []
        from .controller_layout import PadLayout
        self.layout = PadLayout(parent.key_mapper.config_file.with_name("controller-layout.json"))
        self.keyboard_panel = None
        self.a_pressed_at = None
        self.a_hold_fired = False
        self.menu_pressed_at = None
        self.menu_hold_fired = False
        self.controller_guide = None
        self.recovery_since = None
        self.recovered = False
        self.pointer_mode = False
        self.mapped_pad = None
        self.held = set()
        self.repeat_at = {}
        self.vertical_hold = None
        self.joystick = None
        self.joystick_timer = None
        self.joystick_detection_timer = None
        self.joystick_notification = None
        
        # Configurazione deadzone e cooldown
        self.axis_deadzone = 0.2
        self.button_cooldown = {}
        self.axis_cooldown = 0
        self._category_selector_enabled = False
        self._category_open_last_y = (False, 0, False)
        self._category_selector_last_x = (False, False, 0, False, False)
        self._category_selector_last_y = (False, 0, False)
        self._category_selector_last_b = False
        # Stati degli assi per rilevare cambiamenti
        self.last_axis_state = {'x': 0, 'y': 0}
        self.last_hat = (0, 0)
        
        # Stati per i vari menu (evita ripetizioni)
        self._menu_last_state = (False, False, 0, False, False)
        self._reorder_last_x = (False, False, 0, False, False)
        self._exit_dialog_last_x = (False, False, 0, False, False)
        self._search_last_state = (False, False, 0, False, False)
        self._category_dialog_last_state = (False, False, 0, False, False)
        self._bottom_menu_last_x = (False, False, 0, False, False)
        self._bottom_menu_last_y = (False, 0, False)
        self._carousel_last_x = (False, False, 0, False, False)
        self._carousel_last_y = (False, False, 0, False, False)
        self._pc_last_state = (False, False, 0, False, False)
        self._pc_last_x     = (False, False, 0, False, False)
        
        if JOYSTICK_AVAILABLE:
            pygame.init()
            self.init_joystick()
            self.start_detection_timer()

    def register_category_support(self, launcher):
        """Registra il category selector per il supporto joystick"""
        self._category_selector_enabled = True
        

    def init_joystick(self):
        self.detect_joystick()

    def start_detection_timer(self):
        self.joystick_detection_timer = QTimer(self.parent)
        self.joystick_detection_timer.timeout.connect(self.detect_joystick)
        self.joystick_detection_timer.start(1500)

    def detect_joystick(self):
        try:
            pygame.joystick.init()
            pygame.event.pump()
            self.connected_pads = [pygame.joystick.Joystick(i) for i in range(pygame.joystick.get_count())]
            choice = preferred_pad(self.active_id)
            if choice is None:
                if self.joystick:
                    self._handle_disconnection()
                return
            (_, mapped), index, pad = choice
            if self.joystick and self.joystick.get_instance_id() == pad.get_instance_id():
                return
            self.reset_pad()
            self.joystick = pad
            QTimer.singleShot(0, lambda name=pad.get_name(): self.notify_connected(name))
            if mapped:
                self.mapped_pad = sdl_controller.Controller(index)
            print(f"Channelroom controller: {pad.get_name()} (SDL mapped: {bool(mapped)})", flush=True)
            if getattr(self.parent, "volume_manager", None):
                self.parent.volume_manager.set_joystick(pad)
            if self.joystick_timer is None:
                self.joystick_timer = QTimer(self.parent)
                self.joystick_timer.timeout.connect(self.poll_joystick)
            self.joystick_timer.start(12)
        except pygame.error as error:
            print(f"Controller detection: {error}")
            self.reset_pad()

    def notify_connected(self, name):
        from .joystick_notification import show_joystick_connected
        if self.joystick and self.joystick.get_name() == name:
            self.joystick_notification = show_joystick_connected(self.parent, name, self.scaling)

    def hide_pointer(self):
        if self.hidden_pointer_at is None:
            QApplication.setOverrideCursor(Qt.CursorShape.BlankCursor)
            self.hidden_pointer_at = QCursor.pos()
            self.parent.room.sync_browser_cursor(True)

    def reveal_pointer(self):
        if getattr(self, "hidden_pointer_at", None) is not None:
            QApplication.restoreOverrideCursor()
            self.hidden_pointer_at = None
            self.parent.room.sync_browser_cursor(False)

    def release_slider(self):
        from PyQt6 import sip
        slider = getattr(self, "drag_slider", None)
        self.drag_slider = None
        if slider is not None and not sip.isdeleted(slider):
            slider.setSliderDown(False)

    def reset_pad(self):
        self.release_desktop_pointer()
        self.release_keyboard_backspace()
        self.release_library_grab(getattr(self.parent, "room", None))
        self.window_drag = None
        self.release_slider()
        self.reveal_pointer()
        self.stick_moving = False
        self.snap_motion = None
        if self.mapped_pad:
            self.mapped_pad.quit()
        self.mapped_pad = None
        self.joystick = None
        self.a_pressed_at = None
        self.menu_pressed_at = None
        self.menu_hold_fired = False
        self.recovery_since = None
        self.recovered = False
        self.held.clear()
        self.repeat_at.clear()

    def release_desktop_pointer(self):
        if getattr(self,"desktop_pressed",False):
            ctypes.windll.user32.mouse_event(4,0,0,0,0)
        self.desktop_pressed = False
        self.desktop_started = None

    def release_keyboard_backspace(self):
        panel = getattr(self, "keyboard_panel", None)
        if panel and panel.isVisible():
            panel.hold_backspace("select", False)
            panel.hold_backspace("shortcut", False)

    def release_library_grab(self, room):
        if getattr(self, "library_drag", False):
            self.library_drag = False
            room.library_grab.finish_drag(QCursor.pos().y())

    def highlighted_center(self, room):
        panel = self.keyboard_panel
        if panel and panel.isVisible():
            target = panel.rows[panel.row][panel.column]
        else:
            popup = QApplication.activePopupWidget()
            target = QApplication.focusWidget()
            if popup and isinstance(popup,QMenu) and popup.activeAction():
                return popup.mapToGlobal(popup.actionGeometry(popup.activeAction()).center())
            if popup and not isinstance(target,QAbstractItemView):
                target = popup.findChild(QAbstractItemView) or target
            menu = self.parent.settings_menu
            if not popup and not QApplication.activeModalWidget() and menu.is_open and menu.menu_items:
                target = menu.menu_items[menu.current_index]
                if isinstance(target, QAbstractSlider):
                    return None
                return target.mapToGlobal(target.rect().center())
            if not target and room.stack.currentWidget() is room.library_page:
                target = room.active
        if isinstance(target, QAbstractSlider) or not target or not target.isVisible() or not target.isEnabled():
            return None
        if isinstance(target,QAbstractItemView):
            rect = target.visualRect(target.currentIndex()).intersected(target.viewport().rect())
            if not rect.isEmpty():
                return target.viewport().mapToGlobal(rect.center())
            return None
        if target.focusPolicy() != Qt.FocusPolicy.NoFocus or panel and panel.isVisible():
            return target.mapToGlobal(target.rect().center())
        return None

    def nearest_control(self, room, point):
        from PyQt6.QtWidgets import QAbstractButton, QLineEdit, QSlider, QWidget
        panel = self.keyboard_panel
        scope = QApplication.activePopupWidget()
        if scope is None and panel and panel.isVisible() and panel.rect().contains(panel.mapFromGlobal(point)):
            scope = panel
        scope = scope or QApplication.activeModalWidget()
        if scope is None:
            if panel and panel.isVisible():
                scope = panel
            elif self.parent.settings_menu.is_open:
                scope = self.parent.settings_menu
            else:
                scope = room
        browser = getattr(room, "browser", None)
        if scope is room and browser and browser.isVisible() and browser.rect().contains(browser.mapFromGlobal(point)):
            return browser.snap_target(point, room.tuning["control_snap_radius_pixels"]) if hasattr(browser, "snap_target") else None
        hit = QApplication.widgetAt(point)
        while hit is not None:
            if isinstance(hit, QAbstractSlider):
                return None
            hit = hit.parentWidget()
        if not scope.rect().contains(scope.mapFromGlobal(point)):
            return None
        if scope.property("providerChooser"):
            view = scope.findChild(QAbstractItemView, "providerOptions")
            if view and view.isVisible():
                viewport = view.viewport()
                local = viewport.mapFromGlobal(point)
                index = view.indexAt(local)
                if index.isValid():
                    return viewport.mapToGlobal(QPoint(local.x(), view.visualRect(index).center().y()))
        best = None
        best_distance = None

        def consider(widget, rect):
            nonlocal best, best_distance
            local = widget.mapFromGlobal(point)
            dx = max(rect.left()-local.x(),local.x()-rect.right(),0)
            dy = max(rect.top()-local.y(),local.y()-rect.bottom(),0)
            if dx*dx+dy*dy > 30**2:
                return
            center = widget.mapToGlobal(rect.center())
            hit = QApplication.widgetAt(center)
            if not hit or (hit is not widget and not widget.isAncestorOf(hit)):
                return
            offset = center-point
            if offset.x()**2 + offset.y()**2 > room.tuning["control_snap_radius_pixels"]**2:
                return
            score = (dx*dx+dy*dy, offset.x()**2+offset.y()**2)
            if best_distance is None or score < best_distance:
                best, best_distance = center, score

        for widget in scope.findChildren(QWidget):
            if isinstance(widget,(QAbstractButton,QLineEdit,QComboBox)) and widget.isEnabled() and widget.isVisible():
                consider(widget,widget.rect())
        views = scope.findChildren(QAbstractItemView)
        if isinstance(scope,QAbstractItemView):
            views.append(scope)
        for view in views:
            if not view.isEnabled() or not view.isVisible():
                continue
            viewport = view.viewport()
            local = viewport.mapFromGlobal(point)
            if not viewport.rect().adjusted(-30,-30,30,30).contains(local):
                continue
            for dx in (-30,0,30):
                for dy in (-30,0,30):
                    index = view.indexAt(local + QPoint(dx,dy))
                    if index.isValid() and index.flags() & Qt.ItemFlag.ItemIsEnabled:
                        rect = view.visualRect(index)
                        if view in (getattr(room,"grid",None), getattr(room,"shelf",None)) and rect.contains(local):
                            from .grid_card import GridCard
                            star = GridCard.star_rect(rect)
                            delta = star.center() - local
                            if delta.x()**2 + delta.y()**2 <= room.tuning["star_snap_radius_pixels"]**2:
                                consider(viewport,star)
                                if best == viewport.mapToGlobal(star.center()):
                                    return best
                        consider(viewport,rect)
        return best

    def settle_cursor(self, room, enabled):
        point = QCursor.pos()
        if not enabled:
            self.last_snap_target = None
            self.snap_motion = None
        elif self.stick_moving:
            target = self.nearest_control(room,point)
            if target is not None and target != point and target != getattr(self,"last_snap_target",None):
                self.last_snap_target = target
                self.snap_motion = (point,target,monotonic(),point)
        self.stick_moving = False
        if self.snap_motion is None:
            return
        origin,target,start,last = self.snap_motion
        if point != last:
            self.snap_motion = None
            return
        t = min(1,(monotonic()-start)*1000/getattr(room,"snap_ms",80))
        next_point = origin + (target-origin)*(t*t*(3-2*t))
        QCursor.setPos(next_point)
        self.snap_motion = None if t >= 1 else (origin,target,start,next_point)

    def pointer_delta(self, x, y, speed):
        remaining = getattr(self, "pointer_remainder", (0.0, 0.0))
        velocity = (x * abs(x) * speed, y * abs(y) * speed)
        offsets = tuple(value + (rest if value * rest > 0 else 0) for value, rest in zip(velocity, remaining))
        pixels = tuple(int(value) for value in offsets)
        self.pointer_remainder = tuple(value - pixel for value, pixel in zip(offsets, pixels))
        return QPoint(*pixels)

    def desktop_input(self, room, pad, mapped, button, x, y):
        """Route Windows pointer gestures to the shell while Channelroom is running."""
        user = ctypes.windll.user32
        from ctypes import wintypes
        self.reveal_pointer()
        rx, ry = stick_axes(pad, mapped, 0)
        rx, ry = adjusted_stick(rx, ry, self.layout.left_deadzone)
        speed = room.tuning["pointer_step_pixels"] * self.layout.speed / 100
        move = self.pointer_delta(rx, ry, speed)
        if not move.isNull():
            QCursor.setPos(QCursor.pos() + move)
        point = wintypes.POINT()
        user.GetCursorPos(ctypes.byref(point))
        user.WindowFromPoint.argtypes = [wintypes.POINT]
        user.WindowFromPoint.restype = wintypes.HWND
        hit = user.WindowFromPoint(point)
        name = ctypes.create_unicode_buffer(128)
        user.GetClassNameW(wintypes.HWND(user.GetAncestor(hit, 2) if hit else 0), name, len(name))
        if name.value not in DESKTOP_SHELL_CLASSES:
            self.release_desktop_pointer()
            self.desktop_waiting_for_neutral = True
            self.scroll_remainder = (0.0, 0.0)
            return
        if getattr(self, "desktop_waiting_for_neutral", True):
            if button(0):
                return
            self.desktop_waiting_for_neutral = False
        self.scroll_wheel(x, y)
        down = button(0)
        start = getattr(self,"desktop_started",None)
        if down and start is None:
            self.desktop_started = monotonic(), QCursor.pos()
            self.desktop_right = False
        elif down and not self.desktop_right and not getattr(self,"desktop_pressed",False):
            if (QCursor.pos()-start[1]).manhattanLength() >= 4:
                current = QCursor.pos()
                QCursor.setPos(start[1])
                user.mouse_event(2,0,0,0,0)
                QCursor.setPos(current)
                self.desktop_pressed = True
            elif monotonic()-start[0]>=.5:
                user.mouse_event(8,0,0,0,0)
                user.mouse_event(16,0,0,0,0)
                self.desktop_right = True
        elif not down and start is not None:
            if getattr(self,"desktop_pressed",False):
                user.mouse_event(4,0,0,0,0)
            elif not self.desktop_right:
                user.mouse_event(2,0,0,0,0)
                user.mouse_event(4,0,0,0,0)
            self.desktop_started = None
            self.desktop_pressed = False

    def window_frame_at_cursor(self):
        from ctypes import wintypes
        user = ctypes.windll.user32
        point = wintypes.POINT()
        if not user.GetCursorPos(ctypes.byref(point)):
            return None, 0
        user.WindowFromPoint.argtypes = [wintypes.POINT]
        user.WindowFromPoint.restype = wintypes.HWND
        target = user.WindowFromPoint(point)
        focused = QApplication.activeModalWidget() or QApplication.activeWindow()
        widgets = QApplication.topLevelWidgets()
        if focused in widgets:
            widgets.remove(focused)
            widgets.insert(0, focused)
        for widget in widgets:
            if not widget.isVisible() or not widget.windowHandle():
                continue
            hwnd = int(widget.winId())
            # The active window owns input inside its frame. Windows can report
            # a different surface beneath its decorated title bar.
            is_focused_frame = widget is focused and widget.frameGeometry().contains(QCursor.pos())
            if hwnd == target or is_focused_frame:
                # WM_NCHITTEST uses physical screen coordinates, including negative monitor origins.
                user.SendMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
                user.SendMessageW.restype = ctypes.c_ssize_t
                position = (point.x & 0xffff) | ((point.y & 0xffff) << 16)
                hit = user.SendMessageW(hwnd, 0x84, 0, position)
                if hwnd == target or hit == 20:
                    return widget, hit
        return None, 0

    def activate_window_button(self, window, hit):
        if hit == 20:
            window.close()
        elif hit in (3, 8, 9, 21):
            user = ctypes.windll.user32
            user.mouse_event(2, 0, 0, 0, 0)
            user.mouse_event(4, 0, 0, 0, 0)
        else:
            return False
        return True

    def room_controls(self, room):
        pad = self.joystick
        mapped = self.mapped_pad
        button = mapped.get_button if mapped else lambda i: i < pad.get_numbuttons() and pad.get_button(i)
        x, y = stick_axes(pad, mapped, 2)
        left = stick_axes(pad, mapped, 0)
        triggers = stick_axes(pad, mapped, 4)
        hx, hy = pad.get_hat(0) if pad.get_numhats() else (0, 0)
        direction = Qt.Key
        window = QApplication.activeWindow()
        modal = QApplication.activeModalWidget()
        left_zone, right_zone = self.layout.left_deadzone, self.layout.right_deadzone
        if sys.platform == "win32":
            user = ctypes.windll.user32
            from ctypes import wintypes
            user.GetForegroundWindow.restype = wintypes.HWND
            hwnd = user.GetForegroundWindow()
            pid = wintypes.DWORD()
            user.GetWindowThreadProcessId(wintypes.HWND(hwnd), ctypes.byref(pid))
            name = ctypes.create_unicode_buffer(128)
            user.GetClassNameW(wintypes.HWND(hwnd), name, len(name))
            keyboard = name.value == "OSKMainClass"
            if pid.value != os.getpid() and hwnd:
                # Native WebView menus may belong to a child process owned by this window.
                user.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
                user.GetAncestor.restype = wintypes.HWND
                owner = user.GetAncestor(hwnd, 3)
                if owner == int(self.parent.winId()):
                    pid.value = os.getpid()
            if pid.value != os.getpid() and not keyboard:
                self.release_slider()
                self.release_library_grab(room)
                self.window_drag = None
                self.snap_motion = None
                self.stick_moving = False
                self.a_pressed_at = None
                self.a_hold_fired = bool(button(0))
                self.menu_pressed_at = None
                self.menu_hold_fired = bool(button(6))
                self.release_keyboard_backspace()
                self.waiting_for_pad_neutral = True
                if name.value in DESKTOP_SHELL_CLASSES:
                    self.desktop_input(room, pad, mapped, button, *adjusted_stick(x, y, self.layout.right_deadzone))
                    return
                self.release_desktop_pointer()
                self.desktop_waiting_for_neutral = True
                self.pointer_remainder = (0.0, 0.0)
                self.reveal_pointer()
                return
            self.release_desktop_pointer()
            self.desktop_waiting_for_neutral = True
            if modal and modal.property("controllerInputTest"):
                self.test_controller_input(modal, button, left, (x, y), triggers, hx, hy)
                return
            if getattr(self, "waiting_for_pad_neutral", False):
                if (hx or hy or any(button(i) for i in range(15)) or max(triggers) > .5
                        or adjusted_stick(*left, max(left_zone, 12)) != (0, 0)
                        or adjusted_stick(x, y, max(right_zone, 12)) != (0, 0)):
                    return
                self.waiting_for_pad_neutral = False
                self.held.clear()
                self.a_hold_fired = self.menu_hold_fired = False
            # WebView2 owns a native child window, so physical keys there can bypass Qt.
            if room.browser and room.browser.isVisible():
                pressed_keys = {vk for vk in (*range(0x08,0x2f), *range(0x30,0x5b), *range(0x60,0x88), *range(0xba,0xe3))
                                if user.GetAsyncKeyState(vk) & 0x8000}
                if pressed_keys - getattr(self,"previous_web_keys",set()):
                    self.input_device = "keyboard"
                self.previous_web_keys = pressed_keys
            rx, ry = adjusted_stick(*left, left_zone)
            if self.hidden_pointer_at is not None and QCursor.pos() != self.hidden_pointer_at:
                self.reveal_pointer()
                self.pointer_mode = True
            if rx or ry:
                was_hidden = self.hidden_pointer_at is not None
                self.reveal_pointer()
                if getattr(self,"last_snap_target",None) is not None and (QCursor.pos()-self.last_snap_target).manhattanLength() > room.tuning["snap_release_distance_pixels"]:
                    self.last_snap_target = None
                self.snap_motion = None
                self.stick_moving = True
                point = QCursor.pos()
                if not self.pointer_mode and was_hidden and self.parent.rect().contains(self.parent.mapFromGlobal(point)) and not getattr(modal, "numpad", None):
                    center = self.highlighted_center(room)
                    if center is not None:
                        point = center
                self.pointer_mode = True
                step = room.tuning["pointer_step_pixels"] * self.layout.speed / 100
                move = self.pointer_delta(rx, ry, step)
                browser = room.browser
                if (not modal and not keyboard and .12 <= hypot(rx, ry) <= .48 and browser
                        and browser.isVisible() and hasattr(browser, "snap_target")
                        and self.parent.config_data.get("gamepad_cursor_snap", False)):
                    target = browser.snap_target(point, 27)
                    if target is not None:
                        offset = target - point
                        if move.x() * offset.x() + move.y() * offset.y() > 0:
                            move += offset * .12
                destination = point + move
                if not move.isNull() and QApplication.screenAt(destination):
                    room.backdrop_pointer_moved()
                    QCursor.setPos(destination)
            elif self.stick_moving or self.snap_motion is not None:
                self.pointer_remainder = (0.0, 0.0)
                self.settle_cursor(room,self.parent.config_data.get("gamepad_cursor_snap",False) and not keyboard
                                   and QApplication.screenAt(QCursor.pos()) is not None and self.input_device == "pad" and not any(button(i) for i in range(15)))
        else:
            keyboard = False
            if modal and modal.property("controllerInputTest"):
                self.test_controller_input(modal, button, left, (x, y), triggers, hx, hy)
                return
        x, y = adjusted_stick(x, y, right_zone)
        dx = int(button(14) or hx > 0) - int(button(13) or hx < 0)
        dy = int(button(12) or hy < 0) - int(button(11) or hy > 0)
        numpad = getattr(modal, "numpad", None)
        if numpad and numpad.isVisible():
            self.pin_controls(modal, numpad, dx, dy, button(0), button(1))
            return
        self.pin_state = (0, 0, False, False)
        if self._handle_parental_control():
            return
        # Physical SDL Back + Start always works, including during a layout trial.
        if button(4) and button(6):
            self.menu_pressed_at = None
            self.menu_hold_fired = True
            now = pygame.time.get_ticks()
            if self.recovery_since is None:
                self.recovery_since = now
            if not self.recovered and now - self.recovery_since >= 3000:
                self.recovered = True
                self.restore_controller_defaults(room)
            return
        if self.recovery_since is not None and (button(4) or button(6)):
            return
        self.recovery_since = None
        self.recovered = False
        if not keyboard and (x or y):
            self.scroll_stick(room, x, y)
        else:
            self.scroll_remainder = (0.0, 0.0)
            self.scroll_pixel_remainder = 0.0
        arrows = {direction.Key_Left: dx < 0, direction.Key_Right: dx > 0,
                  direction.Key_Up: not dx and dy < 0, direction.Key_Down: not dx and dy > 0}
        from .controller_layout import KEYS, TYPING_SHORTCUTS
        panel_open = self.keyboard_panel and self.keyboard_panel.isVisible()
        dpad = {11: arrows[direction.Key_Up], 12: arrows[direction.Key_Down],
                13: arrows[direction.Key_Left], 14: arrows[direction.Key_Right]}
        navigates = any(pressed and (panel_open or KEYS.get(self.layout.bindings.get(slot)) in arrows)
                        for slot, pressed in dpad.items())
        if navigates:
            if not (modal and modal.property("keepPointerVisible")):
                self.hide_pointer()
            self.snap_motion = None
            self.stick_moving = False
            self.pointer_mode = False
        now = pygame.time.get_ticks()
        menu_tapped = self.menu_gesture(button(6), now, room)
        active = {key for key, down in arrows.items() if down} if panel_open else set()
        down = button(0)
        first_press = down and self.a_pressed_at is None
        if panel_open:
            panel = self.keyboard_panel
            hit = (panel.childAt(panel.mapFromGlobal(QCursor.pos())) if self.pointer_mode
                   else panel.rows[panel.row][panel.column])
            if first_press and hit is panel.backspace_button:
                panel.hold_backspace("select", True)
            panel.hold_backspace("shortcut", bool(button(2)))
            if not down:
                panel.hold_backspace("select", False)
        if panel_open and down:
            gesture_slot = 0 if first_press and "select" not in panel.backspace_holds else None
            self.a_pressed_at = self.a_pressed_at if not first_press else now
            self.a_hold_fired = True
        else:
            gesture_slot = self.a_gesture(down, now)
        if sys.platform == "win32" and self.pointer_mode:
            if first_press and self.layout.bindings.get(0) in ("select","left_click"):
                pos = QCursor.pos()
                win, hit = self.window_frame_at_cursor()
                keyboard_heading = win is not None and win is self.keyboard_panel and (
                    win.moving or win.childAt(win.mapFromGlobal(pos)) is win.heading)
                if win is not None and not win.isMaximized() and not win.isFullScreen() and (hit == 2 or keyboard_heading):
                    self.window_drag = win, pos-win.pos()
            drag = getattr(self,"window_drag",None)
            if drag:
                from PyQt6 import sip
                if down and not sip.isdeleted(drag[0]):
                    drag[0].move(QCursor.pos()-drag[1])
                    self.a_hold_fired = True
                else:
                    self.window_drag = None
                gesture_slot = None
        if not panel_open and sys.platform == "win32" and self.pointer_mode:
            from PyQt6.QtWidgets import QSlider, QStyle, QStyleOptionSlider
            from PyQt6 import sip
            slider = getattr(self, "drag_slider", None)
            if first_press and self.layout.bindings.get(0) in ("select", "left_click"):
                hit = QApplication.widgetAt(QCursor.pos())
                if hit is room.library_grab:
                    self.library_drag = True
                    hit.start_drag(QCursor.pos().y())
                if isinstance(hit, QSlider) and hit.isEnabled():
                    slider = self.drag_slider = hit
                    slider.setSliderDown(True)
            if slider is not None:
                if not sip.isdeleted(slider):
                    if down:
                        option = QStyleOptionSlider()
                        slider.initStyleOption(option)
                        handle = slider.style().subControlRect(QStyle.ComplexControl.CC_Slider, option,
                                                               QStyle.SubControl.SC_SliderHandle, slider)
                        pos = slider.mapFromGlobal(QCursor.pos())
                        horizontal = slider.orientation() == Qt.Orientation.Horizontal
                        length = handle.width() if horizontal else handle.height()
                        span = (slider.width() if horizontal else slider.height()) - length
                        offset = (pos.x() if horizontal else pos.y()) - length // 2
                        slider.setSliderPosition(QStyle.sliderValueFromPosition(slider.minimum(), slider.maximum(),
                                                                                offset, max(1, span), option.upsideDown))
                    else:
                        slider.setSliderDown(False)
                if not down:
                    self.drag_slider = None
                else:
                    self.a_hold_fired = True
                gesture_slot = None
        if getattr(self, "library_drag", False):
            if down:
                room.library_grab.drag_to(QCursor.pos().y())
                self.a_hold_fired = True
            else:
                self.release_library_grab(room)
            gesture_slot = None
        bindings = self.layout.bindings
        if panel_open:
            bindings = {slot:"typing:"+action for slot,(_,action) in TYPING_SHORTCUTS.items()}
        for slot, action in bindings.items():
            if slot in (0, 17):
                pressed = slot == gesture_slot
            elif slot == 6:
                pressed = menu_tapped
            elif slot in (15, 16):
                pressed = triggers[slot - 15] > (16000 / 32768 if mapped else .5)
            elif slot in dpad:
                pressed = dpad[slot]
            else:
                pressed = button(slot)
            modal = QApplication.activeModalWidget()
            if slot == 6 and modal and modal.property("channelroomConfig"):
                action = "config_enter"
            elif slot == 6 and modal and modal.property("channelroomAddWebsite"):
                action = "website_enter"
            if pressed and slot == 2 and action == "context" and not panel_open:
                browsing = room.browser and room.browser.isVisible()
                if (room.playback_active() or browsing) and not (QApplication.activeModalWidget() or QApplication.activePopupWidget() or self.parent.settings_menu.is_open):
                    action = "fullscreen"
            if pressed and action != "disabled":
                # Keep the open/close button held across the transition into this panel.
                if panel_open and self.layout.bindings.get(slot) == "keyboard" and "keyboard" in self.held:
                    active.add("keyboard")
                else:
                    active.add(KEYS.get(action, action))
        seek_keys = {direction.Key_J, direction.Key_L}
        if seek_keys.issubset(active):
            active.difference_update(seek_keys)
        previous, self.held = self.held, active
        vertical = next((key for key in (direction.Key_Up, direction.Key_Down) if key in active), None)
        scope = QApplication.activePopupWidget() or QApplication.activeModalWidget() or (
            self.parent.settings_menu if self.parent.settings_menu.is_open else room.stack.currentWidget())
        hold = (vertical, scope)
        if self.vertical_hold != hold or vertical not in previous:
            self.vertical_hold = hold
            self.vertical_started = now
        for key in sorted(active, key=lambda action: action != "typing:select"):
            if key in previous and ((key not in arrows and key not in ("quieter", "louder") and key not in seek_keys) or now < self.repeat_at.get(key, 0)):
                continue
            if key in seek_keys:
                self.repeat_at[key] = now + (250 if key in previous else 500)
            elif key == vertical and key in previous:
                elapsed = max(0, now - self.vertical_started - 420)
                fraction = min(1, elapsed / room.tuning["dpad_acceleration_ms"])
                interval = round(150 - (150-room.tuning["dpad_fast_repeat_ms"])*fraction)
                self.repeat_at[key] = now + interval
            else:
                self.repeat_at[key] = now + (150 if key in previous else 420)
            if key == "config_enter":
                room.config_enter(QApplication.activeModalWidget())
                continue
            if key == "website_enter":
                from PyQt6.QtWidgets import QDialogButtonBox
                dialog = QApplication.activeModalWidget()
                if dialog and dialog.property("channelroomAddWebsite"):
                    dialog.findChild(QDialogButtonBox).button(QDialogButtonBox.StandardButton.Ok).click()
                continue
            panel = self.keyboard_panel
            if (panel and panel.isVisible() and key == "typing:select" and self.pointer_mode
                    and not panel.rect().contains(panel.mapFromGlobal(QCursor.pos()))):
                key = "left_click"
            elif panel and panel.isVisible():
                if key == "typing:select" and self.pointer_mode:
                    hit = panel.childAt(panel.mapFromGlobal(QCursor.pos()))
                    from PyQt6.QtWidgets import QAbstractButton
                    if isinstance(hit, QAbstractButton):
                        hit.click()
                    continue
                if isinstance(key,str) and key.startswith("typing:"):
                    if key == "typing:Backspace":
                        continue
                    if key == "typing:Close":
                        # Suppress the underlying actions until the closing button is released.
                        for slot in (1,3):
                            if button(slot):
                                active_after = self.layout.bindings.get(slot)
                                self.held = self.held | {KEYS.get(active_after,active_after)}
                    panel.shortcut(key[7:])
                else:
                    panel.navigate(key)
                continue
            if key in ("quieter", "louder"):
                if sys.platform == "win32":
                    # Media keys let Windows display the active audio endpoint's volume flyout.
                    vk = 0xAE if key == "quieter" else 0xAF
                    user.keybd_event(vk, 0, 1, 0)
                    user.keybd_event(vk, 0, 3, 0)
                elif self.parent.volume_manager:
                    manager = self.parent.volume_manager
                    (manager.decrease_volume if key == "quieter" else manager.increase_volume)()
                continue
            if (key in ("context", "right_click") and not self.pointer_mode and room.stack.currentWidget() is room.watchlists
                    and not (QApplication.activeModalWidget() or QApplication.activePopupWidget())
                    and room.watchlists.open_tile_menu(QApplication.focusWidget())):
                continue
            if key in ("context", "right_click") and room.stack.currentWidget() is room.library_page and not (
                    QApplication.activePopupWidget() or QApplication.activeModalWidget() or self.parent.settings_menu.is_open):
                if self.pointer_mode:
                    if room.library_context_at(QCursor.pos()):
                        continue
                focused = QApplication.focusWidget()
                if focused in (room.grid, room.shelf) and not self.pointer_mode:
                    item = focused.currentItem()
                    if item is not None:
                        focused.scrollToItem(item)
                        room.tile_menu(focused, focused.visualItemRect(item).center())
                    continue
            if sys.platform == "win32" and (key in ("context", "right_click", "left_click") or key == direction.Key_Space and self.pointer_mode):
                point = QCursor.pos()
                hit = QApplication.widgetAt(point)
                frame, frame_hit = self.window_frame_at_cursor()
                if key in ("left_click", direction.Key_Space) and self.activate_window_button(frame, frame_hit):
                    continue
                if not keyboard and hit is None:
                    # Native WebView2 children do not always resolve through Qt.
                    if not room.browser or not room.browser.isVisible() or not room.browser.rect().contains(room.browser.mapFromGlobal(point)):
                        continue
                if key not in ("context","right_click") and self.activate_search(room, hit):
                    continue
                down, up = (8, 16) if key in ("context", "right_click") else (2, 4)
                user.mouse_event(down, 0, 0, 0, 0)
                user.mouse_event(up, 0, 0, 0, 0)
            elif key == "settings" and not QApplication.activeModalWidget() and not QApplication.activePopupWidget():
                if self.parent.settings_menu.is_open:
                    self.parent.settings_menu.close_menu()
                else:
                    room.open_settings()
            elif key == "keyboard" and sys.platform == "win32":
                self.open_keyboard(room)
            elif key == "toolbar" and not keyboard and not QApplication.activeModalWidget() and not self.parent.settings_menu.is_open:
                self.pointer_mode = False
                if room.browser and room.browser.isVisible():
                    if room.player_state is not None:
                        room.leave_fullscreen()
                    home = room.browser_row.itemAt(0).widget()
                    if room.browser_row.parentWidget().isAncestorOf(QApplication.focusWidget()):
                        room.browser.restore_player_focus()
                    else:
                        home.setFocus()
                else:
                    room.open_settings()
            elif not isinstance(key, str) and not keyboard:
                if key in seek_keys:
                    menu = self.parent.settings_menu
                    web_video = room.browser and room.browser.isVisible() and (room.player_state is not None or
                                room.current_media_page and room.current_media_page == room.last_page)
                    if (menu.is_open or QApplication.activeModalWidget() or QApplication.activePopupWidget()
                            or not (web_video or room.direct and room.direct.isVisible())):
                        self.page_navigation(room, key == direction.Key_L)
                        continue
                if key in (direction.Key_J, direction.Key_L, direction.Key_M, direction.Key_C, direction.Key_F, direction.Key_K, direction.Key_Minus, direction.Key_Equal):
                    if self.parent.settings_menu.is_open or QApplication.activeModalWidget() or QApplication.activePopupWidget():
                        continue
                    if key == direction.Key_F:
                        room.toggle_playback_fullscreen()
                    elif room.direct and room.direct.isVisible():
                        room.direct.handle_key(QKeyEvent(QKeyEvent.Type.KeyPress, key, Qt.KeyboardModifier.NoModifier))
                    elif key == direction.Key_C and room.browser and room.browser.isVisible():
                        room.select_captions()
                    elif room.browser and room.browser.isVisible() and sys.platform == "win32":
                        if hasattr(room.browser,"restore_player_focus"):
                            room.browser.restore_player_focus()
                        if hasattr(room.browser,"controller_key"):
                            room.browser.controller_key(key)
                        elif key == direction.Key_F:
                            room.page.runJavaScript("document.fullscreenElement ? document.exitFullscreen() : document.querySelector('video')?.requestFullscreen()")
                else:
                    self.room_key(room,key)

    def activate_search(self, room, target):
        from PyQt6.QtWidgets import QLineEdit
        if isinstance(target, QLineEdit) and target.property("controllerSearch"):
            self.open_keyboard(room, target)
            return True
        return False

    def open_keyboard(self, room, target=None, preserve_focus=False):
        if room.provider_search_running() and room.browser and room.browser.isVisible() and not QApplication.activeModalWidget():
            return
        from .controller_layout import ControllerKeyboard
        from PyQt6.QtWidgets import QLineEdit, QTextEdit, QPlainTextEdit
        target = target or QApplication.focusWidget()
        native = False
        if not isinstance(target,(QLineEdit,QTextEdit,QPlainTextEdit)):
            if QApplication.activeModalWidget():
                target = QApplication.activeModalWidget().findChild(QLineEdit)
            elif room.browser and room.browser.isVisible():
                target = room.browser
                native = hasattr(target,"restore_player_focus")
            elif room.stack.currentWidget() is room.watchlists:
                target = room.watchlists.query
            elif room.search.isVisible():
                target = room.search
            else:
                return
        if not target:
            return
        if native and not preserve_focus:
            target.restore_player_focus()
        elif not native:
            target.setFocus()
        self.pointer_mode = False
        if self.keyboard_panel and self.keyboard_panel.isVisible():
            if self.keyboard_panel.native and self.keyboard_panel.target is not target:
                self.keyboard_panel.target.command(9, "window.__channelroomSuggestions?.(false)")
            self.keyboard_panel.target = target
            self.keyboard_panel.native = native
            self.keyboard_panel.native_prefix = None
            if native:
                target.command(9, "window.__channelroomSuggestions?.(true)")
            return
        panel = ControllerKeyboard(room,target,native)
        self.keyboard_panel = panel
        panel.destroyed.connect(lambda: setattr(self,"keyboard_panel",None) if self.keyboard_panel is panel else None)
        panel.show()
        if native:
            target.command(9, "window.__channelroomSuggestions?.(true)")

    def a_gesture(self, down, now):
        if down:
            if self.a_pressed_at is None:
                self.a_pressed_at = now
            if not self.a_hold_fired and now - self.a_pressed_at >= 500:
                self.a_hold_fired = True
                return 17
        else:
            tap = self.a_pressed_at is not None and not self.a_hold_fired
            self.a_pressed_at = None
            self.a_hold_fired = False
            if tap:
                return 0
        return None

    def test_controller_input(self, dialog, button, left, right, triggers, hx, hy):
        pressed = {slot for slot in range(15) if button(slot)}
        pressed.update(slot for slot, active in ((11, hy > 0), (12, hy < 0), (13, hx < 0), (14, hx > 0)) if active)
        pressed.update(slot for slot, value in enumerate(triggers, 15) if value > .5)
        if not getattr(self, "testing_controller", False):
            self.reveal_pointer()
            self.snap_motion = None
            self.stick_moving = False
            self.a_pressed_at = self.menu_pressed_at = None
            self.release_keyboard_backspace()
            self.release_slider()
            self.release_library_grab(self.parent.room)
            self.window_drag = None
            self.testing_controller = True
            dialog.finished.connect(self.finish_controller_input_test)
        dialog.sample((left, right), pressed)

    def finish_controller_input_test(self):
        self.testing_controller = False
        self.waiting_for_pad_neutral = True

    def menu_gesture(self, down, now, room):
        if down:
            if self.menu_pressed_at is None:
                self.menu_pressed_at = now
            elif not self.menu_hold_fired and now - self.menu_pressed_at >= 650:
                self.menu_hold_fired = True
                self.toggle_controller_guide(room)
            return False
        tapped = self.menu_pressed_at is not None and not self.menu_hold_fired
        self.menu_pressed_at = None
        self.menu_hold_fired = False
        return tapped

    def toggle_controller_guide(self, room):
        if self.controller_guide and self.controller_guide.isVisible():
            self.controller_guide.reject()
            return
        from .controller_layout import ControllerGuide
        guide = ControllerGuide(self, QApplication.activeModalWidget() or room.launcher)
        self.controller_guide = guide
        guide.finished.connect(guide.deleteLater)
        guide.finished.connect(lambda: setattr(self, "controller_guide", None))
        guide.open()

    def restore_controller_defaults(self, room):
        from .controller_layout import CONTROLS
        from PyQt6.QtWidgets import QToolTip
        editor = getattr(self.parent.settings_menu, "_controller_layout_dialog", None)
        if editor:
            trial = getattr(editor, "trial", None)
            if trial:
                trial.reject()
            editor.reject()
        defaults = {slot:spec[1] for slot,spec in CONTROLS.items()}
        self.layout.speed, self.layout.bindings = 100, defaults
        self.layout.left_deadzone, self.layout.right_deadzone = self.layout.DEFAULT_DEADZONES
        self.pointer_mode = False
        self.held.clear()
        self.repeat_at.clear()
        try:
            self.layout.save(100, defaults)
            message = "Default controller layout restored"
        except OSError:
            message = "Default controller layout restored for this session"
        room.notice(message, top=True)

    def pin_controls(self, modal, numpad, dx, dy, select, back):
        old_x, old_y, selecting, backing = getattr(self, "pin_state", (0, 0, False, False))
        self.pin_state = (dx, dy, select, back)
        if (dx or dy) and (dx, dy) != (old_x, old_y):
            self.pointer_mode = False
            numpad.move_focus(dy if not dx else 0, dx)
        if select and not selecting:
            if self.pointer_mode:
                point = QCursor.pos()
                widget = modal.childAt(modal.mapFromGlobal(point))
                if isinstance(widget, QPushButton) and widget.isEnabled():
                    widget.click()
            else:
                numpad.press_focused()
        if back and not backing and getattr(modal, "mode", None) != "boot":
            modal.reject()

    def scroll_wheel(self, x, y):
        remaining_x, remaining_y = getattr(self, "scroll_remainder", (0.0, 0.0))
        increments = []
        for axis, remaining, flag, sign in ((x, remaining_x, 0x1000, 1), (y, remaining_y, 0x0800, -1)):
            total = (remaining if remaining * axis > 0 else 0) + axis * abs(axis) * 95
            steps = int(total / 120)
            if steps:
                ctypes.windll.user32.mouse_event(flag, 0, 0, sign * steps * 120, 0)
            increments.append(total - steps * 120)
        self.scroll_remainder = tuple(increments)

    def scroll_stick(self, room, x, y):
        point = QCursor.pos()
        popup = QApplication.activePopupWidget()
        hovered = QApplication.widgetAt(point)
        if popup:
            targets = [popup.findChild(QAbstractItemView)]
        else:
            modal = QApplication.activeModalWidget()
            scope = modal or (self.parent.settings_menu if self.parent.settings_menu.is_open else room.stack.currentWidget())
            under_pointer = hovered if hovered and scope.isAncestorOf(hovered) else None
            targets = [under_pointer]
            home = scope is room.library_page
            if not home:
                targets.append(QApplication.focusWidget() if QApplication.focusWidget() and scope.isAncestorOf(QApplication.focusWidget()) else None)
            if not modal and room.browser and room.browser.isVisible() and room.browser.rect().contains(room.browser.mapFromGlobal(point)) and sys.platform == "win32":
                self.scroll_wheel(x, y)
                return
            if not home:
                targets.extend(scope.findChildren(QAbstractScrollArea))
        for widget in targets:
            while widget:
                if isinstance(widget, QAbstractScrollArea) and widget.isVisible():
                    horizontal = widget.horizontalScrollBar()
                    vertical = widget.verticalScrollBar()
                    axis, bar = (x, horizontal) if abs(x) > abs(y) else (y, vertical)
                    if bar.maximum() == bar.minimum():
                        bar = vertical if bar is horizontal else horizontal
                    if bar.maximum() > bar.minimum():
                        if isinstance(widget, QAbstractItemView):
                            mode = QAbstractItemView.ScrollMode.ScrollPerPixel
                            if bar is horizontal:
                                widget.setHorizontalScrollMode(mode)
                            else:
                                widget.setVerticalScrollMode(mode)
                        previous = getattr(self, "scroll_pixel_remainder", 0.0)
                        amount = (previous if previous * axis > 0 else 0) + axis * abs(axis) * 23
                        pixels = int(amount)
                        self.scroll_pixel_remainder = amount - pixels
                        bar.setValue(bar.value() + pixels)
                        return
                widget = widget.parentWidget()

    def page_navigation(self, room, forward):
        key = Qt.Key.Key_PageDown if forward else Qt.Key.Key_PageUp
        popup = QApplication.activePopupWidget()
        modal = QApplication.activeModalWidget()
        menu = self.parent.settings_menu
        sign = 1 if forward else -1
        if not popup and not modal and menu.is_open:
            view = menu.findChild(QAbstractScrollArea)
            items = menu.menu_items
            if view and items:
                center = items[menu.current_index].mapToGlobal(items[menu.current_index].rect().center()).y()
                dest = center + sign*view.viewport().height()
                visible = [(abs(item.mapToGlobal(item.rect().center()).y()-dest),i)
                           for i,item in enumerate(items) if item.isVisible()]
                if visible:
                    menu.current_index = min(visible)[1]
                    menu.update_focus()
                    menu._ensure_visible()
            return
        if not popup and not modal and room.browser and room.browser.isVisible():
            if hasattr(room.browser,"controller_key"):
                room.browser.restore_player_focus()
                room.browser.controller_key(key)
            else:
                room.page.runJavaScript(f"window.scrollBy(0,{sign}*innerHeight)")
            return
        scope = popup or modal or room.stack.currentWidget()
        target = QApplication.focusWidget()
        view = target
        while view and not isinstance(view,QAbstractScrollArea):
            view = view.parentWidget()
        if not view or not (view is scope or scope.isAncestorOf(view)):
            view = next((v for v in scope.findChildren(QAbstractScrollArea) if v.isVisible()
                         and max(v.verticalScrollBar().maximum(),v.horizontalScrollBar().maximum())>0),None)
        if view:
            vertical = view.verticalScrollBar()
            bar = vertical if vertical.maximum() else view.horizontalScrollBar()
            if isinstance(view,QAbstractItemView) and vertical.maximum():
                QApplication.sendEvent(view,QKeyEvent(QKeyEvent.Type.KeyPress,key,Qt.KeyboardModifier.NoModifier))
            else:
                bar.setValue(bar.value()+sign*bar.pageStep())

    def room_key(self, room, key):
        modal = QApplication.activeModalWidget()
        window = modal or QApplication.activeWindow()
        # The Windows foreground PID was checked before dispatch. Qt can briefly
        # report no active window as a settings child dialog closes.
        if window is None and self.parent.settings_menu.is_open:
            window = self.parent
        if window is None and sys.platform == "win32":
            window = self.parent
        if window is None and QApplication.activePopupWidget() is None:
            return
        target = QApplication.activePopupWidget() or QApplication.focusWidget() or window
        if modal and not QApplication.activePopupWidget() and (target is modal or not modal.isAncestorOf(target)):
            target = modal.focusWidget() or modal
        if target is self.parent and not self.parent.settings_menu.is_open and room.stack.currentWidget() is room.library_page and room.active.isVisible():
            target = room.active
            target.setFocus()
        popup = QApplication.activePopupWidget()
        if popup:
            if key == Qt.Key.Key_Space:
                key = Qt.Key.Key_Return
            receiver = popup if isinstance(popup, QMenu) else popup.findChild(QAbstractItemView) or popup
            for kind in (QKeyEvent.Type.KeyPress, QKeyEvent.Type.KeyRelease):
                if QApplication.activePopupWidget() is popup:
                    QApplication.sendEvent(receiver, QKeyEvent(kind, key, Qt.KeyboardModifier.NoModifier))
            return
        if not modal and not self.parent.settings_menu.is_open and room.recovery_key(key):
            return
        if not modal and room.stack.currentWidget() is room.watchlists and room.watchlists.undo_button.isVisible():
            if key == Qt.Key.Key_Up and target is not room.watchlists.undo_button:
                room.watchlists.undo_button.setFocus()
                return
            if key == Qt.Key.Key_Down and target is room.watchlists.undo_button:
                room.watchlists.query.setFocus()
                return
        if modal and modal.property("tvSetup"):
            controls = [button for button in modal.findChildren(QPushButton) if button.isVisible()]
            index = controls.index(target) if target in controls else 0
            if key == Qt.Key.Key_Escape:
                modal.reject()
            elif key in (Qt.Key.Key_Return, Qt.Key.Key_Space):
                controls[index].click()
            elif key in (Qt.Key.Key_Up, Qt.Key.Key_Down, Qt.Key.Key_Left, Qt.Key.Key_Right):
                offset = -1 if key in (Qt.Key.Key_Up, Qt.Key.Key_Left) else 1
                controls[(index + offset) % len(controls)].setFocus()
            return
        if modal and modal.property("shelfManager"):
            from PyQt6.QtWidgets import QListWidget, QSlider
            slider = modal.findChild(QSlider)
            entries = modal.findChild(QListWidget)
            buttons = [button for button in modal.findChildren(QPushButton) if button.isEnabled()]
            if key == Qt.Key.Key_Escape:
                modal.reject()
                return
            if target is slider and key in (Qt.Key.Key_Up, Qt.Key.Key_Down):
                (entries if entries.count() else buttons[0]).setFocus()
                return
            if (target is entries and key == Qt.Key.Key_Up and entries.currentRow() <= 0):
                slider.setFocus()
                return
            if (target is entries and key == Qt.Key.Key_Down and entries.currentRow() + 1 >= entries.count()):
                buttons[0].setFocus()
                return
            if target in buttons and key in (Qt.Key.Key_Left, Qt.Key.Key_Right, Qt.Key.Key_Up):
                offset = -1 if key == Qt.Key.Key_Left else 1
                (entries if key == Qt.Key.Key_Up else buttons[(buttons.index(target) + offset) % len(buttons)]).setFocus()
                return
        if modal and modal.property("screensaverChooser"):
            from PyQt6.QtWidgets import QDialogButtonBox, QSpinBox
            idle = modal.findChild(QSpinBox)
            footer = modal.findChild(QDialogButtonBox)
            controls = [idle, footer.button(QDialogButtonBox.StandardButton.Save),
                        footer.button(QDialogButtonBox.StandardButton.Cancel)]
            if key == Qt.Key.Key_Escape:
                modal.reject()
            elif key in (Qt.Key.Key_Space, Qt.Key.Key_Return):
                (target if target in controls[1:] else controls[1]).click()
            elif target is idle and key in (Qt.Key.Key_Up, Qt.Key.Key_Down):
                idle.stepBy(1 if key == Qt.Key.Key_Up else -1)
            elif key in (Qt.Key.Key_Left, Qt.Key.Key_Right, Qt.Key.Key_Up, Qt.Key.Key_Down):
                index = controls.index(target) if target in controls else 0
                offset = -1 if key in (Qt.Key.Key_Left, Qt.Key.Key_Up) else 1
                controls[(index + offset) % len(controls)].setFocus()
            return
        if modal and modal.property("displayChooser"):
            from PyQt6.QtWidgets import QDialogButtonBox
            controls = modal.findChildren(QComboBox) + modal.findChild(QDialogButtonBox).buttons()
            pos = controls.index(target) if target in controls else 0
            control = controls[pos]
            if key in (Qt.Key.Key_Up,Qt.Key.Key_Left,Qt.Key.Key_Down,Qt.Key.Key_Right):
                delta = -1 if key in (Qt.Key.Key_Up,Qt.Key.Key_Left) else 1
                if isinstance(control, QComboBox) and key in (Qt.Key.Key_Left, Qt.Key.Key_Right):
                    control.setCurrentIndex((control.currentIndex() + delta) % control.count())
                else:
                    controls[(pos+delta)%len(controls)].setFocus()
            elif key in (Qt.Key.Key_Space,Qt.Key.Key_Return):
                if isinstance(control,QComboBox):
                    controls[pos + 1].setFocus()
                else:
                    control.click()
            elif key == Qt.Key.Key_Escape:
                modal.reject()
            return
        if modal and modal.property("wallpaperChooser") and key == Qt.Key.Key_Space:
            from PyQt6.QtWidgets import QListWidget
            if isinstance(target, QListWidget):
                item = target.currentItem()
                if item:
                    target.itemActivated.emit(item)
                return
            if isinstance(target, QPushButton):
                target.click()
                return
        if modal and modal.property("providerChooser") and key == Qt.Key.Key_Space:
            from PyQt6.QtWidgets import QListWidget
            if isinstance(target, QListWidget) and target.currentItem():
                target.itemActivated.emit(target.currentItem())
                return
        if isinstance(modal, QFileDialog):
            if key == Qt.Key.Key_Escape:
                modal.reject()
                return
            if key in (Qt.Key.Key_Up, Qt.Key.Key_Down) and not isinstance(target, QAbstractItemView):
                view = next((child for child in modal.findChildren(QAbstractItemView)
                             if child.objectName() in ("listView", "treeView") and child.isVisible()), None)
                if view:
                    if not view.currentIndex().isValid():
                        view.setCurrentIndex(view.model().index(0, 0, view.rootIndex()))
                    view.setFocus()
                    return
            if key == Qt.Key.Key_Space:
                if isinstance(target, QPushButton):
                    target.click()
                    return
                key = Qt.Key.Key_Return
        if self.parent.settings_menu.is_open and not modal and window is self.parent:
            menu = self.parent.settings_menu
            if key == Qt.Key.Key_Escape:
                menu.close_menu()
                return
            if key == Qt.Key.Key_Space:
                key = Qt.Key.Key_Return
            for kind in (QKeyEvent.Type.KeyPress,QKeyEvent.Type.KeyRelease):
                QApplication.sendEvent(menu,QKeyEvent(kind,key,Qt.KeyboardModifier.NoModifier))
            return
        if room.move_source and window is self.parent and key == Qt.Key.Key_Escape:
            room.finish_move(False)
            return
        if key == Qt.Key.Key_Space and self.activate_search(room, target):
            return
        if isinstance(target, QComboBox) and key == Qt.Key.Key_Space:
            target.showPopup()
            return
        if window is self.parent and room.stack.currentWidget() is room.watchlists and key == Qt.Key.Key_Escape:
            room.leave_lists()
            return
        if type(window).__name__ == "KeyCaptureDialog":
            return
        if not modal and key == Qt.Key.Key_Escape and room.playback_back():
            return
        if window is self.parent and sys.platform == "win32" and room.browser and room.browser.isVisible():
            if key == Qt.Key.Key_Escape:
                room.remote_return()
                return
            if room.browser_row.parentWidget().isAncestorOf(target):
                if key in (Qt.Key.Key_Down, Qt.Key.Key_Escape):
                    room.browser.restore_player_focus()
                    return
            elif room.browser.controller_key(key):
                return
        if key == Qt.Key.Key_Escape and window is self.parent and not self.parent.settings_menu.is_open:
            if room.stack.currentIndex() != 0:
                room.home()
            return
        for kind in (QKeyEvent.Type.KeyPress,QKeyEvent.Type.KeyRelease):
            QApplication.sendEvent(target,QKeyEvent(kind,key,Qt.KeyboardModifier.NoModifier))

    def poll_joystick(self):
        """Polling principale del joystick - distribuisce agli handler appropriati"""
        if not self.joystick:
            return
        
        try:
            # Controlla modalità volume 
            if hasattr(self.parent, 'volume_manager') and \
               self.parent.volume_manager and \
               self.parent.volume_manager.volume_mode_active:
                for event in pygame.event.get():
                    pass  # Consuma eventi
                return
            
            # Consuma eventi pygame
            for event in pygame.event.get():
                pressed = event.type == pygame.JOYBUTTONDOWN
                tilted = event.type == pygame.JOYAXISMOTION and event.axis < 4 and abs(event.value) > .35
                hat = event.type == pygame.JOYHATMOTION and any(event.value)
                if pressed or tilted or hat:
                    pad_id = event.instance_id
                    if any(p.get_instance_id() == pad_id and not any(x in p.get_name().lower() for x in ("keyboard","keychron")) for p in self.connected_pads):
                        self.input_device = "pad"
                        if pad_id != self.joystick.get_instance_id():
                            self.active_id = pad_id
                            self.detect_joystick()
                        else:
                            self.active_id = pad_id
            
            # Verifica che il joystick sia ancora attivo
            if not pygame.joystick.get_init() or pygame.joystick.get_count() == 0:
                raise pygame.error("Joystick system not ready or no device")
            
            room = getattr(self.parent, "room", None)
            if room and (sys.platform == "win32" or room.isVisible()):
                self.room_controls(room)
                return

            if self._handle_parental_control():
                return

            if self._handle_settings_menu():
                return
            
            if not self.parent.inputs_enabled:
                return
            
            if self._handle_reorder_mode():
                return
            # Gestisci category selector se abilitato e aperto
            if self._category_selector_enabled and \
                hasattr(self.parent, 'is_in_category_selector') and \
                self.parent.is_in_category_selector:
                    self._handle_category_selector()
                    return

            if self._handle_exit_dialog():
                return
            
            if self._handle_quick_search():
                return
            
            if self._handle_category_dialog():
                return
            
            if self._handle_bottom_menu():
                return
            
            # Handler principale del carousel
            self._handle_carousel_navigation()
            self._handle_main_buttons()
            
        except (pygame.error, AttributeError, ValueError) as e:
            print(f"⚠️ Joystick connection lost: {e}")
            self._handle_disconnection()
        except Exception as e:
            print(f"⚠️ Unexpected error in joystick polling: {e}")
    
    def _handle_parental_control(self):
        """Gestisce input joystick quando un dialog del parental control è attivo.
        Deve essere il primo handler — blocca tutto il resto finché il dialog è aperto."""
        # Metodo 1: flag esplicito sul launcher (affidabile su Linux con FramelessWindowHint)
        # Metodo 2: activeWindow() — fallback per Windows dove funziona correttamente
        active = QApplication.activeModalWidget() or QApplication.activeWindow()
        active_via_flag = getattr(self.parent, 'parental_control_dialog_active', False)
        if not active_via_flag:
            from PyQt6.QtWidgets import QDialog
            if not isinstance(active, QDialog):
                return False
            if not any(c.__name__ in ("PinEntryDialog", "PinRecoveryDialog", "PinSetupDialog")
                       for c in type(active).__mro__):
                return False

        numpad = getattr(active, "numpad", None)
        if numpad and numpad.isVisible():
            if QApplication.applicationState() != Qt.ApplicationState.ApplicationActive:
                return True
            pad, mapped = self.joystick, self.mapped_pad
            pressed = mapped.get_button if mapped else lambda i: i < pad.get_numbuttons() and pad.get_button(i)
            hx, hy = pad.get_hat(0) if pad.get_numhats() else (0, 0)
            axes = [mapped.get_axis(i) / 32768 if mapped else pad.get_axis(i) if i < pad.get_numaxes() else 0
                    for i in (0, 1)]
            x, y = adjusted_stick(*axes, self.layout.left_deadzone)
            if x or y:
                self.pointer_mode = True
                self.reveal_pointer()
                point = QCursor.pos()
                bounds = active.screen().geometry()
                speed = 24 * self.layout.speed / 100
                QCursor.setPos(min(bounds.right(), max(bounds.left(), point.x() + round(x * abs(x) * speed))),
                               min(bounds.bottom(), max(bounds.top(), point.y() + round(y * abs(y) * speed))))
            dx = int(pressed(14) or hx > 0) - int(pressed(13) or hx < 0)
            dy = int(pressed(12) or hy < 0) - int(pressed(11) or hy > 0)
            self.pin_controls(active, numpad, dx, dy, pressed(0), pressed(1))
            return True

        hat      = self.joystick.get_hat(0) if self.joystick.get_numhats() > 0 else (0, 0)
        y_axis   = self.joystick.get_axis(1)
        x_axis   = self.joystick.get_axis(0)
        dpad_up    = self.joystick.get_button(11) if self.joystick.get_numbuttons() > 11 else False
        dpad_down  = self.joystick.get_button(12) if self.joystick.get_numbuttons() > 12 else False
        dpad_left  = self.joystick.get_button(13) if self.joystick.get_numbuttons() > 13 else False
        dpad_right = self.joystick.get_button(14) if self.joystick.get_numbuttons() > 14 else False

        # Su / Giù — navigazione numpad o lista
        if (y_axis < -self.axis_deadzone and not self._pc_last_state[0]) or \
           (hat[1] == 1 and self._pc_last_state[2] != 1) or \
           (dpad_up and not self._pc_last_state[3]):
            self._simulate_key(Qt.Key.Key_Up)
        elif (y_axis > self.axis_deadzone and not self._pc_last_state[1]) or \
             (hat[1] == -1 and self._pc_last_state[2] != -1) or \
             (dpad_down and not self._pc_last_state[4]):
            self._simulate_key(Qt.Key.Key_Down)

        # Sinistra / Destra — navigazione bottoni nel recovery dialog
        if (x_axis < -self.axis_deadzone and not self._pc_last_x[0]) or \
           (hat[0] == -1 and self._pc_last_x[2] != -1) or \
           (dpad_left and not self._pc_last_x[3]):
            self._simulate_key(Qt.Key.Key_Left)
        elif (x_axis > self.axis_deadzone and not self._pc_last_x[1]) or \
             (hat[0] == 1 and self._pc_last_x[2] != 1) or \
             (dpad_right and not self._pc_last_x[4]):
            self._simulate_key(Qt.Key.Key_Right)

        self._pc_last_state = (y_axis < -self.axis_deadzone, y_axis > self.axis_deadzone,
                               hat[1], dpad_up, dpad_down)
        self._pc_last_x     = (x_axis < -self.axis_deadzone, x_axis > self.axis_deadzone,
                               hat[0], dpad_left, dpad_right)

        # Bottoni: A (0) = Conferma, B (1) o X (2) = Annulla/Escape
        for i in range(self.joystick.get_numbuttons()):
            if self.joystick.get_button(i) and self._check_button_cooldown(i):
                if i == 0:
                    self._simulate_key(Qt.Key.Key_Return)
                elif i in (1, 2):
                    self._simulate_key(Qt.Key.Key_Escape)

        return True  # Blocca tutti gli altri handler

    def _handle_settings_menu(self):
        """Gestisce navigazione nel settings menu"""
        if not (hasattr(self.parent, 'settings_menu') and 
                getattr(self.parent.settings_menu, 'is_open', False)):
            self._menu_last_state = (False, False, 0, False, False)
            return False
        
        y_axis = self.joystick.get_axis(1)
        hat = self.joystick.get_hat(0) if self.joystick.get_numhats() > 0 else (0, 0)
        dpad_up = self.joystick.get_button(11) if self.joystick.get_numbuttons() > 11 else False
        dpad_down = self.joystick.get_button(12) if self.joystick.get_numbuttons() > 12 else False
        
        current_state = (y_axis > self.axis_deadzone, y_axis < -self.axis_deadzone, 
                        hat[1], dpad_down, dpad_up)
        
        # Rileva movimenti
        if y_axis > self.axis_deadzone and not self._menu_last_state[0]:
            self.parent.settings_menu.navigate_down()
        elif y_axis < -self.axis_deadzone and not self._menu_last_state[1]:
            self.parent.settings_menu.navigate_up()
        elif hat[1] == -1 and self._menu_last_state[2] != -1:
            self.parent.settings_menu.navigate_down()
        elif hat[1] == 1 and self._menu_last_state[2] != 1:
            self.parent.settings_menu.navigate_up()
        elif dpad_down and not self._menu_last_state[3]:
            self.parent.settings_menu.navigate_down()
        elif dpad_up and not self._menu_last_state[4]:
            self.parent.settings_menu.navigate_up()
        
        self._menu_last_state = current_state
        
        # Gestisci pulsanti
        for i in range(self.joystick.get_numbuttons()):
            if self.joystick.get_button(i) and self._check_button_cooldown(i):
                if i == 0:  # A/Cross - Attiva
                    self.parent.settings_menu.activate_current()
                elif i in (1, 2, 6, 7, 9):  # Vari pulsanti per chiudere
                    self.parent.settings_menu.close_menu()
        
        return True
    
    def _handle_reorder_mode(self):
        """Gestisce navigazione in reorder mode"""
        if not (hasattr(self.parent, 'reorder_active') and self.parent.reorder_active):
            self._reorder_last_x = (False, False, 0, False, False)
            return False
        
        x_axis = self.joystick.get_axis(0)
        hat = self.joystick.get_hat(0) if self.joystick.get_numhats() > 0 else (0, 0)
        dpad_left = self.joystick.get_button(13) if self.joystick.get_numbuttons() > 13 else False
        dpad_right = self.joystick.get_button(14) if self.joystick.get_numbuttons() > 14 else False
        
        current_state_x = (x_axis > self.axis_deadzone, x_axis < -self.axis_deadzone,
                          hat[0], dpad_right, dpad_left)
        
        if x_axis > self.axis_deadzone and not self._reorder_last_x[0]:
            self._simulate_key(Qt.Key.Key_Right)
        elif x_axis < -self.axis_deadzone and not self._reorder_last_x[1]:
            self._simulate_key(Qt.Key.Key_Left)
        elif hat[0] == 1 and self._reorder_last_x[2] != 1:
            self._simulate_key(Qt.Key.Key_Right)
        elif hat[0] == -1 and self._reorder_last_x[2] != -1:
            self._simulate_key(Qt.Key.Key_Left)
        elif dpad_right and not self._reorder_last_x[3]:
            self._simulate_key(Qt.Key.Key_Right)
        elif dpad_left and not self._reorder_last_x[4]:
            self._simulate_key(Qt.Key.Key_Left)
        
        self._reorder_last_x = current_state_x
        
        # Pulsanti
        for i in range(self.joystick.get_numbuttons()):
            if self.joystick.get_button(i) and self._check_button_cooldown(i):
                if i == 0:
                    self._simulate_key(Qt.Key.Key_Return)
                elif i in (1, 2):
                    self._simulate_key(Qt.Key.Key_Escape)
        
        return True

        
    
    def _handle_exit_dialog(self):
        """Gestisce exit confirmation dialog"""
        if not (hasattr(self.parent, '_exit_dialog_active') and self.parent._exit_dialog_active):
            self._exit_dialog_last_x = (False, False, 0, False, False)
            return False
        
        x_axis = self.joystick.get_axis(0)
        hat = self.joystick.get_hat(0) if self.joystick.get_numhats() > 0 else (0, 0)
        dpad_left = self.joystick.get_button(13) if self.joystick.get_numbuttons() > 13 else False
        dpad_right = self.joystick.get_button(14) if self.joystick.get_numbuttons() > 14 else False
        
        current_state_x = (x_axis > self.axis_deadzone, x_axis < -self.axis_deadzone,
                          hat[0], dpad_right, dpad_left)
        
        if (x_axis > self.axis_deadzone and not self._exit_dialog_last_x[0]) or \
           (hat[0] == 1 and self._exit_dialog_last_x[2] != 1) or \
           (dpad_right and not self._exit_dialog_last_x[3]):
            self._simulate_key(Qt.Key.Key_Right)
        elif (x_axis < -self.axis_deadzone and not self._exit_dialog_last_x[1]) or \
             (hat[0] == -1 and self._exit_dialog_last_x[2] != -1) or \
             (dpad_left and not self._exit_dialog_last_x[4]):
            self._simulate_key(Qt.Key.Key_Left)
        
        self._exit_dialog_last_x = current_state_x
        
        for i in range(self.joystick.get_numbuttons()):
            if self.joystick.get_button(i) and self._check_button_cooldown(i):
                if i == 0:
                    self._simulate_key(Qt.Key.Key_Return)
                elif i in (1, 2):
                    self._simulate_key(Qt.Key.Key_Escape)
        
        return True
    
    def _handle_quick_search(self):
        """Gestisce quick search navigation"""
        if not (hasattr(self.parent, 'quick_search') and self.parent.quick_search.isVisible()):
            self._search_last_state = (False, False, 0, False, False)
            return False
        
        y_axis = self.joystick.get_axis(1)
        hat = self.joystick.get_hat(0) if self.joystick.get_numhats() > 0 else (0, 0)
        dpad_up = self.joystick.get_button(11) if self.joystick.get_numbuttons() > 11 else False
        dpad_down = self.joystick.get_button(12) if self.joystick.get_numbuttons() > 12 else False
        
        current_state = (y_axis > self.axis_deadzone, y_axis < -self.axis_deadzone,
                        hat[1], dpad_down, dpad_up)
        
        if (y_axis > self.axis_deadzone and not self._search_last_state[0]) or \
           (hat[1] == -1 and self._search_last_state[2] != -1) or \
           (dpad_down and not self._search_last_state[3]):
            self.parent.quick_search.handle_joypad_input(Qt.Key.Key_Down)
        elif (y_axis < -self.axis_deadzone and not self._search_last_state[1]) or \
             (hat[1] == 1 and self._search_last_state[2] != 1) or \
             (dpad_up and not self._search_last_state[4]):
            self.parent.quick_search.handle_joypad_input(Qt.Key.Key_Up)
        
        self._search_last_state = current_state
        
        for i in range(self.joystick.get_numbuttons()):
            if self.joystick.get_button(i) and self._check_button_cooldown(i):
                if i == 0:
                    self.parent.quick_search.handle_joypad_input(Qt.Key.Key_Return)
                elif i == 1:
                    self.parent.quick_search.handle_joypad_input(Qt.Key.Key_Escape)
                elif i == 2:
                    self.parent.quick_search.handle_joypad_input(Qt.Key.Key_E)
        
        return True
    
    def _handle_category_dialog(self):
        """Gestisce category dialog navigation"""
        if not (hasattr(self.parent, '_category_dialog_open') and self.parent._category_dialog_open):
            self._category_dialog_last_state = (False, False, 0, False, False)
            return False
        
        y_axis = self.joystick.get_axis(1)
        hat = self.joystick.get_hat(0) if self.joystick.get_numhats() > 0 else (0, 0)
        dpad_up = self.joystick.get_button(11) if self.joystick.get_numbuttons() > 11 else False
        dpad_down = self.joystick.get_button(12) if self.joystick.get_numbuttons() > 12 else False
        
        current_state = (y_axis > self.axis_deadzone, y_axis < -self.axis_deadzone,
                        hat[1], dpad_down, dpad_up)
        
        if (y_axis > self.axis_deadzone and not self._category_dialog_last_state[0]) or \
           (hat[1] == -1 and self._category_dialog_last_state[2] != -1) or \
           (dpad_down and not self._category_dialog_last_state[3]):
            self._simulate_key(Qt.Key.Key_Down)
        elif (y_axis < -self.axis_deadzone and not self._category_dialog_last_state[1]) or \
             (hat[1] == 1 and self._category_dialog_last_state[2] != 1) or \
             (dpad_up and not self._category_dialog_last_state[4]):
            self._simulate_key(Qt.Key.Key_Up)
        
        self._category_dialog_last_state = current_state
        
        for i in range(self.joystick.get_numbuttons()):
            if self.joystick.get_button(i) and self._check_button_cooldown(i):
                if i == 0:
                    self._simulate_key(Qt.Key.Key_Return)
                elif i in (1, 2):
                    self._simulate_key(Qt.Key.Key_Escape)
        
        return True
    
    def _handle_bottom_menu(self):
        """Gestisce menu basso (restart/shutdown/etc)"""
        if not self.parent.is_in_menu:
            self._bottom_menu_last_x = (False, False, 0, False, False)
            self._bottom_menu_last_y = (False, 0, False)
            return False
        
        # Navigazione orizzontale
        x_axis = self.joystick.get_axis(0)
        hat = self.joystick.get_hat(0) if self.joystick.get_numhats() > 0 else (0, 0)
        dpad_left = self.joystick.get_button(13) if self.joystick.get_numbuttons() > 13 else False
        dpad_right = self.joystick.get_button(14) if self.joystick.get_numbuttons() > 14 else False
        
        current_state_x = (x_axis > self.axis_deadzone, x_axis < -self.axis_deadzone,
                        hat[0], dpad_right, dpad_left)
        
        if (x_axis > self.axis_deadzone and not self._bottom_menu_last_x[0]) or \
        (hat[0] == 1 and self._bottom_menu_last_x[2] != 1) or \
        (dpad_right and not self._bottom_menu_last_x[3]):
            self._simulate_key(Qt.Key.Key_Right)
        elif (x_axis < -self.axis_deadzone and not self._bottom_menu_last_x[1]) or \
            (hat[0] == -1 and self._bottom_menu_last_x[2] != -1) or \
            (dpad_left and not self._bottom_menu_last_x[4]):
            self._simulate_key(Qt.Key.Key_Left)
        
        self._bottom_menu_last_x = current_state_x
        
        # Navigazione verticale (UP per uscire)
        y_axis = self.joystick.get_axis(1)
        hat_y = self.joystick.get_hat(0)[1] if self.joystick.get_numhats() > 0 else 0
        dpad_up = self.joystick.get_button(11) if self.joystick.get_numbuttons() > 11 else False
        
        current_state_y = (y_axis < -self.axis_deadzone, hat_y, dpad_up)
        
        if (y_axis < -self.axis_deadzone and not self._bottom_menu_last_y[0]) or \
        (hat_y == 1 and self._bottom_menu_last_y[1] != 1) or \
        (dpad_up and not self._bottom_menu_last_y[2]):
            self._simulate_key(Qt.Key.Key_Up)
            
            # Forza lo stato UP per evitare riapertura category selector
            self._category_open_last_y = (
                True if (y_axis < -self.axis_deadzone or dpad_up) else False,
                hat_y if hat_y != 0 else 0,
                True if dpad_up else False
            )
        
        self._bottom_menu_last_y = current_state_y
        
        # Pulsanti
        for i in range(self.joystick.get_numbuttons()):
            if self.joystick.get_button(i) and self._check_button_cooldown(i):
                if i == 0:
                    self._simulate_key(Qt.Key.Key_Return)
                elif i in (1, 2):
                    self._simulate_key(Qt.Key.Key_Up)
                    
                    # Forza stato anche per pulsante B
                    y_axis = self.joystick.get_axis(1)
                    hat = self.joystick.get_hat(0) if self.joystick.get_numhats() > 0 else (0, 0)
                    dpad_up = self.joystick.get_button(11) if self.joystick.get_numbuttons() > 11 else False
                    
                    self._category_open_last_y = (
                        True if y_axis < -self.axis_deadzone else False,
                        hat[1] if hat[1] != 0 else 0,
                        True if dpad_up else False
                    )
        
        return True
    
    def _handle_carousel_navigation(self):
        """Gestisce navigazione nel carousel principale"""
        
        # Controlla se UP deve aprire category selector
        if self._category_selector_enabled and \
        not self.parent.is_in_menu and \
        not getattr(self.parent, 'reorder_active', False):
            
            y_axis = self.joystick.get_axis(1)
            hat = self.joystick.get_hat(0) if self.joystick.get_numhats() > 0 else (0, 0)
            dpad_up = self.joystick.get_button(11) if self.joystick.get_numbuttons() > 11 else False
            
            current_state_y_up = (y_axis < -self.axis_deadzone, hat[1], dpad_up)
            
            moved_up = (y_axis < -self.axis_deadzone and not self._category_open_last_y[0]) or \
                    (hat[1] == 1 and self._category_open_last_y[1] != 1) or \
                    (dpad_up and not self._category_open_last_y[2])
            
            # Aggiungi cooldown per D-PAD UP (button 11)
            if moved_up and self._check_button_cooldown(11, cooldown_ms=250):
                self.parent.sound_manager.navigate()
                self.parent.is_in_category_selector = True
                self.parent.category_selector.show_animated()
                self._category_open_last_y = current_state_y_up
                return
            
            self._category_open_last_y = current_state_y_up
        
        # Navigazione orizzontale (LEFT/RIGHT)
        x_axis = self.joystick.get_axis(0)
        hat = self.joystick.get_hat(0) if self.joystick.get_numhats() > 0 else (0, 0)
        dpad_left = self.joystick.get_button(13) if self.joystick.get_numbuttons() > 13 else False
        dpad_right = self.joystick.get_button(14) if self.joystick.get_numbuttons() > 14 else False
        
        current_state_x = (x_axis > self.axis_deadzone, x_axis < -self.axis_deadzone,
                        hat[0], dpad_right, dpad_left)
        
        moved_right = (x_axis > self.axis_deadzone and not self._carousel_last_x[0]) or \
                    (hat[0] == 1 and self._carousel_last_x[2] != 1) or \
                    (dpad_right and not self._carousel_last_x[3])
        
        moved_left = (x_axis < -self.axis_deadzone and not self._carousel_last_x[1]) or \
                    (hat[0] == -1 and self._carousel_last_x[2] != -1) or \
                    (dpad_left and not self._carousel_last_x[4])
        
        if moved_right and self.parent.apps and not self.parent.is_animating and not self.parent.is_in_menu:
            self._simulate_key(Qt.Key.Key_Right)
        elif moved_left and self.parent.apps and not self.parent.is_animating and not self.parent.is_in_menu:
            self._simulate_key(Qt.Key.Key_Left)
        
        self._carousel_last_x = current_state_x
        
        # Navigazione verticale (DOWN per menu basso)
        y_axis = self.joystick.get_axis(1)
        hat_y = hat[1]
        dpad_up = self.joystick.get_button(11) if self.joystick.get_numbuttons() > 11 else False
        dpad_down = self.joystick.get_button(12) if self.joystick.get_numbuttons() > 12 else False
        
        current_state_y = (y_axis > self.axis_deadzone, y_axis < -self.axis_deadzone,
                        hat_y, dpad_down, dpad_up)
        
        moved_down = (y_axis > self.axis_deadzone and not self._carousel_last_y[0]) or \
                    (hat_y == -1 and self._carousel_last_y[2] != -1) or \
                    (dpad_down and not self._carousel_last_y[3])
        
        moved_up = (y_axis < -self.axis_deadzone and not self._carousel_last_y[1]) or \
                (hat_y == 1 and self._carousel_last_y[2] != 1) or \
                (dpad_up and not self._carousel_last_y[4])
        
        if moved_down and not self.parent.is_in_menu:
            self._simulate_key(Qt.Key.Key_Down)
        elif moved_up and self.parent.is_in_menu:
            self._simulate_key(Qt.Key.Key_Up)
        
        self._carousel_last_y = current_state_y

    def _handle_category_selector(self):
        """Gestisce input joystick nel category selector"""
        # Navigazione ORIZZONTALE (LEFT/RIGHT cambia categoria)
        x_axis = self.joystick.get_axis(0)
        y_axis = self.joystick.get_axis(1)
        hat = self.joystick.get_hat(0) if self.joystick.get_numhats() > 0 else (0, 0)
        
        dpad_left = self.joystick.get_button(13)
        dpad_right = self.joystick.get_button(14)
        dpad_down = self.joystick.get_button(12)
        
        # Gestisce LEFT/RIGHT per cambiare categoria
        current_state_x = (x_axis > self.axis_deadzone, x_axis < -self.axis_deadzone,
                        hat[0], dpad_right, dpad_left)
        
        moved_right = (x_axis > self.axis_deadzone and not self._category_selector_last_x[0]) or \
                    (hat[0] == 1 and self._category_selector_last_x[2] != 1) or \
                    (dpad_right and not self._category_selector_last_x[3])
        
        moved_left = (x_axis < -self.axis_deadzone and not self._category_selector_last_x[1]) or \
                    (hat[0] == -1 and self._category_selector_last_x[2] != -1) or \
                    (dpad_left and not self._category_selector_last_x[4])
        
        if moved_right:
            self.parent.sound_manager.navigate()
            self.parent.category_selector.navigate_right()
        elif moved_left:
            self.parent.sound_manager.navigate()
            self.parent.category_selector.navigate_left()
        
        self._category_selector_last_x = current_state_x
        
        # Navigazione VERTICALE (DOWN chiude)
        current_state_y = (y_axis > self.axis_deadzone, hat[1], dpad_down)
        
        moved_down = (y_axis > self.axis_deadzone and not self._category_selector_last_y[0]) or \
                    (hat[1] == -1 and self._category_selector_last_y[1] != -1) or \
                    (dpad_down and not self._category_selector_last_y[2])
        
        if moved_down:
            self.parent.sound_manager.navigate()
            self._close_category_selector()
            return
        
        self._category_selector_last_y = current_state_y
        
        # Pulsante B (chiude)
        current_b_state = self.joystick.get_button(1)
        
        if current_b_state and not self._category_selector_last_b:
            self.parent.sound_manager.back()
            self._close_category_selector()
            current_time = pygame.time.get_ticks()
            self.button_cooldown[1] = current_time + 500
            self._category_selector_last_b = True
            return
        
        self._category_selector_last_b = current_b_state
        
        # Consuma altri pulsanti
        for i in range(self.joystick.get_numbuttons()):
            if self.joystick.get_button(i):
                current_time = pygame.time.get_ticks()
                self.button_cooldown[i] = current_time + 400

    def _close_category_selector(self):
        """Chiude il category selector"""
        from PyQt6.QtCore import QTimer
        
        self.parent.is_in_category_selector = False
        self.parent.category_selector.hide_animated()
        
        # Reset stati
        self._category_selector_last_x = (False, False, 0, False, False)
        self._category_selector_last_y = (False, 0, False)
        self._category_selector_last_b = False
        
        # Blocca tutti i pulsanti per 500ms
        current_time = pygame.time.get_ticks()
        for i in range(self.joystick.get_numbuttons()):
            self.button_cooldown[i] = current_time + 500
        
        # Forza lo stato DOWN/UP come TRUE per evitare retriggering
        y_axis = self.joystick.get_axis(1)
        hat = self.joystick.get_hat(0) if self.joystick.get_numhats() > 0 else (0, 0)
        dpad_up = self.joystick.get_button(11) if self.joystick.get_numbuttons() > 11 else False
        dpad_down = self.joystick.get_button(12) if self.joystick.get_numbuttons() > 12 else False
        
        # Forza TUTTI gli stati del carousel come se fossero già premuti
        self._carousel_last_y = (
            True if (y_axis > self.axis_deadzone or dpad_down) else False,  # DOWN
            True if (y_axis < -self.axis_deadzone or dpad_up) else False,   # UP
            hat[1] if hat[1] != 0 else 0,
            True if dpad_down else False,  # D-PAD DOWN
            True if dpad_up else False     # D-PAD UP
        )
        
        # Forza anche lo stato per riaprire il category selector
        self._category_open_last_y = (
            True if (y_axis < -self.axis_deadzone or dpad_up) else False,  # UP analogico
            hat[1] if hat[1] != 0 else 0,                                   # Hat Y
            True if dpad_up else False                                      # D-PAD UP
        )           
            
    def _handle_main_buttons(self):
        """Gestisce i pulsanti principali del joystick"""
        for i in range(self.joystick.get_numbuttons()):
            if not self.joystick.get_button(i) or not self._check_button_cooldown(i):
                continue
            
            # Mappatura pulsanti
            if i == 0:  # A/Cross - Conferma
                self._simulate_key(Qt.Key.Key_Return)
            elif i == 1:  # B/Circle - Indietro
                self._simulate_key(Qt.Key.Key_Escape)
            elif i == 2:  # X/Square - Quick Category
                if not (hasattr(self.parent, 'reorder_active') and self.parent.reorder_active):
                    self._simulate_key(Qt.Key.Key_C)
            elif i == 3:  # Y/Triangle - Delete
                self._simulate_key(Qt.Key.Key_Delete)
            elif i == 4:  # LB/L1 - Quick Search
                self._simulate_key(Qt.Key.Key_F)
            elif i == 5:  # RB/R1 - Reorder Mode
                self._simulate_key(Qt.Key.Key_R)
            elif i in (6, 7):  # L2/Start - Settings
                self._open_settings()
            elif i == 9:  # Options (PS4) - Quick Search
                self._simulate_key(Qt.Key.Key_F)
            elif i == 10:  # L3 (PS4) - Reorder Mode
                self._simulate_key(Qt.Key.Key_R)
    
    def _check_button_cooldown(self, button_index, cooldown_ms=300):
        """Verifica e aggiorna il cooldown dei pulsanti"""
        current_time = pygame.time.get_ticks()
        
        if button_index in self.button_cooldown:
            if current_time - self.button_cooldown[button_index] < cooldown_ms:
                return False
        
        self.button_cooldown[button_index] = current_time
        return True
    
    def _simulate_key(self, key):
        """Simula la pressione di un tasto"""
        event = QKeyEvent(QKeyEvent.Type.KeyPress, key, Qt.KeyboardModifier.NoModifier)
        active_win = QCoreApplication.instance().activeWindow()
        if active_win:
            QCoreApplication.postEvent(active_win, event)
    
    def _open_settings(self):
        """Apre il menu settings"""
        try:
            if hasattr(self.parent, 'settings_menu') and self.parent.settings_menu is not None:
                if not getattr(self.parent.settings_menu, 'is_open', False):
                    self.parent.settings_menu.open_menu(self.parent)
        except Exception as e:
            print(f"⚠️ Error opening settings: {e}")
    
    def _handle_disconnection(self):
        """Gestisce la disconnessione improvvisa del joystick"""
        if self.joystick_timer:
            self.joystick_timer.stop()
            self.joystick_timer = None
        
        self.joystick = None
        
       
        if hasattr(self.parent, 'volume_manager') and self.parent.volume_manager:
            self.parent.volume_manager.set_joystick(None)
        
        from modules.joystick_notification import show_joystick_disconnected
        self.joystick_notification = show_joystick_disconnected(
            self.parent, scaling=self.scaling
        )
    
    def cleanup(self):
        """Pulizia risorse prima della chiusura"""
        self.release_desktop_pointer()
        if self.joystick_timer:
            self.joystick_timer.stop()
        if self.joystick_detection_timer:
            self.joystick_detection_timer.stop()
        if JOYSTICK_AVAILABLE:
            pygame.quit()
