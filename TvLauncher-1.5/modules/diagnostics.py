"""Build a shareable summary from session events and device settings."""
from collections import deque
from datetime import datetime
import logging
import platform

from .channelroom_release import VERSION
from .controller_layout import controller_family


class RecentErrors(logging.Handler):
    def __init__(self):
        super().__init__(logging.ERROR)
        self.events = deque(maxlen=10)

    def emit(self, record):
        self.note("Channelroom error" if record.name == "root" else "Logged error")

    def note(self, category):
        event = (datetime.now().strftime("%H:%M:%S"), category)
        if not self.events or self.events[-1] != event:
            self.events.append(event)


recent_errors = RecentErrors()


def diagnostic_text(launcher):
    screen = launcher.screen()
    geometry = screen.geometry()
    scale = screen.devicePixelRatio()
    manager = launcher.joystick_manager
    pad = manager.joystick
    family = {"xbox": "Xbox-style", "playstation": "PlayStation", "nintendo": "Nintendo"}
    controller = family[controller_family(pad)] if pad else "Disconnected"
    if pad:
        controller += " (SDL mapped)" if manager.mapped_pad else " (raw input)"
    errors = [f"{time}  {category}" for time, category in recent_errors.events.copy()]
    return "\n".join((
        f"Channelroom {VERSION}",
        f"Windows {platform.version()}" if platform.system() == "Windows" else platform.system(),
        f"Display {round(geometry.width() * scale)} × {round(geometry.height() * scale)} physical pixels",
        f"Display scaling {round(scale * 100)}%",
        f"Controller {controller}",
        f"Stick deadzones {manager.layout.left_deadzone}% left, {manager.layout.right_deadzone}% right",
        f"Browser {'closed' if not launcher.room.browser else type(launcher.room.browser).__name__}",
        "",
        "Recent errors in this session",
        *(errors or ("None recorded",)),
    ))
