from PyQt6.QtCore import QAbstractAnimation, QEasingCurve, QEvent, QObject, QPropertyAnimation
from PyQt6.QtWidgets import QAbstractItemView


class SmoothScroll(QObject):
    """Translate wheel gestures into animated pixel movement along a shelf or page."""

    def __init__(self, area, horizontal=False):
        super().__init__(area)
        self.horizontal = horizontal
        self.bar = area.horizontalScrollBar() if horizontal else area.verticalScrollBar()
        if isinstance(area, QAbstractItemView):
            mode = QAbstractItemView.ScrollMode.ScrollPerPixel
            if horizontal:
                area.setHorizontalScrollMode(mode)
            else:
                area.setVerticalScrollMode(mode)
        self.motion = QPropertyAnimation(self.bar, b"value", self)
        self.motion.setDuration(175)
        self.motion.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.bar.sliderPressed.connect(self.motion.stop)
        area.viewport().installEventFilter(self)

    def eventFilter(self, widget, event):
        if event.type() != QEvent.Type.Wheel:
            return False
        pixels = event.pixelDelta()
        delta = pixels if not pixels.isNull() else event.angleDelta()
        distance = (delta.x() or delta.y()) if self.horizontal else delta.y()
        if pixels.isNull():
            distance *= 0.8
        running = self.motion.state() == QAbstractAnimation.State.Running
        origin = self.motion.endValue() if running else self.bar.value()
        target = max(self.bar.minimum(), min(self.bar.maximum(), round(origin - distance)))
        if target == origin:
            event.ignore()
            return False
        self.motion.stop()
        if pixels.isNull():
            self.motion.setStartValue(self.bar.value())
            self.motion.setEndValue(target)
            self.motion.start()
        else:
            self.bar.setValue(target)
        event.accept()
        return True
