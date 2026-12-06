"""Monochrome shortcut glyphs shared by Qt buttons and inline legends."""
from functools import lru_cache
from html import escape
from PyQt6.QtCore import Qt, QRectF, QBuffer, QIODevice
from PyQt6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPainterPath, QPixmap


@lru_cache(maxsize=256)
def glyph(label, device="pad"):
    font = QFont("Segoe UI")
    font.setBold(True)
    font.setPixelSize(13)
    face = device == "pad" and label in ("A","B","X","Y","×","○","□","△")
    text = {"Start":"≡","Options":"≡","View":"▣","D-pad":"✚"}.get(label,label) if device == "pad" else label
    width = 20 if face else max(20, QFontMetrics(font).horizontalAdvance(text) + 9)
    image = QPixmap(width*2,40)
    image.setDevicePixelRatio(2)
    image.fill(Qt.GlobalColor.transparent)
    p = QPainter(image)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor("#e1e8ee"))
    rect = QRectF(0,1,width,18)
    if device == "pad" and label == "D-pad":
        cross = QPainterPath()
        for i,(x,y) in enumerate(((7,0),(13,0),(13,6),(20,6),(20,13),(13,13),(13,20),(7,20),(7,13),(0,13),(0,6),(7,6))):
            if i == 0:
                cross.moveTo(x,y)
            else:
                cross.lineTo(x,y)
        cross.closeSubpath()
        p.drawPath(cross)
        text = ""
    elif device == "pad" and label == "View":
        from PyQt6.QtGui import QPen
        p.setPen(QPen(QColor("#e1e8ee"),2))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRect(QRectF(2,2,12,10))
        p.setBrush(QColor("#151921"))
        p.drawRect(QRectF(8,7,12,10))
        text = ""
    elif face:
        p.drawEllipse(rect)
    elif device == "pad" and label in ("L3","R3"):
        # Thumb cap and stem with the downward press arrow in the curved recess.
        p.drawRoundedRect(QRectF(3,7,width-6,8),4,4)
        p.drawRoundedRect(QRectF(7,12,width-14,8),2,2)
        arrow = QPainterPath()
        arrow.moveTo(width/2-4,1)
        arrow.lineTo(width/2+4,1)
        arrow.lineTo(width/2,5)
        arrow.closeSubpath()
        p.drawPath(arrow)
        rect = QRectF(0,7,width,12)
        font.setPixelSize(9)
    elif device == "pad" and label in ("LT","RT","L2","R2","ZL","ZR"):
        shoulder = QPainterPath()
        shoulder.moveTo(1,3)
        shoulder.quadTo(width/2,0,width-1,2)
        shoulder.lineTo(width-1,18)
        shoulder.quadTo(width/2,20,4,18)
        shoulder.quadTo(0,16,1,3)
        p.drawPath(shoulder)
    else:
        p.drawRoundedRect(rect,4,4)
    p.setFont(font)
    p.setPen(QColor("#16212b"))
    p.drawText(rect,Qt.AlignmentFlag.AlignCenter,text)
    p.end()
    return image


@lru_cache(maxsize=256)
def inline_icon(label, device):
    image = glyph(label, device)
    data = QBuffer()
    data.open(QIODevice.OpenModeFlag.WriteOnly)
    image.save(data,"PNG")
    encoded = bytes(data.data().toBase64()).decode("ascii")
    return f'<img width="{image.width()//2}" height="20" alt="{escape(label)}" src="data:image/png;base64,{encoded}">'


def legend(entries, device):
    return "&emsp;".join(f'{inline_icon(key,device)}&nbsp;{escape(action)}' for key,action in entries)

from PyQt6.QtWidgets import QWidget, QHBoxLayout, QLabel


class ShortcutStrip(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.entries = None
        self.row = QHBoxLayout(self)
        self.row.setContentsMargins(8,2,8,2)
        self.row.setSpacing(5)
        self.row.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)

    def set_hints(self, entries, device):
        signature = (tuple(entries), device)
        if signature == self.entries:
            return
        self.entries = signature
        while self.row.count():
            widget = self.row.takeAt(0).widget()
            if widget:
                widget.hide()
                widget.deleteLater()
        for i,(key, caption) in enumerate(entries):
            if i:
                self.row.addSpacing(9)
            for value in (glyph(key,device), caption):
                label = QLabel(self)
                label.setAlignment(Qt.AlignmentFlag.AlignCenter)
                if isinstance(value,str):
                    label.setText(value)
                else:
                    label.setPixmap(value)
                self.row.addWidget(label)
