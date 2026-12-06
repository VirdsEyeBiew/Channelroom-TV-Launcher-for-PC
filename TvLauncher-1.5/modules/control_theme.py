"""Channelroom controls and popup surfaces."""
MENU = """
QMenu {background:#202329;color:#f2f5fb;border:1px solid #73767c;padding:7px;font:500 17px 'DM Sans';}
QMenu::item {padding:14px 22px;border-radius:5px;}
QMenu::item:selected {background:#c1c4ca;color:#1a1d23;}
QMenu::separator {height:1px;background:#595c62;margin:5px;}
"""
CONTROLS = """
QPushButton {background:#2a2d33;color:#f0f3f9;border:1px solid #65686e;border-radius:8px;
             padding:6px 14px;min-height:22px;font:600 16px 'DM Sans';}
QPushButton:hover:enabled {background:#3f4248;border-color:#cdd0d6;}
QPushButton:pressed,QPushButton:checked {background:#4f5258;}
QLineEdit,QComboBox {background:#16191f;color:#f2f5fb;border:1px solid #82858b;
                    border-radius:8px;min-height:26px;padding:4px 10px;font:500 16px 'DM Sans';}
QComboBox QAbstractItemView {background:#24272d;color:#f2f5fb;selection-background-color:#52555b;}
QPushButton:focus,QComboBox:focus,QLineEdit:focus {border:2px solid #cccfd5;}
QPushButton:disabled {color:#a2a5ab;background:#2b2e34;}
"""
PRIMARY = """
QPushButton {background:#cdd0d6;color:#191c22;border:2px solid #cdd0d6;border-radius:8px;
             padding:6px 18px;font:700 17px 'DM Sans';}
QPushButton:hover,QPushButton:focus {background:#e3e6ec;border-color:white;}
"""

SLIDERS = """
QSlider:horizontal {min-height:42px;}
QSlider::groove:horizontal {height:8px;background:#585b61;border-radius:4px;}
QSlider::sub-page:horizontal {background:#babdc3;border-radius:4px;}
QSlider::handle:horizontal {width:30px;margin:-11px 0;border-radius:15px;background:#eef1f7;}
QSlider::handle:horizontal:hover,QSlider::handle:horizontal:pressed {background:#a9cfff;}
"""
CONTROLS += SLIDERS

DIALOGS = """
QDialog {background:#1c1f25;color:#f0f3f9;}
QDialog QLabel,QDialog QCheckBox,QDialog QRadioButton,QDialog QGroupBox {
    color:#f0f3f9;font:500 16px 'DM Sans';
}
QDialog QPushButton,QDialog QToolButton {
    background:#2a2d33;color:#f0f3f9;border:2px solid #65686e;border-radius:8px;
    padding:6px 14px;min-height:22px;font:600 16px 'DM Sans';
}
QDialog QPushButton:hover:enabled,QDialog QToolButton:hover:enabled {background:#3f4248;}
QDialog QPushButton:focus,QDialog QToolButton:focus,QDialog QPushButton:default {border-color:#d1e3ff;}
QDialog QPushButton:pressed,QDialog QToolButton:pressed {background:#465677;}
QDialog QPushButton:disabled,QDialog QToolButton:disabled {color:#a2a5ab;background:#2b2e34;}
QDialog QLineEdit,QDialog QComboBox,QDialog QSpinBox,QDialog QPlainTextEdit,QDialog QTextEdit {
    background:#16191f;color:#f2f5fb;border:1px solid #82858b;border-radius:6px;
    padding:4px 8px;font:500 16px 'DM Sans';
}
QDialog QAbstractItemView,QComboBox QAbstractItemView {
    background:#24272d;color:#f2f5fb;selection-background-color:#405d7b;selection-color:white;
}
QDialog QProgressBar {
    background:#2a2d33;color:white;border:1px solid #65686e;border-radius:5px;text-align:center;
}
QDialog QProgressBar::chunk {background:#405d7b;border-radius:4px;}
"""
