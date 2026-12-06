"""Controller bindings shared by the layout editor and SDL input polling."""
from .shortcut_icons import glyph, ShortcutStrip
from .control_theme import SLIDERS
from PyQt6.QtGui import QIcon
from PyQt6.QtCore import QSize
import json
from pathlib import Path
from PyQt6.QtCore import Qt, QRectF, QPointF, QTimer, QElapsedTimer
from PyQt6.QtGui import QColor, QPainter, QPainterPath, QPen, QFont
from PyQt6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout,
    QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton, QScrollArea, QSlider, QVBoxLayout, QWidget)

# SDL's standard game controller button order. Triggers use separate axis slots.
CONTROLS = {
    0: ("Tap A", "select"), 17: ("Hold A", "right_click"), 1: ("B", "back"), 2: ("X", "context"), 3: ("Y", "keyboard"),
    4: ("View", "toolbar"), 6: ("Menu", "settings"),
    7: ("Left stick click", "mute"), 8: ("Right stick click", "captions"),
    9: ("Left bumper", "quieter"), 10: ("Right bumper", "louder"),
    15: ("Left trigger", "rewind"), 16: ("Right trigger", "forward"),
}
ACTIONS = {"select":"Click pointer / open highlight", "back":"Back", "context":"Context menu",
           "keyboard":"On-screen keyboard", "toolbar":"Website toolbar", "settings":"Open settings", "fullscreen":"Fullscreen",
           "mute":"Mute", "captions":"Show first available captions", "quieter":"Volume down", "louder":"Volume up",
           "left_click":"Left click", "right_click":"Right click", "rewind":"Page up / seek backward",
           "forward":"Page down / seek forward", "disabled":"Unassigned"}
KEYS = {"select":Qt.Key.Key_Space, "back":Qt.Key.Key_Escape, "fullscreen":Qt.Key.Key_F,
        "mute":Qt.Key.Key_M, "captions":Qt.Key.Key_C, "rewind":Qt.Key.Key_J, "forward":Qt.Key.Key_L}

def button_labels(pad):
    name = pad.get_name().casefold() if pad else ""
    labels = {0:"A",1:"B",2:"X",3:"Y",4:"View",6:"Start",7:"L3",8:"R3",
              9:"LB",10:"RB",15:"LT",16:"RT"}
    if any(word in name for word in ("playstation","dualsense","dualshock","ps4","ps5","sony","wireless controller")) and "xbox" not in name and "switch" not in name:
        labels.update({0:"×",1:"○",2:"□",3:"△",4:"Share",6:"Options",9:"L1",10:"R1",15:"L2",16:"R2"})
    elif any(word in name for word in ("switch","nintendo","joy-con","pro controller")):
        labels.update({0:"B",1:"A",2:"Y",3:"X",4:"−",6:"+",9:"L",10:"R",15:"ZL",16:"ZR"})
    labels[17] = "Hold " + labels[0]
    return labels


class PadLayout:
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
        self.bindings = {}
        for slot, (_, default) in CONTROLS.items():
            action = data.get(str(slot))
            self.bindings[slot] = action if isinstance(action, str) and action in ACTIONS else default

    def save(self, speed, bindings):
        temp = self.path.with_suffix(".tmp")
        temp.write_text(json.dumps(dict(bindings, cursor_percent=speed), indent=2), encoding="utf-8")
        temp.replace(self.path)
        self.speed, self.bindings = speed, bindings


class PadDiagram(QWidget):
    points = {0:(219,79),1:(235,64),2:(203,64),3:(219,48),
              4:(119,62),6:(167,62),7:(73,64),8:(173,100),
              9:(76,29),10:(210,29),15:(76,21),16:(210,21)}

    def __init__(self):
        super().__init__()
        self.slot = 0
        self.setMinimumHeight(163)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        scale = min(self.width()/286, self.height()/165)
        painter.translate((self.width()-286*scale)/2, (self.height()-165*scale)/2)
        painter.scale(scale, scale)
        self.draw_pad(painter, self.labels, self.slot)

    @classmethod
    def draw_pad(cls, painter, labels, selected_slot=None):
        shell = QPainterPath(QPointF(63,29))
        shell.cubicTo(86,20,102,31,123,31)
        shell.lineTo(165,31)
        shell.cubicTo(199,31,207,18,228,32)
        shell.cubicTo(250,45,274,117,267,143)
        shell.cubicTo(258,170,235,150,213,124)
        shell.cubicTo(204,114,195,116,182,116)
        shell.lineTo(104,116)
        shell.cubicTo(82,116,79,120,64,138)
        shell.cubicTo(36,171,14,155,19,128)
        shell.cubicTo(22,98,37,42,63,29)
        painter.setPen(QPen(QColor("#b9cada"),2))
        painter.setBrush(QColor("#23364a"))
        painter.drawPath(shell)
        painter.setFont(QFont("Segoe UI",7,QFont.Weight.Bold))
        for slot in (15,16,9,10,7,8,4,6,0,1,2,3):
            x,y = cls.points[slot]
            selected = slot == selected_slot
            painter.setPen(QPen(QColor("#8fdefe" if selected else "#99abbc"),2 if selected else 1))
            painter.setBrush(QColor("#317aa2" if selected else "#132231"))
            if slot in (15,16):
                painter.save()
                painter.translate(x,y)
                if slot == 16:
                    painter.scale(-1,1)
                trigger = QPainterPath(QPointF(-18,6))
                trigger.cubicTo(-17,-2,-14,-10,-8,-11)
                trigger.quadTo(1,-14,11,-10)
                trigger.lineTo(14,5)
                trigger.closeSubpath()
                painter.drawPath(trigger)
                painter.restore()
                continue
            width,height = {7:(34,34),8:(34,34),9:(42,7),10:(42,7),
                            4:(17,9),6:(17,9)}.get(slot,(14,14))
            rect = QRectF(x-width/2,y-height/2,width,height)
            painter.drawRoundedRect(rect,height/2,height/2)
            if slot in (7,8):
                painter.drawEllipse(rect.adjusted(4,4,-4,-4))
            if slot in (0,1,2,3,4,6):
                painter.drawText(rect,Qt.AlignmentFlag.AlignCenter,labels[slot] if slot < 4 else ("−" if slot == 4 else "≡"))
        painter.setPen(QPen(QColor("#9baebf"),6))
        painter.drawLine(96,96,112,96)
        painter.drawLine(104,88,104,104)


class ControllerGuideMap(QWidget):
    """Place binding labels around the pad and connect them to physical controls."""
    CALLOUTS = (
        ((15,),  (70, 15, 236, 55), "top", 15),
        ((9,),   (332, 15, 210, 55), "top", 9),
        ((10,),  (578, 15, 210, 55), "top", 10),
        ((16,),  (814, 15, 236, 55), "top", 16),
        ((4,),   (18, 118, 234, 63), "left", 4),
        (("left-stick", 7), (18, 211, 234, 91), "left", 7),
        (("dpad",), (18, 332, 234, 63), "left", "dpad"),
        ((3,),   (870, 94, 232, 62), "right", 3),
        ((2,),   (870, 166, 232, 62), "right", 2),
        ((1,),   (870, 238, 232, 62), "right", 1),
        ((0,17), (870, 310, 232, 94), "right", 0),
        ((6,"guide"), (304, 426, 264, 90), "bottom", 6),
        (("right-stick",8), (598, 426, 318, 90), "bottom", 8),
    )
    PAD = QRectF(312, 116, 496, 289)

    def __init__(self):
        super().__init__()
        self.setObjectName("controllerGuideMap")
        self.setMinimumSize(868, 445)
        self.setAccessibleName("Controller and button callouts")
        self.buttons = {}
        self.cards = []
        self.labels = button_labels(None)
        for slots, geometry, side, anchor in self.CALLOUTS:
            card = QFrame(self)
            card.setObjectName("guideCallout")
            layout = QGridLayout(card)
            layout.setContentsMargins(9,5,9,5)
            layout.setHorizontalSpacing(7)
            layout.setVerticalSpacing(3)
            layout.setColumnStretch(1, 1)
            for row, slot in enumerate(slots):
                button, action = QLabel(), QLabel()
                button.setObjectName("buttonLabel")
                button.setWordWrap(True)
                action.setWordWrap(True)
                layout.addWidget(button, row, 0)
                layout.addWidget(action, row, 1)
                self.buttons[slot] = button, action
            self.cards.append((card, QRectF(*geometry), side, anchor))

    def map_rect(self, rect):
        sx, sy = self.width()/1120, self.height()/530
        return QRectF(rect.x()*sx, rect.y()*sy, rect.width()*sx, rect.height()*sy)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        for card, bounds, _, _ in self.cards:
            card.setGeometry(self.map_rect(bounds).toAlignedRect())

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
        PadDiagram.draw_pad(painter, self.labels)
        painter.restore()
        for card, _, side, slot in self.cards:
            x, y = (104,96) if slot == "dpad" else PadDiagram.points[slot]
            if slot in (15,16):
                y -= 8
            target = origin + QPointF(x*scale, y*scale)
            bounds = QRectF(card.geometry())
            if side in ("left", "right"):
                source = QPointF(bounds.right() if side == "left" else bounds.left(), bounds.center().y())
                toward = 1 if side == "left" else -1
                approach = QPointF(target.x()-toward*15, target.y() - (11 if slot == 2 else 0))
                bend = QPointF(source.x()+toward*20, source.y())
            else:
                source = QPointF(bounds.center().x(), bounds.bottom() if side == "top" else bounds.top())
                toward = 1 if side == "top" else -1
                approach = QPointF(target.x() - (18 if slot == 6 else 0), target.y()-toward*19)
                bend = QPointF(source.x(), source.y()+toward*14)
            wire = QPainterPath(source)
            wire.lineTo(bend)
            wire.lineTo(approach)
            wire.lineTo(target)
            painter.setPen(QPen(QColor("#91bddb"), 1.6))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawPath(wire)
            painter.setPen(QPen(QColor("#122031"), 1))
            painter.setBrush(QColor("#b5e7ff"))
            painter.drawEllipse(target, 3.9, 3.9)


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
    def __init__(self, launcher):
        super().__init__(launcher)
        self.setWindowTitle("Controller layout")
        manager = launcher.joystick_manager
        profile = manager.layout
        bounds = launcher.screen().availableGeometry()
        self.resize(min(1350,bounds.width()-24),min(780,bounds.height()-54))
        self.setStyleSheet("""
            QDialog {background:#10151b;color:#eef4fc}
            QLabel {color:#edf3fb;background:transparent;font: 14px "Segoe UI"}
            QFrame#device {background:#171e25;border-radius:4px}
            QComboBox,QPushButton {background:#202830;color:#edf3fb;border:1px solid #36414b;
                padding:5px 8px;border-radius:3px}
            QComboBox:focus,QPushButton:focus {border:2px solid #f0f5fb}
            QScrollArea,QScrollArea QWidget#bindings {background:#10151b;border:none}
        """)
        page = QVBoxLayout(self)
        page.setContentsMargins(16,14,16,14)
        heading = QLabel("Controller layout")
        heading.setStyleSheet("font:600 28px 'Segoe UI';")
        page.addWidget(heading)
        body = QHBoxLayout()
        page.addLayout(body,1)
        device = QFrame()
        device.setObjectName("device")
        side = QVBoxLayout(device)
        side.setContentsMargins(12,14,12,14)
        labels = button_labels(manager.joystick)
        picture = PadDiagram()
        picture.labels = labels
        side.addWidget(picture,3)
        name = QLabel(manager.joystick.get_name() if manager.joystick else "Xbox-style layout")
        name.setWordWrap(True)
        name.setAlignment(Qt.AlignmentFlag.AlignCenter)
        name.setStyleSheet("font:600 18px 'Segoe UI'")
        side.addWidget(name)
        side.addSpacing(14)
        guide = QGridLayout()
        for row,(control,action) in enumerate((("Left stick","Move pointer"),("Right stick","Scroll"),("D-pad","Move highlight"))):
            caption = QLabel(control)
            caption.setStyleSheet("color:#abbac6")
            guide.addWidget(caption,row,0)
            guide.addWidget(QLabel(action),row,1)
        guide.setColumnStretch(1,1)
        guide.setHorizontalSpacing(18)
        side.addLayout(guide)
        body.addWidget(device,4)
        fields = QWidget()
        grid = QGridLayout(fields)
        grid.setAlignment(Qt.AlignmentFlag.AlignVCenter)
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(8)
        grid.setColumnStretch(0,1)
        grid.setColumnStretch(1,1)
        body.addWidget(fields,5)
        speed = QSlider(Qt.Orientation.Horizontal)
        speed.setStyleSheet(SLIDERS)
        speed.setRange(25,250)
        speed.setValue(profile.speed)
        value = QLabel(f"Cursor speed   {speed.value()}%")
        speed.valueChanged.connect(lambda n:value.setText(f"Cursor speed   {n}%"))
        side.addSpacing(12)
        side.addWidget(value)
        side.addWidget(speed)
        combos = {}
        from PyQt6.QtCore import QObject, QEvent
        class BindingFocus(QObject):
            def eventFilter(self, obj, event):
                if event.type() == QEvent.Type.KeyPress and not obj.view().isVisible():
                    if event.key() in (Qt.Key.Key_Up,Qt.Key.Key_Down,Qt.Key.Key_Left,Qt.Key.Key_Right):
                        controls = list(combos.values())
                        index = controls.index(obj)
                        rows = (len(controls)+1)//2
                        delta = {Qt.Key.Key_Up:-1, Qt.Key.Key_Down:1,
                                 Qt.Key.Key_Left:-rows, Qt.Key.Key_Right:rows}[event.key()]
                        next_index = index + delta
                        if 0 <= next_index < len(controls):
                            controls[next_index].setFocus()
                        elif next_index < 0:
                            speed.setFocus()
                        else:
                            footer.button(QDialogButtonBox.StandardButton.Apply).setFocus()
                        return True
                if event.type() in (QEvent.Type.FocusIn, QEvent.Type.Enter):
                    picture.slot = 0 if obj.property("slot") == 17 else obj.property("slot")
                    picture.update()
                return False
        self.binding_focus = BindingFocus(self)
        for slot, (label, default) in CONTROLS.items():
            label = labels[slot]
            combo = QComboBox()
            for action, description in ACTIONS.items():
                combo.addItem(description,action)
            combo.setCurrentIndex(combo.findData(profile.bindings[slot]))
            combo.setProperty("slot",slot)
            combo.installEventFilter(self.binding_focus)
            combo.setAccessibleName(label)
            field = QVBoxLayout()
            field.setSpacing(3)
            badge = QLabel()
            badge.setPixmap(glyph(label))
            badge.setAccessibleName(label)
            field.addWidget(badge)
            field.addWidget(combo)
            index = len(combos)
            rows = (len(CONTROLS)+1)//2
            grid.addLayout(field,index % rows,index // rows)
            combos[slot] = combo
        recovery = QLabel(f"Hold {labels[4]} + {labels[6]} for 3 seconds to restore the default controller layout.")
        recovery.setWordWrap(True)
        recovery.setStyleSheet("color:#acbed1")
        page.addWidget(recovery)
        footer = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel | QDialogButtonBox.StandardButton.Apply)
        reset = footer.addButton("Restore defaults",QDialogButtonBox.ButtonRole.ResetRole)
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
            self.trial = prompt
            prompt.setWindowTitle("Test controller layout")
            keep = prompt.addButton("Keep layout", QMessageBox.ButtonRole.AcceptRole)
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
                    prompt.setText(f"Keep this controller layout? Reverting in {remaining} seconds.")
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
                        self.accept()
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
                    if obj is speed and event.key() == Qt.Key.Key_Down:
                        next(iter(combos.values())).setFocus()
                        return True
                    if obj is not speed and event.key() == Qt.Key.Key_Up:
                        list(combos.values())[-1].setFocus()
                        return True
                return False
        self.end_focus = EndFocus(self)
        for control in [speed, *footer.buttons()]:
            control.installEventFilter(self.end_focus)
        next(iter(combos.values())).setFocus()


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
    COMMON_WORDS = """
        about above across actually add after again against almost along already also always
        american among another answer anyone anything anywhere around ask away back because
        become before begin behind believe below best better between both bring build business
        called can cannot care change check children city close come company could country
        course day decide different does doing done down during early earth easy enough even
        evening every everyone everything family favorite feel find first follow friend from
        game general get give going good great group guess happen have having help here high
        home hope house however idea important information inside into just keep kind know
        large last later learn leave left less level life like likely line little live local
        long look love made main make many maybe mean might minute money month more morning
        most move much music name near need never next night nothing number often once only
        open order other outside over own page part people perhaps place play please point
        possible pretty problem put question quick read ready real really remember right room
        run same save school second seem see show side simple since small some somebody
        someone something sometimes soon sound start state stay still stop story street such
        sure take talk tell than thank thanks that their them then there these they thing
        think those though through time today together tomorrow too toward try turn under
        understand until upon using very video view wait want watch water way week well went
        were what when where whether which while whole why will with without word work world
        would write year yes yesterday young your yourself hello goodbye welcome appreciate
        confirm email account address password channel search movie series season episode
        subtitles settings background controller keyboard computer website download language
    """.split()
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
        self.native_prefix = ""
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
        from PyQt6.QtWidgets import QLineEdit
        if self.native:
            return self.native_prefix
        if (not sip.isdeleted(self.target) and isinstance(self.target, QLineEdit)
                and self.target.echoMode() == QLineEdit.EchoMode.Normal and not self.target.hasSelectedText()):
            return self.target.text()[:self.target.cursorPosition()]
        return ""

    def refresh_suggestions(self):
        prefix = self.suggestion_prefix()
        if getattr(self, "last_suggestion_prefix", None) == prefix:
            return
        self.last_suggestion_prefix = prefix
        self.suggested = []
        if len(prefix.strip()) >= 2 and not prefix.endswith(" "):
            import re
            match = re.search(r"[A-Za-z']+$", prefix)
            terms = tuple(dict.fromkeys((prefix.lstrip(), match[0]))) if match else (prefix.lstrip(),)
            titles = [(word, word[len(term):]) for term in terms for word in self.suggestion_words
                      if len(word) > len(term) and word.casefold().startswith(term.casefold())]
            words = [(word, word[len(match[0]):]) for word in self.COMMON_WORDS
                     if match and len(word) > len(match[0]) and word.startswith(match[0].lower())]
            seen = set()
            for word, suffix in (*titles[:2], *words, *titles[2:]):
                if word.casefold() not in seen:
                    self.suggested.append((word, suffix))
                    seen.add(word.casefold())
                    if len(self.suggested) == len(self.SUGGESTION_KEYS):
                        break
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
        if self.target is getattr(self.room,"search",None) and self.target.text().strip():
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
