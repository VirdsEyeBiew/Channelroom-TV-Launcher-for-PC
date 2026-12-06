import os, sys, runpy
import faulthandler
import traceback
sys.dont_write_bytecode = True
from pathlib import Path
root = Path(__file__).resolve().parent
log = Path(os.environ["LOCALAPPDATA"]) / "Channelroom" / "launcher.log"
if "--splash" not in sys.argv:
    log.parent.mkdir(parents=True, exist_ok=True)
    sys.stdout = sys.stderr = log.open("w", encoding="utf-8", buffering=1)
    faulthandler.enable(file=sys.stderr)
    faulthandler.dump_traceback_later(30, file=sys.stderr)
os.environ["PYGAME_HIDE_SUPPORT_PROMPT"] = "1"
os.chdir(root / "app")
if (Path(os.environ["APPDATA"])/"Channelroom"/"software-browser").exists():
    os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] = os.environ.get("QTWEBENGINE_CHROMIUM_FLAGS","")+" --disable-gpu"
# Animate on a separate event loop while the launcher imports Qt and builds the library.
if "--splash" in sys.argv:
    import math
    import threading
    from PyQt6.QtCore import Qt, QElapsedTimer, QTimer, pyqtSignal
    from PyQt6.QtGui import QPainter, QPixmap
    from PyQt6.QtWidgets import QApplication, QWidget

    class Splash(QWidget):
        finished = pyqtSignal()

        def __init__(self):
            super().__init__(None, Qt.WindowType.SplashScreen | Qt.WindowType.FramelessWindowHint)
            self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
            self.icon = QPixmap("assets/icons/channelroom.png")
            self.resize(212, 220)
            self.move(QApplication.primaryScreen().availableGeometry().center() - self.rect().center())
            self.clock = QElapsedTimer()
            self.clock.start()
            self.timer = QTimer(self)
            self.timer.timeout.connect(self.update)
            self.timer.start(16)

        def paintEvent(self, event):
            elapsed = self.clock.elapsed() / 1000
            fade = min(1, elapsed / 0.45)
            painter = QPainter(self)
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            painter.setOpacity(fade * fade * (3 - 2 * fade))
            phase = elapsed * 3
            painter.translate(106, 110 - 4 * math.sin(phase))
            painter.rotate(1.8 * math.sin(phase))
            painter.drawPixmap(-92, -92, 184, 184, self.icon)

    app = QApplication(sys.argv)
    splash = Splash()
    splash.finished.connect(app.quit)
    def wait_for_launcher():
        try:
            while os.read(0, 1):
                pass
        finally:
            splash.finished.emit()
    threading.Thread(target=wait_for_launcher, daemon=True).start()
    splash.show()
    sys.exit(app.exec())

import subprocess
splash_process = subprocess.Popen([sys.executable, __file__, "--splash"],
                                 stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL)
try:
    runpy.run_path(str(root / "app/TvLauncher_Windows.py"), run_name="__main__",
                   init_globals={"startup_pipe": splash_process.stdin})
except Exception as error:
    traceback.print_exc()
    import ctypes
    ctypes.windll.user32.MessageBoxW(None, f"{error}\n\nStartup details: {log}", "Channelroom could not open", 16)
    raise
finally:
    splash_process.stdin.close()
    faulthandler.cancel_dump_traceback_later()
