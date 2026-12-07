"""Controller bindings shared by the layout editor and SDL input polling."""
from .shortcut_icons import glyph, inline_icon, ShortcutStrip
from .control_theme import MENU, SLIDERS
from PyQt6.QtGui import QIcon
from PyQt6.QtCore import QSize
import json
from pathlib import Path
from PyQt6.QtCore import Qt, QRectF, QPointF, QTimer, QElapsedTimer, QEvent
from PyQt6.QtGui import QColor, QPainter, QPainterPath, QPainterPathStroker, QPen, QFont, QTransform
from PyQt6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout,
    QFrame, QGridLayout, QHBoxLayout, QLabel, QMenu, QPushButton, QScrollArea, QSizePolicy, QSlider, QVBoxLayout, QWidget)

# SDL's standard game controller button order. Triggers use separate axis slots.
CONTROLS = {
    0: ("Tap A", "select"), 17: ("Hold A", "right_click"), 1: ("B", "back"), 2: ("X", "context"), 3: ("Y", "keyboard"),
    4: ("View", "toolbar"), 6: ("Menu", "settings"),
    7: ("Left stick click", "mute"), 8: ("Right stick click", "play_pause"),
    9: ("Left bumper", "quieter"), 10: ("Right bumper", "louder"),
    15: ("Left trigger", "rewind"), 16: ("Right trigger", "forward"),
    11: ("D-pad up", "navigate_up"), 12: ("D-pad down", "navigate_down"),
    13: ("D-pad left", "navigate_left"), 14: ("D-pad right", "navigate_right"),
}
ACTIONS = {"select":"Click pointer / open highlight", "back":"Back", "context":"Context menu",
           "keyboard":"On-screen keyboard", "toolbar":"Website toolbar", "settings":"Open settings", "fullscreen":"Fullscreen",
           "mute":"Mute", "captions":"Show first available captions", "quieter":"Volume down", "louder":"Volume up",
           "left_click":"Left click", "right_click":"Right click", "rewind":"Page up / seek backward",
           "forward":"Page down / seek forward", "play_pause":"Play / pause",
           "navigate_up":"Move up", "navigate_down":"Move down",
           "navigate_left":"Move left", "navigate_right":"Move right", "disabled":"Unassigned"}
KEYS = {"select":Qt.Key.Key_Space, "back":Qt.Key.Key_Escape, "fullscreen":Qt.Key.Key_F,
        "mute":Qt.Key.Key_M, "captions":Qt.Key.Key_C, "rewind":Qt.Key.Key_J, "forward":Qt.Key.Key_L,
        "play_pause":Qt.Key.Key_K, "navigate_up":Qt.Key.Key_Up, "navigate_down":Qt.Key.Key_Down,
        "navigate_left":Qt.Key.Key_Left, "navigate_right":Qt.Key.Key_Right}

def controller_family(pad):
    name = pad.get_name().casefold() if pad else ""
    if any(word in name for word in ("switch", "nintendo", "joy-con", "pro controller")):
        return "nintendo"
    if "xbox" not in name and any(word in name for word in
            ("playstation", "dualsense", "dualshock", "ps4", "ps5", "sony", "wireless controller")):
        return "playstation"
    return "xbox"


def button_labels(pad):
    family = controller_family(pad)
    labels = {0:"A",1:"B",2:"X",3:"Y",4:"View",6:"Start",7:"L3",8:"R3",
              9:"LB",10:"RB",15:"LT",16:"RT"}
    if family == "playstation":
        name = pad.get_name().casefold()
        view = "Create" if "dualsense" in name or "ps5" in name else "Share"
        labels.update({0:"×",1:"○",2:"□",3:"△",4:view,6:"Options",9:"L1",10:"R1",15:"L2",16:"R2"})
    elif family == "nintendo":
        labels.update({0:"B",1:"A",2:"Y",3:"X",4:"−",6:"+",9:"L",10:"R",15:"ZL",16:"ZR"})
    labels[17] = "Hold " + labels[0]
    labels.update({11:"↑",12:"↓",13:"←",14:"→"})
    return labels


class PadLayout:
    DEFAULT_DEADZONES = (23, 20)

    def __init__(self, path):
        self.path = Path(path)
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (ValueError, OSError):
            data = {}
        if not isinstance(data, dict):
            data = {}
        speed = data.get("cursor_percent", 100)
        self.speed = max(25, min(250, speed)) if type(speed) is int else 100
        self.left_deadzone, self.right_deadzone = (
            max(0, min(65, data[key])) if type(data.get(key)) is int else default
            for key, default in zip(("left_deadzone", "right_deadzone"), self.DEFAULT_DEADZONES)
        )
        self.bindings = {}
        for slot, (_, default) in CONTROLS.items():
            action = data.get(str(slot))
            if slot == 8 and action == "captions" and data.get("layout_revision", 1) == 1:
                action = default
            self.bindings[slot] = action if isinstance(action, str) and action in ACTIONS else default

    def save(self, speed, bindings, deadzones=None):
        left, right = (self.left_deadzone, self.right_deadzone) if deadzones is None else deadzones
        temp = self.path.with_suffix(".tmp")
        temp.write_text(json.dumps(dict(bindings, cursor_percent=speed, layout_revision=2,
                                        left_deadzone=left, right_deadzone=right), indent=2), encoding="utf-8")
        temp.replace(self.path)
        self.speed, self.bindings = speed, bindings
        self.left_deadzone, self.right_deadzone = left, right


class PadDiagram:
    points = {0:(219,79),1:(235,64),2:(203,64),3:(219,48),
              4:(119,62),6:(167,62),7:(73,64),8:(173,100),
              9:(76,29),10:(210,29),15:(76,21),16:(210,21),"dpad":(104,96)}

    @classmethod
    def point(cls, slot, family):
        if family == "playstation":
            return {4:(93,44), 6:(194,44), 7:(109,98), 8:(177,98), "dpad":(74,63)}.get(slot, cls.points[slot])
        if family == "nintendo":
            return {7:(81,64), 8:(177,97), "dpad":(115,95)}.get(slot, cls.points[slot])
        return cls.points[slot]

    @classmethod
    def control_shape(cls, slot, family):
        x, y = cls.point(slot, family)
        shape = QPainterPath()
        if slot == "dpad":
            shape.addRoundedRect(QRectF(x-13,y-4,26,8),2,2)
            arm = QPainterPath()
            arm.addRoundedRect(QRectF(x-4,y-13,8,26),2,2)
            return shape.united(arm)
        if slot in (15,16):
            shape.moveTo(-18,6)
            shape.cubicTo(-17,-2,-14,-10,-8,-11)
            shape.quadTo(1,-14,11,-10)
            shape.lineTo(14,5)
            shape.closeSubpath()
            return QTransform().translate(x,y).scale(-1 if slot == 16 else 1,1).map(shape)
        width, height = {7:(34,34),8:(34,34),9:(42,9),10:(42,9),
                         4:(33,12),6:(33,12)}.get(slot,(14,14))
        shape.addRoundedRect(QRectF(x-width/2,y-height/2,width,height),height/2,height/2)
        return shape

    @classmethod
    def draw_pad(cls, painter, labels, family, selected_slot=None):
        shell = QPainterPath(QPointF(63,29))
        shell.cubicTo(86,20,102,31,123,31)
        shell.lineTo(165,31)
        shell.cubicTo(199,31,207,18,228,32)
        if family == "nintendo":
            shell.cubicTo(254,43,274,109,260,132)
            shell.cubicTo(249,148,232,144,213,124)
        elif family == "playstation":
            shell.cubicTo(256,36,267,112,269,146)
            shell.cubicTo(259,170,242,155,213,124)
        else:
            shell.cubicTo(250,45,274,117,267,143)
            shell.cubicTo(258,170,235,150,213,124)
        shell.cubicTo(204,114,195,116,182,116)
        shell.lineTo(104,116)
        shell.cubicTo(82,116,79,120,64,138)
        if family == "nintendo":
            shell.cubicTo(44,152,25,142,19,128)
        else:
            shell.cubicTo(36,171,14,155,19,128)
        shell.cubicTo(22,98,37,42,63,29)
        painter.setPen(QPen(QColor("#b9cada"),2))
        painter.setBrush(QColor("#23364a"))
        painter.drawPath(shell)
        if family == "playstation":
            painter.setPen(QPen(QColor("#99abbc"),1))
            painter.setBrush(QColor("#182434"))
            painter.drawRoundedRect(QRectF(111,38,64,39),7,7)
        for slot in (15,16,9,10,7,8,4,6,0,1,2,3):
            x,y = cls.point(slot, family)
            selected = slot == selected_slot
            painter.setPen(QPen(QColor("#8fdefe" if selected else "#99abbc"),2 if selected else 1))
            painter.setBrush(QColor("#317aa2" if selected else "#132231"))
            shape = cls.control_shape(slot, family)
            painter.drawPath(shape)
            rect = shape.boundingRect()
            if slot in (7,8):
                painter.drawEllipse(rect.adjusted(4,4,-4,-4))
            label = "Menu" if slot == 6 and family == "xbox" else labels[slot]
            font = QFont("Segoe UI")
            font.setBold(True)
            font.setPixelSize(7 if slot in (4,6) else 8)
            painter.setFont(font)
            painter.setPen(QColor("#eef6fd"))
            painter.drawText(rect,Qt.AlignmentFlag.AlignCenter,label)
        x, y = cls.point("dpad", family)
        direction_selected = selected_slot in (11, 12, 13, 14, "dpad")
        painter.setPen(QPen(QColor("#8fdefe" if direction_selected else "#99abbc"),1))
        painter.setBrush(QColor("#317aa2" if direction_selected else "#132231"))
        painter.drawPath(cls.control_shape("dpad", family))
        direction_font = QFont("Segoe UI Symbol")
        direction_font.setPixelSize(5)
        painter.setFont(direction_font)
        for slot,dx,dy,arrow in ((13,-9,0,"◀"),(14,9,0,"▶"),(11,0,-9,"▲"),(12,0,9,"▼")):
            painter.setPen(QColor("#9ee7ff" if selected_slot == slot else "#eef6fd"))
            painter.drawText(QRectF(x+dx-3,y+dy-3,6,6),Qt.AlignmentFlag.AlignCenter,arrow)


class BindingCombo(QComboBox):
    """Use the same navigable menu as other Channelroom dropdowns."""

    def __init__(self):
        super().__init__()
        self.dropdown = None

    def showPopup(self):
        if self.dropdown or not self.count():
            return
        menu = QMenu(self)
        menu.setCursor(self.cursor())
        menu.setStyleSheet(MENU)
        menu.setMinimumWidth(self.width())
        active = None
        for index in range(self.count()):
            action = menu.addAction(self.itemText(index))
            action.setData(index)
            action.setCheckable(True)
            action.setChecked(index == self.currentIndex())
            if action.isChecked():
                active = action
        menu.triggered.connect(lambda action: self.setCurrentIndex(action.data()))

        def dismiss():
            self.dropdown = None
            menu.deleteLater()

        self.dropdown = menu
        menu.aboutToHide.connect(dismiss)
        menu.popup(self.mapToGlobal(self.rect().bottomLeft()))
        if active:
            menu.setActiveAction(active)

    def hidePopup(self):
        if self.dropdown:
            self.dropdown.close()
        super().hidePopup()


class ControllerGuideMap(QWidget):
    """Place binding labels around the pad and connect them to physical controls."""
    CALLOUTS = (
        ((15,),  (70, 15, 236, 55), "top", 15),
        ((9,),   (332, 15, 210, 55), "top", 9),
        ((10,),  (578, 15, 210, 55), "top", 10),
        ((16,),  (814, 15, 236, 55), "top", 16),
        ((4,),   (18, 118, 234, 63), "left", 4),
        (("left-stick", 7), (18, 211, 234, 91), "left", 7),
        ((11,12,13,14), (18, 327, 234, 139), "left", "dpad"),
        ((3,),   (870, 94, 232, 62), "right", 3),
        ((2,),   (870, 166, 232, 62), "right", 2),
        ((1,),   (870, 238, 232, 62), "right", 1),
        ((0,17), (870, 310, 232, 94), "right", 0),
        ((6,"guide"), (304, 426, 264, 90), "bottom", 6),
        (("right-stick",8), (598, 426, 318, 90), "bottom", 8),
    )
    PAD = QRectF(360, 132, 400, 250)

    def __init__(self, editable=False):
        super().__init__()
        self.setObjectName("controllerGuideMap")
        self.editable = editable
        if not editable:
            self.setMinimumSize(868, 463)
        self.setAccessibleName("Controller and button callouts")
        self.buttons = {}
        self.cards = []
        self.labels = button_labels(None)
        self.family = "xbox"
        self.active_slot = None
        self.hover_targets = {}
        for slots, geometry, side, anchor in self.CALLOUTS:
            card = QFrame(self)
            card.setObjectName("guideCallout")
            layout = QGridLayout(card)
            layout.setContentsMargins(9,5,9,5)
            layout.setHorizontalSpacing(7)
            layout.setVerticalSpacing(3)
            layout.setColumnStretch(1, 1)
            self.register_highlight(card, anchor)
            for row, slot in enumerate(slots):
                button = QLabel()
                action = BindingCombo() if editable and slot in CONTROLS else QLabel()
                button.setObjectName("buttonLabel")
                button.setWordWrap(not editable)
                if isinstance(action, QLabel):
                    action.setWordWrap(not editable)
                if editable:
                    action.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
                focus_slot = slot if slot in (11, 12, 13, 14) else anchor
                self.register_highlight(button, focus_slot)
                self.register_highlight(action, focus_slot)
                layout.addWidget(button, row, 0)
                layout.addWidget(action, row, 1)
                self.buttons[slot] = button, action
            self.cards.append((card, QRectF(*geometry), side, anchor))

    def register_highlight(self, widget, slot):
        self.hover_targets[widget] = slot
        widget.installEventFilter(self)

    def eventFilter(self, widget, event):
        if widget in self.hover_targets:
            if event.type() in (QEvent.Type.Enter, QEvent.Type.FocusIn):
                self.active_slot = self.hover_targets[widget]
                self.update()
            elif event.type() in (QEvent.Type.Leave, QEvent.Type.FocusOut):
                self.active_slot = self.hover_targets.get(self.focusWidget())
                self.update()
        return super().eventFilter(widget, event)

    def map_rect(self, rect):
        sx, sy = self.width()/1120, self.height()/530
        return QRectF(rect.x()*sx, rect.y()*sy, rect.width()*sx, rect.height()*sy)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        portrait = self.editable and self.width() < 740 and self.height() > self.width() * .7
        for card, bounds, _, _ in self.cards:
            rect = QRectF(bounds)
            if portrait:
                if rect.left() < 25:
                    rect.setWidth(330)
                elif rect.left() >= 870:
                    rect.setLeft(772)
            card.setGeometry(self.map_rect(rect).toAlignedRect())
        if self.editable:
            scale = min(1., self.width() / 715, self.height() / 350)
            padding = max(1, round(4 * scale))
            for card, _, _, _ in self.cards:
                layout = card.layout()
                spacing = max(0, padding - 2)
                layout.setContentsMargins(padding, padding, padding, padding)
                layout.setHorizontalSpacing(padding)
                layout.setVerticalSpacing(spacing)
                rows = layout.rowCount()
                row_height = max(9, min(26, (card.height() - 2 * padding - (rows - 1) * spacing) // rows))
                font = max(8, min(row_height - 3, round(14 * scale)))
                for row in range(rows):
                    button = layout.itemAtPosition(row, 0).widget()
                    action = layout.itemAtPosition(row, 1).widget()
                    button.setFixedHeight(min(row_height, max(14, round(20 * scale))))
                    button.setScaledContents(True)
                    button.setMaximumWidth(max(17, round(40 * scale)))
                    action.setFixedHeight(row_height)
                    action.setStyleSheet(f"font-size:{font}px; padding:0px 2px")

    @staticmethod
    def nearest_edge(shape, point):
        closest, distance = shape.boundingRect().center(), float("inf")
        for polygon in shape.toSubpathPolygons():
            for index in range(1, len(polygon)):
                start, end = polygon[index - 1], polygon[index]
                line = end - start
                length = QPointF.dotProduct(line, line)
                if not length:
                    continue
                fraction = max(0, min(1, QPointF.dotProduct(point - start, line) / length))
                candidate = start + line * fraction
                offset = candidate - point
                squared = QPointF.dotProduct(offset, offset)
                if squared < distance:
                    closest, distance = candidate, squared
        return closest

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.fillRect(self.rect(), QColor("#182434"))
        region = self.map_rect(self.PAD)
        scale = min(region.width()/286, region.height()/165)
        origin = region.center() - QPointF(286*scale/2, 165*scale/2)
        painter.save()
        painter.translate(origin)
        painter.scale(scale, scale)
        PadDiagram.draw_pad(painter, self.labels, self.family, self.active_slot)
        painter.restore()
        transform = QTransform().translate(origin.x(), origin.y()).scale(scale, scale)
        outlines = {slot: transform.map(PadDiagram.control_shape(slot, self.family)) for slot in PadDiagram.points}
        exclusion = QPainterPath()
        stroker = QPainterPathStroker()
        stroker.setWidth(1.5)
        for outline in outlines.values():
            exclusion = exclusion.united(outline).united(stroker.createStroke(outline))
        clip = QPainterPath()
        clip.addRect(QRectF(self.rect()))
        painter.setClipPath(clip.subtracted(exclusion))
        for card, _, side, slot in self.cards:
            bounds = QRectF(card.geometry())
            if side in ("left", "right"):
                source = QPointF(bounds.right() if side == "left" else bounds.left(), bounds.center().y())
                toward = 1 if side == "left" else -1
                bend = QPointF(source.x()+toward*20, source.y())
            else:
                source = QPointF(bounds.center().x(), bounds.bottom() if side == "top" else bounds.top())
                toward = 1 if side == "top" else -1
                bend = QPointF(source.x(), source.y()+toward*14)
            wire = QPainterPath(source)
            wire.lineTo(bend)
            wire.lineTo(self.nearest_edge(outlines[slot], bend))
            active = slot == self.active_slot or slot == "dpad" and self.active_slot in (11, 12, 13, 14)
            painter.setPen(QPen(QColor("#dcf5ff" if active else "#91bddb"), 3 if active else 1.6))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawPath(wire)


class ControllerGuide(QDialog):
    def __init__(self, manager, parent):
        super().__init__(parent)
        self.manager = manager
        self.setWindowTitle("Controller guide")
        self.setStyleSheet("""
            QDialog, QScrollArea, QWidget#controls {background:#121923;color:#edf0f8}
            QFrame#guideCallout {background:#25364a;border:1px solid #4d6782;border-radius:9px}
            QScrollArea {border:none}
            QLabel {color:#edf0f8;background:transparent;font:15px 'Segoe UI'}
            QLabel#buttonLabel {color:#adc4df;font-weight:600}
            QPushButton {background:#242b38;color:#edf0f8;border:1px solid #627490;
                border-radius:8px;padding:8px 18px;font:600 16px 'Segoe UI'}
            QPushButton:focus {border:2px solid #c8cdff}
        """)
        bounds = parent.screen().availableGeometry()
        self.resize(min(1160, bounds.width()-32), min(660, bounds.height()-48))
        page = QVBoxLayout(self)
        page.setContentsMargins(20, 16, 20, 16)
        heading = QLabel("Controller guide")
        heading.setStyleSheet("font:600 28px 'Segoe UI'")
        page.addWidget(heading)
        self.device = QLabel()
        page.addWidget(self.device)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        self.diagram = ControllerGuideMap()
        self.labels = self.diagram.buttons
        scroll.setWidget(self.diagram)
        page.addWidget(scroll, 1)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.reject)
        page.addWidget(buttons)
        buttons.button(QDialogButtonBox.StandardButton.Close).setFocus()
        self.snapshot = None
        timer = QTimer(self)
        timer.timeout.connect(self.refresh)
        timer.start(200)
        self.refresh()

    def refresh(self):
        pad = self.manager.joystick
        name = pad.get_name() if pad else "Xbox-style controller"
        current = self.manager.layout.bindings
        snapshot = name, tuple(current.items())
        if snapshot == self.snapshot:
            return
        self.snapshot = snapshot
        self.device.setText(name)
        labels = button_labels(pad)
        self.diagram.labels = labels
        self.diagram.family = controller_family(pad)
        self.diagram.update()
        for slot, (button, action) in self.labels.items():
            if slot in ("left-stick", "right-stick", "dpad"):
                label, meaning = {"left-stick":("Left stick", "Move pointer"),
                                  "right-stick":("Right stick", "Scroll"),
                                  "dpad":("D-pad", "Move selection")}[slot]
                button.setText(label)
                action.setText(meaning)
                continue
            if slot == "guide":
                button.setText("Hold " + labels[6])
                action.setText("Toggle controller guide")
                continue
            label = labels[slot]
            if slot in (0, 6):
                label = "Tap " + label
            button.setText(label)
            action.setText(ACTIONS[current.get(slot, CONTROLS[slot][1])])


class ControllerLayoutDialog(QDialog):
    def __init__(self, launcher, owner=None):
        super().__init__(owner or launcher)
        self.setWindowTitle("Controller layout")
        self.setCursor(launcher.cursor())
        manager = launcher.joystick_manager
        profile = manager.layout
        bounds = launcher.screen().availableGeometry()
        self.resize(min(1350,bounds.width()-24),min(780,bounds.height()-54))
        self.setStyleSheet("""
            QDialog {background:#10151b;color:#eef4fc}
            QLabel {color:#edf3fb;background:transparent;font: 14px "Segoe UI"}
            QFrame#guideCallout {background:#25364a;border:1px solid #4d6782;border-radius:9px}
            QFrame#guideCallout:hover {border-color:#91bddb}
            QComboBox,QPushButton {background:#202830;color:#edf3fb;border:1px solid #36414b;
                padding:5px 8px;border-radius:3px}
            QComboBox:focus,QPushButton:focus {border:2px solid #f0f5fb}
        """)
        page = QVBoxLayout(self)
        page.setContentsMargins(16,10,16,10)
        page.setSpacing(5)
        heading = QLabel("Controller layout")
        heading.setStyleSheet("font:600 24px 'Segoe UI';")
        page.addWidget(heading)
        self.device_name = QLabel()
        self.device_name.setStyleSheet("color:#adc4df;font:600 16px 'Segoe UI'")
        page.addWidget(self.device_name)
        picture = self.diagram = ControllerGuideMap(editable=True)
        page.addWidget(picture, 1)
        tuning = QHBoxLayout()
        page.addLayout(tuning)
        speed = QSlider(Qt.Orientation.Horizontal)
        speed.setStyleSheet(SLIDERS)
        speed.setRange(25,250)
        speed.setValue(profile.speed)
        value = QLabel(f"Cursor speed   {speed.value()}%")
        speed.valueChanged.connect(lambda n:value.setText(f"Cursor speed   {n}%"))
        tuning.addWidget(value)
        tuning.addWidget(speed, 1)
        tester = QPushButton("Test controller")
        tester.clicked.connect(lambda: ControllerInputDialog(self, manager).open())
        tuning.addWidget(tester)
        meter = QTimer(self)
        meter.start(200)
        combos = self.combos = {}
        from PyQt6.QtCore import QObject

        class BindingFocus(QObject):
            def eventFilter(self, obj, event):
                directions = {Qt.Key.Key_Left: (-1, 0), Qt.Key.Key_Right: (1, 0),
                              Qt.Key.Key_Up: (0, -1), Qt.Key.Key_Down: (0, 1)}
                if event.type() != QEvent.Type.KeyPress or event.key() not in directions or obj.dropdown:
                    return False
                dx, dy = directions[event.key()]
                origin = obj.mapTo(picture, obj.rect().center())
                nearby = []
                for combo in combos.values():
                    point = combo.mapTo(picture, combo.rect().center()) - origin
                    ahead = dx * point.x() + dy * point.y()
                    sideways = abs(dy * point.x() - dx * point.y())
                    if ahead > 0 and ahead >= sideways / 3:
                        nearby.append((ahead + sideways * 2, combo))
                if nearby:
                    target = min(nearby, key=lambda candidate: candidate[0])[1]
                    target.setFocus()
                elif dy > 0:
                    speed.setFocus()
                return True

        self.binding_focus = BindingFocus(self)
        for slot in CONTROLS:
            _, combo = picture.buttons[slot]
            for action, description in ACTIONS.items():
                combo.addItem(description, action)
            combo.setCurrentIndex(combo.findData(profile.bindings[slot]))
            combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
            combo.currentTextChanged.connect(combo.setToolTip)
            combo.setToolTip(combo.currentText())
            combo.installEventFilter(self.binding_focus)
            combos[slot] = combo
        recovery = QLabel()
        device_snapshot = None

        def refresh_device():
            nonlocal device_snapshot
            pad = manager.joystick
            name = pad.get_name() if pad else "Xbox-style layout"
            family = controller_family(pad)
            if (name, family) == device_snapshot:
                return
            device_snapshot = (name, family)
            picture.family = family
            picture.labels = labels = button_labels(pad)
            self.device_name.setText(name)
            for slot, (badge, action) in picture.buttons.items():
                label = labels.get(slot)
                if label:
                    badge.setPixmap(glyph(label))
                    badge.setAccessibleName(label)
                    badge.setToolTip(label)
                    action.setAccessibleName(label)
                else:
                    label, meaning = {"left-stick": ("L stick", "Move pointer"), "right-stick": ("R stick", "Scroll"),
                                      "dpad": ("D-pad", "Move selection"),
                                      "guide": ("Hold " + labels[6], "Controller guide")}[slot]
                    badge.setPixmap(glyph(label))
                    badge.setAccessibleName(label)
                    action.setText(meaning)
            modifier = "Menu" if family == "xbox" else labels[6]
            recovery.setText(f"Hold {labels[4]} + {modifier} for 3 seconds to restore the default controller layout.")
            picture.update()

        meter.timeout.connect(refresh_device)
        refresh_device()
        recovery.setWordWrap(True)
        recovery.setStyleSheet("color:#acbed1")
        page.addWidget(recovery)
        footer = QDialogButtonBox(QDialogButtonBox.StandardButton.Close | QDialogButtonBox.StandardButton.Apply)
        reset = footer.addButton("Restore defaults",QDialogButtonBox.ButtonRole.ResetRole)
        saved_status = QLabel()
        saved_status.hide()
        page.addWidget(saved_status)
        def defaults():
            speed.setValue(100)
            for slot, combo in combos.items():
                combo.setCurrentIndex(combo.findData(CONTROLS[slot][1]))
        def apply():
            from PyQt6.QtWidgets import QMessageBox
            old_speed, old_bindings = profile.speed, profile.bindings
            candidate = {slot:c.currentData() for slot,c in combos.items()}
            profile.speed, profile.bindings = speed.value(), candidate
            prompt = QMessageBox(self)
            prompt.setCursor(self.cursor())
            self.trial = prompt
            prompt.setWindowTitle("Test controller layout")
            keep = prompt.addButton("Confirm changes?", QMessageBox.ButtonRole.AcceptRole)
            undo = prompt.addButton("Revert", QMessageBox.ButtonRole.RejectRole)
            prompt.setDefaultButton(keep)
            prompt.setEscapeButton(undo)
            elapsed = QElapsedTimer()
            elapsed.start()
            timer = QTimer(prompt)
            def tick():
                remaining = 15 - elapsed.elapsed() // 1000
                if remaining <= 0:
                    prompt.reject()
                else:
                    prompt.setText(f"Test the layout. Changes revert in {remaining} seconds.")
            def finish():
                timer.stop()
                self.trial = None
                profile.speed, profile.bindings = old_speed, old_bindings
                if prompt.clickedButton() is keep:
                    try:
                        profile.save(speed.value(), candidate)
                    except OSError as exc:
                        QMessageBox.warning(self, "Save controller layout", str(exc))
                    else:
                        saved_status.setText("Controller layout saved")
                        saved_status.show()
                        footer.button(QDialogButtonBox.StandardButton.Apply).setFocus()
                else:
                    speed.setValue(old_speed)
                    for slot,combo in combos.items():
                        combo.setCurrentIndex(combo.findData(old_bindings[slot]))
                prompt.deleteLater()
            timer.timeout.connect(tick)
            prompt.finished.connect(finish)
            tick()
            timer.start(200)
            prompt.open()
            keep.setFocus()
        reset.clicked.connect(defaults)
        footer.button(QDialogButtonBox.StandardButton.Apply).clicked.connect(apply)
        footer.rejected.connect(self.reject)
        page.addWidget(footer)
        class EndFocus(QObject):
            def eventFilter(self, obj, event):
                if event.type() == QEvent.Type.KeyPress:
                    key = event.key()
                    if key == Qt.Key.Key_Up:
                        if obj is speed:
                            list(combos.values())[-1].setFocus()
                        else:
                            (speed if obj is tester else tester).setFocus()
                        return True
                    if key == Qt.Key.Key_Down:
                        if obj is speed:
                            tester.setFocus()
                        else:
                            footer.button(QDialogButtonBox.StandardButton.Apply).setFocus()
                        return True
                    if obj is tester and key == Qt.Key.Key_Left:
                        speed.setFocus()
                        return True
                    if obj in footer.buttons() and key in (Qt.Key.Key_Left, Qt.Key.Key_Right):
                        buttons = footer.buttons()
                        step = 1 if key == Qt.Key.Key_Right else -1
                        buttons[(buttons.index(obj) + step) % len(buttons)].setFocus()
                        return True
                return False
        self.end_focus = EndFocus(self)
        for control in [speed, tester, *footer.buttons()]:
            control.installEventFilter(self.end_focus)
        next(iter(combos.values())).setFocus()


class StickTest(QWidget):
    def __init__(self, deadzone):
        super().__init__()
        self.deadzone = deadzone
        self.raw = (0, 0)
        self.filtered = (0, 0)
        self.setMinimumSize(150, 150)

    def paintEvent(self, event):
        from math import hypot
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        center = QRectF(self.rect()).center()
        radius = min(self.width(), self.height()) / 2 - 12
        painter.setPen(QPen(QColor("#59728a"), 1.5))
        painter.setBrush(QColor("#142434"))
        painter.drawEllipse(center, radius, radius)
        zone = radius * self.deadzone / 100
        if zone:
            painter.setBrush(QColor("#304b63"))
            painter.drawEllipse(center, zone, zone)
        x, y = self.raw
        magnitude = max(1, hypot(x, y))
        painter.setPen(QPen(QColor("#ffffff"), 2))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawEllipse(center + QPointF(x, y) * (radius / magnitude), 7, 7)
        x, y = self.filtered
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#6bdbff"))
        painter.drawEllipse(center + QPointF(x, y) * radius, 4, 4)


class ControllerInputDialog(QDialog):
    def __init__(self, parent, manager):
        super().__init__(parent)
        self.setWindowTitle("Controller input test")
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setProperty("controllerInputTest", True)
        self.setCursor(manager.parent.cursor())
        self.resize(570, 500)
        self.manager = manager
        self.device = None
        self.exit_hold = QElapsedTimer()
        self.repeat_clock = QElapsedTimer()
        self.repeat_direction = None
        self.accepts_input = False
        layout = QVBoxLayout(self)
        self.name = QLabel("Connect a controller to test")
        self.name.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(self.name)
        layout.addWidget(QLabel("White ring · raw stick   •   Blue dot · filtered stick"))
        row = QHBoxLayout()
        layout.addLayout(row, 1)
        self.sticks = []
        self.sliders = []
        zones = manager.layout.left_deadzone, manager.layout.right_deadzone
        for name, zone in zip(("Left stick", "Right stick"), zones):
            column = QVBoxLayout()
            row.addLayout(column, 1)
            title = QLabel(f"{name} · {zone}% deadzone")
            column.addWidget(title)
            stick = StickTest(zone)
            readout = QLabel("Raw 0% · Filtered 0%")
            column.addWidget(stick, 1)
            column.addWidget(readout)
            slider = QSlider(Qt.Orientation.Horizontal)
            slider.setRange(0, 65)
            slider.setValue(zone)
            slider.setAccessibleName(f"{name} deadzone")
            slider.setStyleSheet(SLIDERS)
            def adjust(value, name=name, title=title, stick=stick, readout=readout):
                stick.deadzone = value
                title.setText(f"{name} · {value}% deadzone")
                self.update_stick(stick, readout, stick.raw)
                stick.update()
                self.status.clear()
            slider.valueChanged.connect(adjust)
            column.addWidget(slider)
            self.sliders.append(slider)
            self.sticks.append((stick, readout))
        grid = QGridLayout()
        layout.addLayout(grid)
        self.buttons = {}
        for index, slot in enumerate(slot for slot in CONTROLS if slot != 17):
            label = QLabel()
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            label.setMinimumHeight(27)
            grid.addWidget(label, index // 7, index % 7)
            self.buttons[slot] = label
        footer = QHBoxLayout()
        self.save_button = QPushButton("Save deadzones")
        self.save_button.clicked.connect(self.save_deadzones)
        footer.addWidget(self.save_button)
        self.reset_button = QPushButton("Restore defaults")
        self.reset_button.clicked.connect(self.reset_deadzones)
        footer.addWidget(self.reset_button)
        self.status = QLabel()
        footer.addWidget(self.status)
        footer.addStretch()
        self.hint = QLabel()
        footer.addWidget(self.hint)
        self.close_button = QPushButton("Close")
        self.close_button.clicked.connect(self.reject)
        footer.addWidget(self.close_button)
        layout.addLayout(footer)
        self.sliders[0].setFocus()
        self.refresh_timer = QTimer(self)
        self.refresh_timer.timeout.connect(self.refresh_device)
        self.refresh_timer.start(200)
        self.refresh_device()

    def refresh_device(self):
        pad = self.manager.joystick
        if pad is self.device and self.buttons[0].text():
            return
        self.device = pad
        labels = button_labels(pad)
        family = {"xbox": "Xbox-style", "playstation": "PlayStation", "nintendo": "Nintendo"}
        self.name.setText(f"{pad.get_name()} · {family[controller_family(pad)]}" if pad else "Connect a controller to test")
        self.hint.setText(f"Hold {inline_icon(labels[1], 'pad')}")
        self.hint.setAccessibleName(f"Hold {labels[1]} to close")
        for slot, label in self.buttons.items():
            label.setText(labels[slot])
            label.setStyleSheet("background: #253347; border-radius: 6px;")
        if not pad:
            for stick, readout in self.sticks:
                stick.raw = stick.filtered = (0, 0)
                stick.update()
                readout.setText("Raw 0% · Filtered 0%")
        self.pressed = set()
        self.accepts_input = False
        self.repeat_direction = None
        self.exit_hold.invalidate()

    @staticmethod
    def update_stick(stick, readout, raw):
        from math import hypot
        from .joystick_manager import adjusted_stick
        filtered = adjusted_stick(*raw, stick.deadzone)
        if (raw, filtered) != (stick.raw, stick.filtered):
            stick.raw, stick.filtered = raw, filtered
            stick.update()
            readout.setText(f"Raw {min(100, round(hypot(*raw) * 100))}% · Filtered {round(hypot(*filtered) * 100)}%")

    def save_deadzones(self):
        profile = self.manager.layout
        try:
            profile.save(profile.speed, profile.bindings, tuple(slider.value() for slider in self.sliders))
        except OSError:
            self.status.setText("Couldn’t save")
        else:
            self.status.setText("Saved")

    def reset_deadzones(self):
        for slider, default in zip(self.sliders, self.manager.layout.DEFAULT_DEADZONES):
            slider.setValue(default)

    def sample(self, axes, pressed):
        self.refresh_device()
        for (stick, readout), raw in zip(self.sticks, axes):
            self.update_stick(stick, readout, raw)
        for slot in pressed ^ self.pressed:
            if slot in self.buttons:
                self.buttons[slot].setStyleSheet(
                    "background: #32688d; border: 1px solid #85dcff; border-radius: 6px;"
                    if slot in pressed else "background: #253347; border-radius: 6px;")
        first = pressed - self.pressed
        self.pressed = pressed
        if not self.accepts_input:
            self.accepts_input = not pressed.intersection((0, 1, 11, 12, 13, 14))
            return
        if 1 not in pressed:
            self.exit_hold.invalidate()
        elif not self.exit_hold.isValid():
            self.exit_hold.start()
        elif self.exit_hold.elapsed() >= 850:
            self.reject()
            return
        target = self.focusWidget()
        controls = [*self.sliders, self.save_button, self.reset_button, self.close_button]
        direction = next((slot for slot in (11, 12, 13, 14) if slot in pressed), None)
        if direction != self.repeat_direction:
            self.repeat_direction = direction
            self.repeat_clock.start()
            self.repeat_delay = 350
        elif direction is not None and self.repeat_clock.elapsed() >= self.repeat_delay:
            first.add(direction)
            self.repeat_clock.restart()
            self.repeat_delay = 85
        if direction in first:
            offset = -1 if direction in (11, 13) else 1
            if target in self.sliders and direction in (13, 14):
                target.setValue(target.value() + offset)
            elif direction in (11, 12) or isinstance(target, QPushButton):
                index = controls.index(target) if target in controls else 0
                controls[(index + offset) % len(controls)].setFocus()
        if 0 in first and isinstance(target, QPushButton):
            target.click()


# Physical SDL slots serve as typing shortcuts only while the keyboard is visible.
TYPING_SHORTCUTS = {
    0: ("A", "select"), 1: ("B", "Close"), 2: ("X", "Backspace"),
    3: ("Y", "Close"), 6: ("Start", "Enter"), 7: ("L3", "Caps"),
    9: ("LB", "←"), 10: ("RB", "→"), 15: ("LT", "Shift"), 16: ("RT", "Space"),
}


class KeyboardKey(QPushButton):
    """Draw the two legends directly so punctuation lines up at every scale."""
    def mouseMoveEvent(self, event):
        self.hover_key()
        super().mouseMoveEvent(event)

    def enterEvent(self, event):
        self.hover_key()
        super().enterEvent(event)

    def paintEvent(self, event):
        if not getattr(self, "alternate", ""):
            super().paintEvent(event)
            return
        painter = QPainter(self)
        selected = self.isChecked()
        painter.fillRect(self.rect(), QColor("#ffffff" if selected else "#0d141b"))
        painter.setPen(QColor("#13191e" if selected else "#ffffff"))
        font = self.font()
        font.setPixelSize(max(10, self.height() // 3))
        painter.setFont(font)
        painter.drawText(self.rect().adjusted(0,self.height()//3,0,0), Qt.AlignmentFlag.AlignCenter,self.text().replace("&&","&"))
        font.setPixelSize(max(8,self.height()//4))
        painter.setFont(font)
        painter.setPen(QColor("#49515b" if selected else "#aab4bd"))
        painter.drawText(self.rect().adjusted(0,0,0,-self.height()//2),Qt.AlignmentFlag.AlignCenter,self.alternate)


class ControllerKeyboard(QWidget):
    """A non-activating tool window keeps the caret in the original editor."""
    SUGGESTION_KEYS = ("Suggestion 1", "Suggestion 2", "Suggestion 3")
    ROWS = (
        (*SUGGESTION_KEYS, "Numpad", "Move", "Size", "Close"),
        (chr(96), *"1234567890-=", "Backspace"),
        ("Tab", *"qwertyuiop[]", chr(92)),
        ("Caps", *"asdfghjkl;'", "Enter"),
        ("Shift", *"zxcvbnm,./", "Shift"),
        ("Ctrl","Alt","Space","←","→","Clear",".com","@gmail.com"),
    )
    NUMPAD = ((), ("7","8","9"), ("4","5","6"), ("1","2","3"), ("0",".","Enter"), ("+","-","/"))
    SHIFTED = dict(zip(chr(96)+"1234567890-=[]"+chr(92)+";',./",
                       '~!@#$%^&*()_+{}|:"<>?'))
    SPECIAL = {"Esc":"Escape","Backspace":"Backspace","Tab":"Tab","Enter":"Return",
               "PrtSc":"Print","ScrLk":"ScrollLock","Pause":"Pause","Ins":"Insert",
               "Home":"Home","PgUp":"PageUp","Del":"Delete","End":"End","PgDn":"PageDown",
               "Menu":"Menu","←":"Left","↑":"Up","↓":"Down","→":"Right"}

    def __init__(self, room, target, native):
        from PyQt6.QtCore import QPoint
        super().__init__(target.window(), Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint |
                        Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.room, self.target, self.native = room, target, native
        self.row, self.column = 1, 0
        from .keyboard_prediction import lookup
        self.prediction = lookup(room.assets / "prediction")
        self.native_prefix = None
        self.retain_text_focus = False
        self.suggested = []
        titles = [record.get("title", "") for record in room.history]
        titles.extend(title for entries in room.watchlists.lists.values() for title in entries.values())
        titles.extend(entry.get("name", "") for entry in room.apps.values())
        self.suggestion_words = list(dict.fromkeys(word for word in titles if isinstance(word, str) and word.strip()))
        self.modifiers = set()
        self.caps = self.moving = False
        self.drag_offset = None
        self.setObjectName("controllerKeyboard")
        self.keyboard_style = """
            QWidget#controllerKeyboard {background:#262c34;border:none;}
            QLabel {color:#dbe8f4;background:transparent;font:600 15px 'Segoe UI'}
            QPushButton {color:#f3f7fc;background:#0d141b;border:none;
                         border-radius:0px;padding:1px;font:15px 'Segoe UI'}
            QPushButton:checked {background:#ffffff;color:#111820;border:none}
            QCheckBox {color:#dbe8f4;font:12px 'Segoe UI';spacing:4px;padding:2px;border:1px solid transparent}
            QCheckBox[padFocused="true"] {border-color:#d1e3ff;border-radius:4px}
        """
        layout = QVBoxLayout(self)
        layout.setContentsMargins(9,7,9,9)
        layout.setSpacing(3)
        self.heading = ShortcutStrip(self)
        self.heading.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.heading.hide()
        self.main_rows, self.pad_rows, self.pad_sections = [], [], []
        for r, keys in enumerate(self.ROWS):
            line = QHBoxLayout()
            line.setSpacing(3)
            layout.addLayout(line)
            buttons = []
            for label in keys:
                if label == "Numpad":
                    button = self.numpad_toggle = QCheckBox("Numpad")
                    button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
                    button.setToolTip("Show or hide the numeric keypad")
                    button.setChecked(getattr(room, "keyboard_numpad", False))
                    line.addWidget(button)
                    buttons.append(button)
                    continue
                button = KeyboardKey(label)
                if len(label)>1 or label in ("←","→"):
                    button.setStyleSheet("QPushButton {background:#06090d;} QPushButton:checked {background:white;color:#101820;}")
                button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
                button.setCheckable(True)
                button.setMinimumWidth(0)
                c = len(buttons)
                button.setMouseTracking(True)
                button.hover_key = lambda r=r,c=c:self.highlight(r,c)
                if label == "Backspace":
                    self.backspace_button = button
                    button.pressed.connect(lambda: self.hold_backspace("mouse", True))
                    button.released.connect(lambda: self.hold_backspace("mouse", False))
                else:
                    button.clicked.connect(lambda checked=False,r=r,c=c:self.press(r,c))
                if label in ("←","→","↑","↓"):
                    hint = {"←":"left","→":"right","↑":"up","↓":"down"}[label]
                    button.setToolTip(f"Move text cursor {hint}")
                    button.setAccessibleName(f"Cursor {hint}")
                if label == "Clear":
                    button.setToolTip("Clear the current text field")
                if label == "Size":
                    self.size_button = button
                    button.setAccessibleName("Resize keyboard")
                    button.setToolTip("Resize keyboard")
                width = 4 if label in self.SUGGESTION_KEYS else {
                    "Space":5,"@gmail.com":4,".com":2,"Backspace":3,"Enter":3,"Shift":2,"Caps":2}.get(label,1)
                line.addWidget(button,width)
                buttons.append(button)
            self.main_rows.append(buttons)
            pad = QWidget(self)
            row_pad = QHBoxLayout(pad)
            row_pad.setContentsMargins(5,0,0,0)
            row_pad.setSpacing(3)
            digits = []
            for label in self.NUMPAD[r]:
                button = KeyboardKey("↵" if label == "Enter" else label)
                button.setAccessibleName(f"Numpad {label}")
                button.setCheckable(True)
                button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
                button.setMouseTracking(True)
                c = len(buttons) + len(digits)
                button.hover_key = lambda r=r,c=c: self.highlight(r, c)
                button.clicked.connect(lambda checked=False,r=r,c=c: self.press(r, c))
                row_pad.addWidget(button, 1)
                digits.append(button)
            line.addWidget(pad)
            self.pad_rows.append(digits)
            self.pad_sections.append(pad)
        self.update_numpad_rows(self.numpad_toggle.isChecked())
        self.numpad_toggle.toggled.connect(self.toggle_numpad)
        bounds = room.screen().availableGeometry()
        self.apply_size(room.keyboard_size)
        pos = getattr(room, "keyboard_position", None)
        self.place(pos if pos is not None else QPoint(bounds.center().x()-self.width()//2,
                                                      bounds.bottom()-self.height()-18))
        self.backspace_holds = set()
        self.backspace_timer = QTimer(self)
        self.backspace_timer.timeout.connect(self.repeat_backspace)
        self.refresh()
        self.suggestion_timer = QTimer(self)
        self.suggestion_timer.timeout.connect(self.refresh_suggestions)
        self.suggestion_timer.start(150)

    def apply_size(self, level):
        import re
        factor = (0.80,1.0,1.20)[level-1]
        def px(value):
            return max(1,round(value*factor))
        self.setStyleSheet(re.sub(r"(\d+)px",lambda m:f"{px(int(m[1]))}px",self.keyboard_style))
        layout = self.layout()
        layout.setContentsMargins(px(2),px(2),px(2),px(2))
        layout.setSpacing(px(2))
        for r,buttons in enumerate(self.rows):
            layout.itemAt(r).layout().setSpacing(px(2))
            for button in buttons:
                button.setFixedHeight(px(26 if button is self.numpad_toggle else 42))
        for pad in self.pad_sections:
            pad.setFixedWidth(px(148))
        self.size_button.setText(f"Size {level}")
        for button in self.rows[0][-3:]:
            button.setFixedWidth(px(72))
        bounds = self.room.screen().availableGeometry()
        self.setFixedSize(min(bounds.width(),px(830 + (148 if self.numpad_toggle.isChecked() else 0))),px(266))
        layout.activate()

    def update_numpad_rows(self, visible):
        self.rows = [main + extra if visible else main for main, extra in zip(self.main_rows, self.pad_rows)]
        for section in self.pad_sections:
            section.setVisible(visible)
        self.column = min(self.column, len(self.rows[self.row])-1)

    def toggle_numpad(self, visible):
        self.room.keyboard_numpad = visible
        self.update_numpad_rows(visible)
        self.apply_size(self.room.keyboard_size)
        self.place(self.pos())
        self.refresh()

    def place(self, point):
        from PyQt6.QtCore import QPoint
        bounds = self.room.screen().availableGeometry()
        pos = QPoint(max(bounds.left(), min(point.x(), bounds.right()-self.width()+1)),
                     max(bounds.top(), min(point.y(), bounds.bottom()-self.height()+1)))
        self.move(pos)
        self.room.keyboard_position = pos

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.drag_offset = event.globalPosition().toPoint()-self.pos()

    def mouseMoveEvent(self, event):
        if self.drag_offset is not None and event.buttons() & Qt.MouseButton.LeftButton:
            self.place(event.globalPosition().toPoint()-self.drag_offset)

    def mouseReleaseEvent(self, event):
        self.drag_offset = None

    def refresh(self):
        manager = self.room.launcher.joystick_manager
        labels = button_labels(manager.joystick)
        pad = manager.input_device == "pad" and manager.joystick
        for r, buttons in enumerate(self.main_rows):
            for c, button in enumerate(buttons):
                key = self.ROWS[r][c]
                if key == "Numpad":
                    focused = (r,c) == (self.row,self.column)
                    if button.property("padFocused") != focused:
                        button.setProperty("padFocused", focused)
                        button.style().unpolish(button)
                        button.style().polish(button)
                    continue
                if key != "Size" and key not in self.SUGGESTION_KEYS:
                    caption = self.character(key) if len(key)==1 else key
                    alternate = self.SHIFTED.get(key,"")
                    button.alternate = key if alternate and caption == alternate else alternate
                    hints = [labels[slot] for slot, (_, action) in TYPING_SHORTCUTS.items() if action==key]
                    if hints:
                        icon = glyph(hints[0]) if pad else None
                        button.setIcon(QIcon(icon) if icon else QIcon())
                        if icon:
                            button.setIconSize(QSize(max(12,icon.width()*button.height()//100),max(12,button.height()//3)))
                        button.setToolTip(caption + " · " + " / ".join(hints))
                    button.setText(caption.replace("&","&&"))
                button.setChecked((r,c)==(self.row,self.column) or key in self.modifiers or key=="Caps" and self.caps)
        for r, buttons in enumerate(self.pad_rows):
            for c, button in enumerate(buttons, start=len(self.main_rows[r])):
                button.setChecked((r,c) == (self.row,self.column))
        self.refresh_suggestions()
        self.heading.setGeometry(self.rows[-1][2].geometry())
        self.heading.setStyleSheet("background:#06090d;color:white")
        self.heading.set_hints([("D-pad","Move"),(labels[0],"Done")], "pad")
        self.heading.setVisible(self.moving)
        if self.moving:
            self.heading.raise_()

    def suggestion_prefix(self):
        from PyQt6 import sip
        from PyQt6.QtWidgets import QLineEdit, QPlainTextEdit, QTextEdit
        if self.native:
            return self.native_prefix
        if sip.isdeleted(self.target):
            return None
        if isinstance(self.target, QLineEdit):
            if self.target.echoMode() == QLineEdit.EchoMode.Normal and not self.target.hasSelectedText():
                return self.target.text()[:self.target.cursorPosition()]
        elif isinstance(self.target, (QPlainTextEdit, QTextEdit)):
            cursor = self.target.textCursor()
            if not cursor.hasSelection():
                return self.target.toPlainText()[:cursor.position()]
        return None

    def refresh_suggestions(self):
        from .keyboard_prediction import suggestions
        prefix = self.suggestion_prefix()
        ready = self.prediction.done()
        state = prefix, ready
        if getattr(self, "last_suggestion_state", None) == state:
            return
        self.last_suggestion_state = state
        model = None
        if ready:
            try:
                model = self.prediction.result()
            except (ValueError, OSError):
                pass
        self.suggested = suggestions(prefix, self.suggestion_words, model, len(self.SUGGESTION_KEYS))
        for index, button in enumerate(self.rows[0][:len(self.SUGGESTION_KEYS)]):
            value = self.suggested[index][0] if index < len(self.suggested) else ""
            text = button.fontMetrics().elidedText(value, Qt.TextElideMode.ElideRight, max(15, button.width()-10))
            button.setText(text.replace("&", "&&"))
            button.setToolTip(value)
            button.setEnabled(bool(value))

    def highlight(self, row, column):
        if self.moving or (row,column) == (self.row,self.column):
            return
        self.row,self.column = row,column
        self.room.launcher.sound_manager.play("keyboard")
        self.refresh()

    def shortcut(self, action):
        if action == "Close":
            self.close()
        elif action == "select":
            self.navigate(Qt.Key.Key_Space)
        elif not self.moving:
            # Keep the current letter highlighted after a shortcut.
            position = self.row,self.column
            for row,keys in enumerate(self.ROWS):
                if action in keys:
                    self.press(row,keys.index(action))
                    break
            self.row,self.column = position
            self.refresh()

    def navigate(self, key):
        from PyQt6.QtCore import QPoint
        delta = {Qt.Key.Key_Left:(-1,0),Qt.Key.Key_Right:(1,0),
                 Qt.Key.Key_Up:(0,-1),Qt.Key.Key_Down:(0,1)}
        if key in delta:
            dx,dy = delta[key]
            if self.moving:
                self.place(self.pos()+QPoint(24*dx,24*dy))
            else:
                row = max(0,min(len(self.rows)-1,self.row+dy))
                column = max(0,min(len(self.rows[row])-1,self.column+dx))
                if row != self.row:
                    selected = self.rows[self.row][self.column]
                    x = selected.mapTo(self, selected.rect().center()).x()
                    def distance(i):
                        button = self.rows[row][i]
                        rect = button.rect().translated(button.mapTo(self, QPoint()))
                        return max(rect.left()-x, x-rect.right(), 0), abs(rect.center().x()-x)
                    enabled = [i for i, button in enumerate(self.rows[row]) if button.isEnabled()]
                    if enabled:
                        column = min(enabled, key=distance)
                elif dx:
                    while 0 <= column+dx < len(self.rows[row]) and not self.rows[row][column].isEnabled():
                        column += dx
                    if not self.rows[row][column].isEnabled():
                        column = self.column
                self.highlight(row,column)
        elif key == Qt.Key.Key_Space:
            self.press(self.row,self.column)
        elif key in (Qt.Key.Key_Escape, "keyboard"):
            self.close()

    def press(self, row, column):
        self.room.launcher.sound_manager.play("keyboard")
        self.row,self.column = row,column
        extra = column >= len(self.ROWS[row])
        label = self.NUMPAD[row][column-len(self.ROWS[row])] if extra else self.ROWS[row][column]
        if self.moving and label in ("←","→","↑","↓"):
            from PyQt6.QtCore import QPoint
            dx,dy = {"←":(-1,0),"→":(1,0),"↑":(0,-1),"↓":(0,1)}[label]
            self.place(self.pos()+QPoint(dx*24,dy*24))
        elif self.moving or label=="Move":
            self.moving = not self.moving

        elif label=="Size":
            self.room.keyboard_size = self.room.keyboard_size % 3 + 1
            pos = self.pos()
            self.apply_size(self.room.keyboard_size)
            self.place(pos)
            self.room.save()
        elif label=="Enter" and self.target.property("channelroomConfig"):
            self.close()
            return
        elif label=="Clear":
            self.clear_field()
        elif label=="Numpad":
            self.numpad_toggle.toggle()
            return
        elif label in self.SUGGESTION_KEYS:
            self.refresh_suggestions()
            index = self.SUGGESTION_KEYS.index(label)
            if index < len(self.suggested):
                self.insert_literal(self.suggested[index][1])
        elif label=="Close":
            self.close()
            return
        elif label=="Caps":
            self.caps = not self.caps
        elif label in ("Shift","Ctrl","Alt","Win"):
            if label=="Win" and label in self.modifiers and len(self.modifiers)==1:
                self.system_key(0x5B, ())
            self.modifiers.symmetric_difference_update({label})
        else:
            if extra and label != "Enter":
                self.insert_literal(label)
            else:
                self.send_key(label)
            self.modifiers.clear()
        self.refresh()

    def closeEvent(self,event):
        self.backspace_holds.clear()
        self.backspace_timer.stop()
        super().closeEvent(event)
        if self.native:
            from PyQt6 import sip
            if not sip.isdeleted(self.target):
                self.target.command(9, "window.__channelroomSuggestions?.(false)")
        if not self.retain_text_focus and self.target is getattr(self.room,"search",None) and self.target.text().strip():
            QTimer.singleShot(0,self.room.focus_search_results)

    def hold_backspace(self, source, pressed):
        from time import monotonic
        if not pressed:
            self.backspace_holds.discard(source)
            if not self.backspace_holds:
                self.backspace_timer.stop()
            return
        if self.moving or source in self.backspace_holds:
            return
        self.backspace_holds.add(source)
        if len(self.backspace_holds) == 1:
            self.backspace_started = monotonic()
            self.send_key("Backspace")
            self.modifiers.clear()
            if self.backspace_holds:
                self.backspace_timer.start(290)
            self.refresh()

    def repeat_backspace(self):
        from time import monotonic
        self.send_key("Backspace")
        self.refresh_suggestions()
        if self.backspace_holds:
            elapsed = monotonic() - self.backspace_started
            self.backspace_timer.setInterval(max(28, round(130 - 56 * elapsed)))

    def clear_field(self):
        from PyQt6 import sip
        from PyQt6.QtWidgets import QLineEdit,QTextEdit,QPlainTextEdit
        if sip.isdeleted(self.target) or not self.target.isVisible():
            self.close()
            return
        if self.native:
            # Chromium editing commands also reach the focused editor inside a player iframe.
            self.target.command(11,json.dumps({"type":"rawKeyDown","commands":["selectAll","deleteBackward"]}))
        elif isinstance(self.target,(QLineEdit,QTextEdit,QPlainTextEdit)) and not self.target.isReadOnly():
            self.target.clear()
        self.modifiers.clear()

    def character(self, key):
        if key.isalpha():
            return key.upper() if self.caps != ("Shift" in self.modifiers) else key
        return self.SHIFTED.get(key,key) if "Shift" in self.modifiers else key

    def system_key(self,vk,modifiers):
        import ctypes, sys
        if sys.platform != "win32":
            return
        user = ctypes.windll.user32
        mods = [code for name,code in (("Ctrl",17),("Alt",18),("Shift",16),("Win",91)) if name in modifiers]
        for code in (*mods,vk):
            user.keybd_event(code,0,0,0)
        for code in (vk,*reversed(mods)):
            user.keybd_event(code,0,2,0)

    def send_key(self,label):
        from PyQt6 import sip
        from PyQt6.QtGui import QKeyEvent
        from PyQt6.QtWidgets import QApplication
        if sip.isdeleted(self.target) or not self.target.isVisible():
            self.close()
            return
        if label in ("PrtSc","ScrLk","Pause"):
            self.system_key({"PrtSc":44,"ScrLk":145,"Pause":19}[label],self.modifiers)
            return
        if label in (".com", "@gmail.com"):
            self.insert_literal(label)
            return
        if self.native and label == "Backspace" and not self.modifiers:
            self.target.command(11, json.dumps({"type":"rawKeyDown", "key":"Backspace",
                                                 "code":"Backspace", "windowsVirtualKeyCode":8,
                                                 "commands":["deleteBackward"]}))
            self.target.command(11, '{"type":"keyUp","key":"Backspace","code":"Backspace","windowsVirtualKeyCode":8}')
            return
        keyname = self.SPECIAL.get(label) or (label if label.startswith("F") and label[1:].isdigit() else None)
        text = "" if keyname else " " if label=="Space" else self.character(label)
        shortcut = bool(self.modifiers & {"Ctrl","Alt","Win"})
        if self.native and label in ("←","→","↑","↓") and "Win" not in self.modifiers:
            code,vk = {"←":("ArrowLeft",37),"↑":("ArrowUp",38),"→":("ArrowRight",39),"↓":("ArrowDown",40)}[label]
            flags = sum(bit for modifier,bit in (("Alt",1),("Ctrl",2),("Shift",8)) if modifier in self.modifiers)
            for kind in ("keyDown","keyUp"):
                self.target.command(11,json.dumps(dict(type=kind,key=code,code=code,windowsVirtualKeyCode=vk,modifiers=flags)))
            return
        if self.native and text and not shortcut:
            self.target.command(10,json.dumps({"text":text}))
            return
        if keyname:
            key = getattr(Qt.Key,"Key_"+keyname)
        else:
            key = ord(" " if label=="Space" else label.upper())
        if self.native or "Win" in self.modifiers:
            import ctypes,sys
            if sys.platform != "win32":
                return
            vks = {"Esc":27,"Backspace":8,"Tab":9,"Enter":13,"Ins":45,"Home":36,
                   "PgUp":33,"Del":46,"End":35,"PgDn":34,"Menu":93,"←":37,"↑":38,"→":39,"↓":40}
            if label in vks:
                vk = vks[label]
            elif keyname:
                vk = 111+int(label[1:])
            else:
                vk = ctypes.windll.user32.VkKeyScanW(ord(" " if label=="Space" else label)) & 255
            if self.native:
                self.target.restore_player_focus()
            self.system_key(vk,self.modifiers)
            return
        modifiers = Qt.KeyboardModifier.NoModifier
        for name,flag in (("Shift",Qt.KeyboardModifier.ShiftModifier),("Ctrl",Qt.KeyboardModifier.ControlModifier),
                          ("Alt",Qt.KeyboardModifier.AltModifier)):
            if name in self.modifiers:
                modifiers |= flag
        if self.target and not self.target.hasFocus():
            self.target.setFocus()
        for kind in (QKeyEvent.Type.KeyPress,QKeyEvent.Type.KeyRelease):
            if sip.isdeleted(self.target):
                return
            QApplication.sendEvent(self.target,QKeyEvent(kind,key,modifiers,text if not shortcut else ""))
        if label=="Tab":
            focus = QApplication.focusWidget()
            if focus and focus.window() is self.target.window():
                self.target = focus

    def insert_literal(self, text):
        from PyQt6 import sip
        if sip.isdeleted(self.target) or not self.target.isVisible():
            return
        if self.native:
            self.target.command(10, json.dumps({"text": text}))
        elif hasattr(self.target, "insert"):
            self.target.insert(text)
        elif hasattr(self.target, "insertPlainText"):
            self.target.insertPlainText(text)
