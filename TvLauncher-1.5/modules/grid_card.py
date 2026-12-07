from math import cos
from time import monotonic
from PyQt6.QtCore import Qt, QRect, QRectF, QTimer
from PyQt6.QtGui import QColor,QCursor,QFont,QFontMetrics,QLinearGradient,QPainter,QPainterPath,QPen
from PyQt6.QtWidgets import QStyledItemDelegate,QStyle


class GridCard(QStyledItemDelegate):
    def __init__(self, view, room):
        super().__init__(view)
        self.room = room
        self.timer = QTimer(self)
        self.timer.setInterval(60)
        self.timer.timeout.connect(self.repaint_selection)

    def set_glow(self, enabled):
        if enabled:
            self.timer.start()
        else:
            self.timer.stop()
        self.parent().viewport().update()

    def repaint_selection(self):
        view = self.parent()
        if not view.isVisible():
            return
        viewport = view.viewport()
        hovered = view.indexAt(viewport.mapFromGlobal(QCursor.pos()))
        if hovered.isValid():
            viewport.update(view.visualRect(hovered))
        if self.room.active is view and view.currentIndex().isValid():
            viewport.update(view.visualRect(view.currentIndex()))

    @staticmethod
    def star_rect(rect):
        return QRect(rect.right() - 50, rect.top() + 12, 36, 36)

    def sizeHint(self,option,index):
        return self.parent().gridSize()

    def paint(self,painter,option,index):
        painter.save()
        painter.setRenderHints(QPainter.RenderHint.Antialiasing|QPainter.RenderHint.SmoothPixmapTransform)
        box=QRectF(option.rect).adjusted(8,8,-8,-8)
        path=QPainterPath()
        path.addRoundedRect(box,14,14)
        painter.save()
        painter.setClipPath(path, Qt.ClipOperation.IntersectClip)
        painter.fillRect(box,QColor("#222830"))
        icon=index.data(Qt.ItemDataRole.DecorationRole)
        if icon:
            image=icon.pixmap(560,315)
            if not image.isNull():
                ratio=max(box.width()/image.width(),box.height()/image.height())
                w,h=box.width()/ratio,box.height()/ratio
                painter.drawPixmap(box,image,QRectF((image.width()-w)/2,(image.height()-h)/2,w,h))
        shade=QLinearGradient(0,box.top(),0,box.bottom())
        shade.setColorAt(0,QColor(0,0,0,12))
        shade.setColorAt(.45,QColor(0,0,0,10))
        shade.setColorAt(1,QColor(3,6,12,215))
        painter.fillRect(box,shade)
        font=QFont("Segoe UI");font.setPixelSize(max(19,min(30,int(box.width()/12))));font.setBold(True)
        painter.setFont(font);painter.setPen(QColor("white"))
        name=index.data(Qt.ItemDataRole.DisplayRole)
        text=QFontMetrics(font).elidedText(name,Qt.TextElideMode.ElideRight,int(box.width()-32))
        painter.drawText(box.adjusted(17,8,-15,-13),Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignBottom,text)
        painter.restore()
        view = self.parent()
        hovered = bool(option.state & QStyle.StateFlag.State_MouseOver)
        selected = self.room.active is view and index == view.currentIndex()
        if hovered:
            painter.fillPath(path, QColor(220, 230, 242, 28))
        if self.timer.isActive() and (hovered or selected):
            pulse = (1 + cos(monotonic()*3.4)) / 2
            painter.setBrush(Qt.BrushStyle.NoBrush)
            for width, alpha in ((15,55),(10,115),(5,225)):
                painter.setPen(QPen(QColor(129,192,255,round(alpha*(0.55+0.45*pulse))),width))
                painter.drawRoundedRect(box,14,14)
        if view.hasFocus() and selected:
            painter.setPen(QPen(QColor("#f4f7ff"),3));painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(box.adjusted(-2,-2,2,2),16,16)
        if getattr(self.room, "move_source", None):
            source = index.data(Qt.ItemDataRole.UserRole) == self.room.move_source
            target = self.parent().hasFocus() and index == self.parent().currentIndex()
            if source or target:
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.setPen(QPen(QColor("#ffc85c" if source else "#72c5ff"), 4))
                painter.drawRoundedRect(box, 14, 14)
                label = "Moving" if source else "Place here"
                area = box.adjusted(10, 8, -8, -8)
                painter.drawText(area, Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft, label)
        badge = self.star_rect(option.rect)
        favorite = bool(index.data(Qt.ItemDataRole.UserRole + 1))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(12, 15, 22, 205))
        painter.drawEllipse(badge)
        font.setPixelSize(25)
        painter.setFont(font)
        painter.setPen(QColor("#ffd65c" if favorite else "#d1d4db"))
        painter.drawText(badge, Qt.AlignmentFlag.AlignCenter, "★" if favorite else "☆")
        painter.restore()
