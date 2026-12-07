from .smooth_scroll import SmoothScroll
from .control_theme import SLIDERS
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, 
    QPushButton, QScrollArea, QCheckBox, QDialog,
    QLineEdit, QFileDialog, QMessageBox,QRadioButton,
    QButtonGroup, QSlider, QSizePolicy, QApplication
)
from PyQt6.QtCore import QEvent, Qt, QPropertyAnimation, QEasingCurve, QPoint, pyqtSignal, QTimer, QRectF, pyqtProperty,  QSize
from PyQt6.QtGui import QIcon, QPainter, QColor, QPen,  QPixmap, QFont, QFontMetrics
from pathlib import Path
import json
import sys
from modules.key_remapper import KeyRemapperDialog
from modules.weather_settings import add_weather_settings_to_menu
from modules.parental_control import integrate_parental_control

STARTUP_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def starts_at_sign_in():
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, STARTUP_KEY, 0,
                            winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as key:
            command, _ = winreg.QueryValueEx(key, "Channelroom")
            return bool(command)
    except OSError:
        return False


def set_sign_in_startup(enabled):
    import winreg
    executable = Path(sys.executable).resolve().parent.parent / "Channelroom.exe"
    if enabled and not executable.is_file():
        raise FileNotFoundError("Could not find Channelroom.exe in the installation folder.")
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, STARTUP_KEY, 0,
                            winreg.KEY_SET_VALUE | winreg.KEY_WOW64_64KEY) as key:
        if enabled:
            winreg.SetValueEx(key, "Channelroom", 0, winreg.REG_SZ, f'"{executable}"')
        else:
            try:
                winreg.DeleteValue(key, "Channelroom")
            except FileNotFoundError:
                pass


class ResetDialog(QDialog):
    """Dialog per scegliere tipo di reset (Soft/Full)"""
    
    def __init__(self, launcher, scaling, parent=None):
        super().__init__(parent)
        self.launcher = launcher
        self.scaling = scaling
        self.selected_type = "soft"  
        
        self.setWindowTitle("Choose Reset Type")
        self.setModal(True)
        self.setFixedSize(self.scaling.scale(550), self.scaling.scale(500))
        
        # Stile base del dialog
        self.setStyleSheet("""
            QDialog { 
                background-color: #1c1f25; 
            }
        """)
        
        self.init_ui()
        
    def init_ui(self):
        layout = QVBoxLayout()
        layout.setSpacing(self.scaling.scale(20))
        layout.setContentsMargins(
            self.scaling.scale(30), 
            self.scaling.scale(30), 
            self.scaling.scale(30), 
            self.scaling.scale(30)
        )
        
        # === CREA IL BUTTON GROUP ===
        self.button_group = QButtonGroup(self)
        
        # Titolo
        title = QLabel("🔄 Reset Configuration")
        title.setStyleSheet(f"""
            QLabel {{
                font-size: {self.scaling.scale_font(20)}px; 
                font-weight: bold;
                color: white;
                background: transparent;
                border: none;
            }}
        """)
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(title)
        
        # Sottotitolo
        subtitle = QLabel("Choose what you want to reset:")
        subtitle.setStyleSheet(f"""
            QLabel {{
                font-size: {self.scaling.scale_font(13)}px;
                color: #b8c5dd;
                background: transparent;
                border: none;
            }}
        """)
        subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(subtitle)
        
        layout.addSpacing(self.scaling.scale(20))
        
        # === OPZIONE 1: SOFT RESET ===
        soft_container = self._create_option_container(
            "Soft Reset",
            "Reset only settings to default",
            [
                "✅ Apps PRESERVED",
                "✅ Background PRESERVED", 
                "✅ API Key PRESERVED",
                "🔄 Settings reset to default"
            ],
            "soft"
        )
        layout.addWidget(soft_container)
        
        # Aggiungi al gruppo
        self.button_group.addButton(soft_container.radio)
        
        # === OPZIONE 2: FULL RESET ===
        full_container = self._create_option_container(
            "Full Reset",
            "Delete EVERYTHING (factory reset)",
            [
                "❌ ALL apps DELETED",
                "❌ Background REMOVED",
                "❌ API Key DELETED",
                "❌ All data lost forever"
            ],
            "full"
        )
        layout.addWidget(full_container)
        
        # Aggiungi al gruppo
        self.button_group.addButton(full_container.radio)
        
        layout.addStretch()
        
        # Conteggio app corrente
        apps_count = len(self.launcher.apps) if self.launcher else 0
        info = QLabel(f"💡 Current apps: {apps_count}")
        info.setStyleSheet(f"""
            QLabel {{
                font-size: {self.scaling.scale_font(12)}px;
                color: #888;
                padding: {self.scaling.scale(10)}px;
                background-color: #2a2d33;
                border-radius: {self.scaling.scale(6)}px;
                border: none;
            }}
        """)
        info.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(info)
        
        # Pulsanti conferma/annulla
        button_layout = QHBoxLayout()
        button_layout.setSpacing(self.scaling.scale(15))
        
        self.ok_button = QPushButton("Continue")
        self.ok_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.ok_button.clicked.connect(self.accept)
        self.ok_button.setStyleSheet(f"""
            QPushButton {{ 
                background-color: #2a2d33; 
                color: white; 
                border: 1px solid #63666c; 
                padding: {self.scaling.scale(12)}px {self.scaling.scale(30)}px; 
                border-radius: {self.scaling.scale(16)}px; 
                font-size: {self.scaling.scale_font(14)}px; 
                font-weight: bold; 
            }}
            QPushButton:hover {{
                background-color: #3f4248;
            }}
        """)
        
        self.cancel_button = QPushButton("Cancel")
        self.cancel_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.cancel_button.clicked.connect(self.reject)
        self.cancel_button.setStyleSheet(f"""
            QPushButton {{ 
                background-color: #2a2d33; 
                color: white; 
                border: 1px solid #63666c; 
                padding: {self.scaling.scale(12)}px {self.scaling.scale(30)}px; 
                border-radius: {self.scaling.scale(16)}px; 
                font-size: {self.scaling.scale_font(14)}px; 
                font-weight: bold; 
            }}
            QPushButton:hover {{
                background-color: #3f4248;
            }}
        """)
        
        button_layout.addWidget(self.ok_button)
        button_layout.addWidget(self.cancel_button)
        
        layout.addLayout(button_layout)
        self.setLayout(layout)
        
        # Navigazione con tastiera
        self.confirm_buttons = [self.ok_button, self.cancel_button]
        self.confirm_index = [0]
        self.update_confirm_focus()
    
    def _create_option_container(self, title, description, details, option_type):
        """Crea un container per un'opzione di reset"""
        container = QWidget()
        container.setObjectName("resetContainer")  
        
        # Sfondo e bordo distintivi
        bg_color = "#2a2d33" if option_type == "soft" else "#3a2020"
        border_color = "#cdd0d6" if option_type == "soft" else "#ff4a4a"
        
        container.setStyleSheet(f"""
            QWidget#resetContainer {{
                background-color: {bg_color};
                border: 3px solid {border_color};
                border-radius: {self.scaling.scale(10)}px;
            }}
            QLabel {{
                background: transparent;
                border: none;
            }}
            QRadioButton {{
                background: transparent;
                border: none;
            }}
        """)
        
        layout = QVBoxLayout(container)
        layout.setSpacing(self.scaling.scale(10))
        layout.setContentsMargins(
            self.scaling.scale(15),
            self.scaling.scale(15),
            self.scaling.scale(15),
            self.scaling.scale(15)
        )
        
        # Radio button + Titolo
        radio = QRadioButton(title)
        radio.setFocusPolicy(Qt.FocusPolicy.NoFocus)  
        radio.setStyleSheet(f"""
            QRadioButton {{
                font-size: {self.scaling.scale_font(16)}px;
                font-weight: bold;
                color: white;
                spacing: {self.scaling.scale(10)}px;
                background: transparent;
                border: none;
                outline: none;
            }}
            QRadioButton::indicator {{
                width: {self.scaling.scale(20)}px;
                height: {self.scaling.scale(20)}px;
                border: 2px solid #666;
                border-radius: {self.scaling.scale(10)}px;
                background-color: #1c1f25;
            }}
            QRadioButton::indicator:checked {{
                background-color: {border_color};
                border-color: {border_color};
            }}
            QRadioButton::indicator:hover {{
                border-color: {border_color};
            }}
        """)
        
        if option_type == "soft":
            radio.setChecked(True)
        
        radio.toggled.connect(lambda checked: self._on_radio_toggled(option_type, checked))
        layout.addWidget(radio)
        
        # Descrizione
        desc_label = QLabel(description)
        desc_label.setStyleSheet(f"""
            QLabel {{
                font-size: {self.scaling.scale_font(13)}px;
                color: #e0e3e9;
                font-weight: 500;
                padding-left: {self.scaling.scale(30)}px;
                background: transparent;
                border: none;
            }}
        """)
        desc_label.setWordWrap(True)
        layout.addWidget(desc_label)
        
        # Spacer
        layout.addSpacing(self.scaling.scale(5))
        
        # Dettagli
        for detail in details:
            detail_label = QLabel(detail)
            detail_label.setStyleSheet(f"""
                QLabel {{
                    font-size: {self.scaling.scale_font(12)}px;
                    color: #aaaaaa;
                    padding-left: {self.scaling.scale(30)}px;
                    background: transparent;
                    border: none;
                }}
            """)
            detail_label.setWordWrap(True)
            layout.addWidget(detail_label)
        
        # Salva riferimento
        container.radio = radio
        
        return container
    
    def _on_radio_toggled(self, option_type, checked):
        """Aggiorna selezione quando si clicca un radio button"""
        if checked:
            self.selected_type = option_type
    
    def get_reset_type(self):
        """Ritorna il tipo di reset selezionato"""
        return self.selected_type
    
    def update_confirm_focus(self):
        """Gestisce focus sui pulsanti"""
        for i, btn in enumerate(self.confirm_buttons):
            if i == self.confirm_index[0]:
                btn.setStyleSheet(f"""
                    QPushButton {{
                        background-color: #2a2d33;
                        color: white;
                        border: 3px solid white;
                        padding: {self.scaling.scale(12)}px {self.scaling.scale(30)}px;
                        border-radius: {self.scaling.scale(16)}px;
                        font-size: {self.scaling.scale_font(14)}px;
                        font-weight: bold;
                    }}
                    QPushButton:hover {{ background-color: #3f4248; }}
                """)
            else:
                btn.setStyleSheet(f"""
                    QPushButton {{
                        background-color: #2a2d33;
                        color: white;
                        border: 1px solid #63666c;
                        padding: {self.scaling.scale(12)}px {self.scaling.scale(30)}px;
                        border-radius: {self.scaling.scale(16)}px;
                        font-size: {self.scaling.scale_font(14)}px;
                        font-weight: bold;
                    }}
                    QPushButton:hover {{ background-color: #3f4248; }}
                """)
    
    def keyPressEvent(self, event):
        """Gestisce navigazione con tastiera/joypad"""
        if event.isAutoRepeat():
            return
        
        key = event.key()
        
        if key == Qt.Key.Key_Left:
            self.confirm_index[0] = (self.confirm_index[0] - 1) % 2
            self.update_confirm_focus()
        elif key == Qt.Key.Key_Right:
            self.confirm_index[0] = (self.confirm_index[0] + 1) % 2
            self.update_confirm_focus()
        elif key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.confirm_buttons[self.confirm_index[0]].click()
        elif key == Qt.Key.Key_Escape:
            self.reject()
        else:
            super().keyPressEvent(event)

class AnimatedToggle(QWidget):
    """Toggle switch animato con indicatore scorrevole"""
    
    def __init__(self, scaling, parent=None):
        super().__init__(parent)
        self.scaling = scaling
        self._checked = False
        self._circle_position = self.scaling.scale(4)
        
        width = self.scaling.scale(60)
        height = self.scaling.scale(32)
        self.setFixedSize(width, height)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        
        # Animazione per lo spostamento del cerchio
        self.animation = QPropertyAnimation(self, b"circle_position")
        self.animation.setEasingCurve(QEasingCurve.Type.InOutCubic)
        self.animation.setDuration(250)
        
    @pyqtProperty(float)
    def circle_position(self):
        return self._circle_position
    
    @circle_position.setter
    def circle_position(self, pos):
        self._circle_position = pos
        self.update()
    
    def isChecked(self):
        return self._checked
    
    def setChecked(self, checked):
        if self._checked == checked:
            return
        
        self._checked = checked
        
        # Anima il movimento del cerchio
        start_x = self.scaling.scale(4) if not checked else self.scaling.scale(32)
        end_x = self.scaling.scale(32) if checked else self.scaling.scale(4)
        
        self.animation.setStartValue(start_x)
        self.animation.setEndValue(end_x)
        self.animation.start()
        
    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        
        # Background track
        track_rect = QRectF(0, 0, self.width(), self.height())
        
        if self._checked:
            painter.setBrush(QColor(76, 175, 80))  # Verde quando attivo
        else:
            painter.setBrush(QColor(58, 58, 58))  # Grigio quando inattivo
        
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawRoundedRect(track_rect, self.scaling.scale(16), self.scaling.scale(16))
        
        # Cerchio scorrevole
        circle_y = self.scaling.scale(4)
        circle_diameter = self.scaling.scale(24)
        
        # Ombra del cerchio
        shadow_rect = QRectF(
            self._circle_position + self.scaling.scale(2), 
            circle_y + self.scaling.scale(2), 
            circle_diameter, 
            circle_diameter
        )
        painter.setBrush(QColor(0, 0, 0, 60))
        painter.drawEllipse(shadow_rect)
        
        # Cerchio bianco
        circle_rect = QRectF(
            self._circle_position, 
            circle_y, 
            circle_diameter, 
            circle_diameter
        )
        painter.setBrush(QColor(255, 255, 255))
        painter.drawEllipse(circle_rect)
        
        # Testo ON/OFF
        painter.setPen(QColor(255, 255, 255, 200))
        font = painter.font()
        font.setPixelSize(self.scaling.scale_font(10))
        font.setBold(True)
        painter.setFont(font)
        
        if self._checked:
            painter.drawText(QRectF(self.scaling.scale(8), 0, self.scaling.scale(20), self.height()), 
                           Qt.AlignmentFlag.AlignCenter, "ON")
        else:
            painter.drawText(QRectF(self.width() - self.scaling.scale(28), 0, self.scaling.scale(24), self.height()), 
                           Qt.AlignmentFlag.AlignCenter, "OFF")
    
    def mousePressEvent(self, event):
        self.setChecked(not self._checked)
        super().mousePressEvent(event)

class SettingsScale:
    def __init__(self, base):
        self.base = base

    def scale(self, value):
        return max(round(value * .9), self.base.scale(value))

    def scale_font(self, value):
        return max(round(value * 1.1), self.base.scale_font(value))

    def __getattr__(self, name):
        return getattr(self.base, name)


class SettingsMenu(QWidget):
    """Menu laterale con stile coerente al launcher"""
    
    menu_closed = pyqtSignal()
    config_changed = pyqtSignal(dict)
    
    def __init__(self, scaling, parent=None):
        super().__init__(parent)
        self.scaling = SettingsScale(scaling)
        self.is_open = False
        self.current_index = 0
        self.menu_items = []
        self.section_headers = {}
        self.launcher = None
        
        self.config = {
            'show_clock': True,
            'sound_effects': True,
            'auto_download': True,
            'fullscreen': True,
            'gamepad_cursor_snap': False,
            'tile_glow': True,
            'auto_change_wallpaper': False,
            'carousel_vertical_position': 50,
        }
        
        self.init_ui()
        self.hide()
            
    def init_ui(self):
        """Inizializza UI con stile coerente"""
        self.setFixedWidth(self.scaling.scale(420))
        
        # Stile principale coerente con program_scanner
        self.setStyleSheet("""
            QWidget {
                background-color: #1c1f25;
                border-left: 1px solid #63666c;
            }
        """)
        
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)
        
        # HEADER
        header = self._create_header()
        main_layout.addWidget(header)
        
        # SCROLLABLE CONTENT
        scroll = self._create_scroll_area()
        content = self._create_content()
        scroll.setWidget(content)
        main_layout.addWidget(scroll)
        
        # FOOTER
        footer = self._create_footer()
        main_layout.addWidget(footer)
        
        self.update_focus()
        
    def _create_header(self):
        """Header con stile coerente"""
        header = QWidget()
        header.setFixedHeight(self.scaling.scale(100))
        header.setStyleSheet("""
            QWidget {
                background-color: #2a2d33;
                border-bottom: 1px solid #63666c;
                border-left: none;
            }
        """)
        
        layout = QHBoxLayout(header)
        layout.setContentsMargins(
            self.scaling.scale(30), 
            self.scaling.scale(20), 
            self.scaling.scale(30), 
            self.scaling.scale(20)
        )
        layout.setAlignment(Qt.AlignmentFlag.AlignVCenter)
        
        title = QLabel("⚙️ Settings")
        title.setStyleSheet(f"""
            color: white;
            font-size: {self.scaling.scale_font(24)}px;
            font-weight: bold;
            background: transparent;
            border: none;
        """)
        layout.addWidget(title)
        layout.addStretch()

        close_btn = QPushButton("×")
        close_btn.setAccessibleName("Close settings")
        close_btn.setFixedSize(self.scaling.scale(40), self.scaling.scale(40))
        close_btn.setStyleSheet(f"""
            QPushButton {{
                background-color: #2a2d33;
                color: white;
                border: 1px solid #63666c;
                border-radius: {self.scaling.scale(20)}px;
                padding: 0px;
                font-size: {self.scaling.scale_font(22)}px;
            }}
            QPushButton:hover {{
                background-color: #3f4248;
            }}
        """)
        close_btn.clicked.connect(self.close_menu)
        layout.addWidget(close_btn)
        
        return header
        
    def _create_scroll_area(self):
        """Scroll area con stile coerente"""
        scroll = QScrollArea()
        SmoothScroll(scroll)
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        
        scroll.setStyleSheet("""
            QScrollArea {
                border: none;
                background-color: #1c1f25;
            }
            QScrollBar:vertical {
                background-color: #2a2d33;
                width: 10px;
                border-radius: 5px;
                border: 1px solid #63666c;
            }
            QScrollBar::handle:vertical {
                background-color: #63666c;
                border-radius: 4px;
            }
            QScrollBar::handle:vertical:hover {
                background-color: #465677;
            }
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
                height: 0px;
            }
        """)
        return scroll
        
    def _create_content(self):
        """Contenuto con stile coerente"""
        if self.menu_items:
             self.menu_items.clear()
        
        content = QWidget()
        content.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        content.setStyleSheet("QWidget { border: none; background-color: #1c1f25; }")
        
        layout = QVBoxLayout(content)
        layout.setContentsMargins(
            self.scaling.scale(20), 
            self.scaling.scale(20), 
            self.scaling.scale(20), 
            self.scaling.scale(20)
        )
        layout.setSpacing(self.scaling.scale(15))
        
        # ACTIONS 
        sections = layout
        self.section_headers.clear()
        layout = self._add_section_title(sections, "Library and artwork")
        
        icon_dir = Path("assets/icons")
        
        actions = [
            ("API Key", "Set SteamGridDB key", self._handle_api_key, icon_dir / "key.png"),
            ("Scan Programs", "Find installed apps", self._handle_scan, icon_dir / "search.png"),
            ("Add App", "Manually add an app", self._handle_add_app, icon_dir / "plus.png"),
            ("Download Covers Now", "Get images for existing apps", self._handle_download_covers, icon_dir / "download.png"),
        ]
        
        for title, desc, callback, icon_path in actions:
            btn = self._create_menu_button(title, desc, callback, str(icon_path))
            layout.addWidget(btn)
            self.menu_items.append(btn)

        manage_cat_btn = self._create_menu_button(
            "Manage Categories",
            "Customize names, icons, and colors",
            lambda: self._open_category_editor(),
            icon_dir / "folder.png"
        )
        layout.addWidget(manage_cat_btn)
        self.menu_items.append(manage_cat_btn)

        
        self.cover_toggle = self._create_toggle(
            "Automatic cover downloads", "Fetch missing app and website covers in the background",
            self.config.get("auto_download", True),
            lambda value: self._handle_toggle("auto_download", value), icon_dir / "download.png")
        layout.addWidget(self.cover_toggle)
        self.menu_items.append(self.cover_toggle)
        startup_category = self._create_menu_button(
            "Startup category", "Choose the Library filter used at launch",
            lambda: self.launcher.room.choose_start_category(), icon_dir / "config_files.png")
        layout.addWidget(startup_category)
        self.menu_items.append(startup_category)

        #  APPEARANCE
        layout = self._add_section_title(sections, "Appearance")
        background = self._create_menu_button(
            "Set Background", "Preview wallpapers or browse your files", self._handle_background, icon_dir / "image.png")
        layout.addWidget(background)
        self.menu_items.append(background)
        # Video Wallpaper (streaming, stile Projectivy Overflight)
        from modules.video_wallpaper_dialog import add_video_wallpaper_button_to_settings
        add_video_wallpaper_button_to_settings(self, self.launcher, layout, self.menu_items, icon_dir)

        # Toggle per auto-cambio wallpaper
        self.wallpaper_toggle = self._create_toggle(
            "Auto-change Wallpaper",
            "Random wallpaper every 5 minutes",
            self.config.get('auto_change_wallpaper', False),
            lambda val: self._handle_wallpaper_toggle(val),
            icon_dir / "wallpaper.png"
        )
        layout.addWidget(self.wallpaper_toggle)
        self.menu_items.append(self.wallpaper_toggle)

        self.clock_toggle = self._create_toggle(
            "Show Clock",
            "Display time and date in header",
            self.config['show_clock'],
            lambda val: self._handle_toggle('show_clock', val),
            icon_dir / "clock.png"
        )
        layout.addWidget(self.clock_toggle)
        self.menu_items.append(self.clock_toggle)
        
        self.glow_toggle = self._create_toggle(
            "Tile Glow Effect",
            "Pulsing glow on selected app",
            self.config['tile_glow'],
            lambda val: self._handle_toggle('tile_glow', val),
            icon_dir / "star.png"  
        )
        layout.addWidget(self.glow_toggle)
        self.menu_items.append(self.glow_toggle)



        # Weather 
        self.weather_btn = add_weather_settings_to_menu(self, self.launcher)
        layout.addWidget(self.weather_btn)
        self.menu_items.append(self.weather_btn)

        #  BEHAVIOR 
        layout = self._add_section_title(sections, "Display and behavior")
        
        display_button = self._create_menu_button("Display","Choose a screen and aspect ratio",lambda: self.launcher.room.choose_display(), icon_dir / "fullscreen.png")
        layout.addWidget(display_button)
        self.menu_items.append(display_button)
        saver_button = self._create_menu_button("Screensaver", "Set the library idle delay",
                                                lambda: self.launcher.room.configure_screensaver(), str(icon_dir / "clock.png"))
        layout.addWidget(saver_button)
        self.menu_items.append(saver_button)
        self.fullscreen_toggle = self._create_toggle(
            "Always Fullscreen",
            "Fullscreen/minimize while launching apps",
            self.config['fullscreen'],
            lambda val: self._handle_toggle('fullscreen', val),
            icon_dir / "fullscreen.png"

        )
        layout.addWidget(self.fullscreen_toggle)
        self.menu_items.append(self.fullscreen_toggle)

        # ADVANCED 
        layout = self._add_section_title(sections, "Web and network")

        browser_rendering = self._create_menu_button("Browser rendering","Change how websites are drawn if pages appear blank or flicker",lambda: self.launcher.room.choose_rendering(), icon_dir / "fullscreen.png")
        layout.addWidget(browser_rendering)
        self.menu_items.append(browser_rendering)
        network_btn = self._create_menu_button(
            "Network Settings",
            "Configure WiFi, Ethernet, Bluetooth",
            self._handle_network_settings,
            icon_dir / "wifi.png"
        )
        layout.addWidget(network_btn)
        self.menu_items.append(network_btn)

        self.website_passwords = self._create_menu_button(
            "Save website passwords", "Use WebView2 to save passwords and fill sign-in forms",
            self._toggle_website_passwords, icon_dir / "lock.png")
        layout.addWidget(self.website_passwords)
        self.menu_items.append(self.website_passwords)

        layout = self._add_section_title(sections, "Input and system")

        tv_setup_button = self._create_menu_button("TV setup","Open keybinds and controller tools",lambda: self.launcher.room.tv_setup(), icon_dir / "fullscreen.png")
        layout.addWidget(tv_setup_button)
        self.menu_items.append(tv_setup_button)
        self.snap_toggle = self._create_toggle(
            "Snap gamepad cursor to controls", "Gently center the pointer on nearby app and website controls",
            self.config.get("gamepad_cursor_snap",False),
            lambda value:self._handle_toggle("gamepad_cursor_snap",value), icon_dir / "fullscreen.png")
        layout.addWidget(self.snap_toggle)
        self.menu_items.append(self.snap_toggle)
        self.sound_toggle = self._create_toggle(
            "Sound Effects",
            "Play sounds on navigation",
            self.config['sound_effects'],
            lambda val: self._handle_toggle('sound_effects', val),
            icon_dir / "sound.png"
        )
        layout.addWidget(self.sound_toggle)
        self.menu_items.append(self.sound_toggle)

        if sys.platform == "win32":
            self.startup_toggle = self._create_toggle(
                "Start Channelroom on Windows Startup", "Launch automatically for this Windows account",
                starts_at_sign_in(), self.change_sign_in_startup, icon_dir / "fullscreen.png")
            layout.addWidget(self.startup_toggle)
            self.menu_items.append(self.startup_toggle)
        config_button = self._create_menu_button("Config","Edit launcher settings and apply them when you save",lambda: self.launcher.room.edit_config(), icon_dir / "fullscreen.png")
        layout.addWidget(config_button)
        self.menu_items.append(config_button)
        # Key Remapper 
        keyremap_btn = self._create_menu_button(
            "Keyboard layout",
            "Remap keyboard and remote shortcuts",
            self._handle_key_remapper,
            icon_dir / "remote.png"
        )
        layout.addWidget(keyremap_btn)
        self.menu_items.append(keyremap_btn)
        
        controller_btn = self._create_menu_button(
            "Controller layout", "Cursor speed, buttons and triggers",
            self._handle_controller_layout, icon_dir / "gamepad-connected.png")
        layout.addWidget(controller_btn)
        self.menu_items.append(controller_btn)
        from .controller_layout import ControllerInputDialog
        tester = self._create_menu_button(
            "Test controller", "See live stick movement, deadzones and button presses",
            lambda: ControllerInputDialog(self.launcher, self.launcher.joystick_manager).open(),
            icon_dir / "gamepad-connected.png")
        layout.addWidget(tester)
        self.menu_items.append(tester)

        from .profile_backup import profile_dialog
        for title, desc, callback, icon in (
            ("Back up profile", "Save library, lists, history, controls and custom artwork", lambda: profile_dialog(self.launcher.room, False), "backup.png"),
            ("Restore profile", "Load a Channelroom profile backup on next launch", lambda: profile_dialog(self.launcher.room, True), "restore.png"),
        ):
            control = self._create_menu_button(title, desc, callback, icon_dir/icon)
            layout.addWidget(control)
            self.menu_items.append(control)
        backup_btn = self._create_menu_button(
            "Backup Config",
            "Export your configuration",
            self._handle_backup,
            icon_dir / "backup.png"
        )
        layout.addWidget(backup_btn)
        self.menu_items.append(backup_btn)
        
        restore_btn = self._create_menu_button(
            "Restore Config",
            "Import configuration",
            self._handle_restore,
            icon_dir / "restore.png"
        )
        layout.addWidget(restore_btn)
        self.menu_items.append(restore_btn)
        
        reset_btn = self._create_menu_button(
            "Reset Settings",
            "Restore default settings",
            self._handle_reset,
            icon_dir / "reset.png"
        )
        layout.addWidget(reset_btn)
        self.menu_items.append(reset_btn)

        self.parental_control_btn = self._create_menu_button(
            "Parental Control",
            "Not configured",                    # valore iniziale
            self._handle_parental_control,
            icon_dir / "lock.png"
        )

        # Salviamo i riferimenti ai QLabel per poter aggiornare facilmente solo la descrizione
        self._parental_title_label = None
        self._parental_desc_label = None

        # Cerchiamo i due QLabel all'interno del pulsante
        for child in self.parental_control_btn.findChildren(QLabel):
            style = child.styleSheet()
            if "font-weight: bold" in style or "font-size" in style and "14px" in style:
                self._parental_title_label = child
            else:
                self._parental_desc_label = child

        layout.addWidget(self.parental_control_btn)
        self.menu_items.append(self.parental_control_btn)
        

        layout = self._add_section_title(sections, "Updates")
        #  UPDATE AVAILABLE

        self.update_available_btn = self._create_menu_button(
            "Update Available",
            "Checking...",
            self._handle_open_update,
            str(icon_dir / "update.png")
        )
        self.update_available_btn.setStyleSheet(f"""
            QPushButton {{
                background-color: #1a3a4a;
                border: 2px solid #cdd0d6;
                border-radius: {self.scaling.scale(16)}px;
                text-align: left;
            }}
            QPushButton:hover {{
                background-color: #1e4a5e;
                border-color: #81d4fa;
            }}
        """)
        self.update_available_btn.setVisible(False)
        layout.addWidget(self.update_available_btn)
        self.menu_items.append(self.update_available_btn)


        for title, description, callback in (
            ("Check for updates","Download, apply, and restart if an update is available",lambda: self.launcher.room.release_check.check(True)),
            ("Roll back Channelroom","Install an older official release and pause automatic update checks",lambda: self.launcher.room.release_check.choose_rollback()),
        ):
            button = self._create_menu_button(title,description,callback,str(icon_dir / ("config_files.png" if title == "Config" else "fullscreen.png")))
            layout.addWidget(button)
            self.menu_items.append(button)
            if title == "Check for updates":
                self.update_check_button = button
                self.update_status = QLabel()
                self.update_status.setStyleSheet(f"color:#f2f6fc; font-size:{max(20,self.scaling.scale_font(18))}px; font-weight:600; padding:8px;")
                self.update_status.setWordWrap(True)
                self.update_status.setTextFormat(Qt.TextFormat.PlainText)
                self.update_status.hide()
                layout.addWidget(self.update_status)
                self.update_action = QPushButton("Retry download and restart")
                self.update_action.setMinimumHeight(48)
                self.update_action.setCursor(Qt.CursorShape.PointingHandCursor)
                self.update_action.clicked.connect(lambda: self.launcher.room.release_check.apply_inline())
                layout.addWidget(self.update_action)
                self.update_action.hide()
        from PyQt6.QtCore import QSettings
        update_preferences = QSettings("Channelroom", "ReleaseCheck")
        downloads_toggle = self._create_toggle(
            "Find installers in Downloads", "Check this account’s Downloads folder locally for Channelroom setup files",
            update_preferences.value("scan_downloads", True, type=bool),
            lambda enabled: update_preferences.setValue("scan_downloads", enabled), icon_dir / "download.png")
        layout.addWidget(downloads_toggle)
        self.menu_items.append(downloads_toggle)
        # INFO 
        layout = self._add_section_title(sections, "Information")
        
        info_widget = self._create_info_widget()
        layout.addWidget(info_widget)

        if hasattr(info_widget, 'update_btn'):
            self.menu_items.append(info_widget.update_btn)
        diagnostics = self._create_menu_button(
            "Copy diagnostics", "Copy version, display, controller and recent error categories",
            self._copy_diagnostics, icon_dir / "backup.png")
        layout.addWidget(diagnostics)
        self.menu_items.append(diagnostics)
        
        sections.addStretch()
        
        return content

    def _copy_diagnostics(self):
        from .diagnostics import diagnostic_text
        QApplication.clipboard().setText(diagnostic_text(self.launcher))
        self.launcher.room.notice("Diagnostics copied", corner=True, timeout=2200)

    def _handle_wallpaper_toggle(self, enabled):
        """Gestisce il toggle del cambio automatico wallpaper"""
        self.config['auto_change_wallpaper'] = enabled
        if self.launcher:
            self.launcher.toggle_wallpaper_rotation(enabled)
        self.config_changed.emit(self.config)
        
    def _create_effect_selector(self, title, description, default_value, icon_path=None):
        """Selettore con radio buttons per gli effetti tile"""
        container = QWidget()
        # Altezza adattata per contenere 4 opzioni
        container.setFixedHeight(self.scaling.scale(180))
        
        container.setStyleSheet(f"""
            QWidget {{
                background-color: #2a2d33;
                border: 1px solid #63666c;
                border-radius: {self.scaling.scale(16)}px;
            }}
        """)
        
        main_layout = QVBoxLayout(container)
        main_layout.setSpacing(self.scaling.scale(8))
        main_layout.setContentsMargins(
            self.scaling.scale(15), 
            self.scaling.scale(10), 
            self.scaling.scale(15), 
            self.scaling.scale(10)
        )
        
        
        header_layout = QHBoxLayout()
        header_layout.setSpacing(self.scaling.scale(12))
        
        if icon_path and Path(icon_path).exists():
            icon_label = QLabel()
            pixmap = QPixmap(str(icon_path))
            if not pixmap.isNull():
                scaled_pixmap = pixmap.scaled(
                    self.scaling.scale(40), 
                    self.scaling.scale(40), 
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation
                )
                icon_label.setPixmap(scaled_pixmap)
                icon_label.setFixedSize(self.scaling.scale(40), self.scaling.scale(40))
                icon_label.setStyleSheet("background: transparent; border: none;")
                header_layout.addWidget(icon_label)
        
        text_layout = QVBoxLayout()
        text_layout.setSpacing(self.scaling.scale(3))
        
        title_label = QLabel(title)
        title_label.setStyleSheet(f"""
            QLabel {{
                color: white;
                font-size: {self.scaling.scale_font(14)}px;
                font-weight: bold;
                background: transparent;
                border: none;
            }}
        """)
        text_layout.addWidget(title_label)
        
        desc_label = QLabel(description)
        desc_label.setStyleSheet(f"""
            QLabel {{
                color: #b8c5dd;
                font-size: {self.scaling.scale_font(12)}px;
                background: transparent;
                border: none;
            }}
        """)
        text_layout.addWidget(desc_label)
        
        header_layout.addLayout(text_layout)
        header_layout.addStretch()
        
        main_layout.addLayout(header_layout)
        
        #  RADIO 
        radio_layout = QVBoxLayout()
        radio_layout.setSpacing(self.scaling.scale(5))
        radio_layout.setContentsMargins(self.scaling.scale(45), 0, 0, 0) 
        
        effects = [
            ("None", "none", "No animation"),
            ("Border Pulse", "border", "Subtle border pulsing (recommended)"),
            ("Glow Effect", "glow", "Opacity fade effect"),
            ("Scale Pulse", "pulse", "Size pulsing effect"),
        ]
        
        button_group = QButtonGroup(container)
        radio_buttons = []
        
        for name, effect_id, tooltip in effects:
            radio = QRadioButton(name)
            radio.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            radio.setToolTip(tooltip)
            
            radio.setStyleSheet(f"""
                QRadioButton {{
                    color: #ccc;
                    font-size: {self.scaling.scale_font(12)}px;
                    spacing: {self.scaling.scale(8)}px;
                    background: transparent;
                    border: none;
                }}
                QRadioButton::indicator {{
                    width: {self.scaling.scale(16)}px;
                    height: {self.scaling.scale(16)}px;
                    border: 2px solid #666;
                    border-radius: {self.scaling.scale(16)}px;
                    background-color: #1c1f25;
                }}
                QRadioButton::indicator:checked {{
                    background-color: #cdd0d6;
                    border-color: #cdd0d6;
                }}
                QRadioButton::indicator:hover {{
                    border-color: #cdd0d6;
                }}
            """)
            
            if effect_id == default_value:
                radio.setChecked(True)
            
            radio.toggled.connect(lambda checked, eid=effect_id: 
                self._handle_effect_change(eid) if checked else None)
            
            button_group.addButton(radio)
            radio_buttons.append(radio)
            radio_layout.addWidget(radio)
        
        main_layout.addLayout(radio_layout)
        
        # Salva riferimenti per compatibilità
        container.radio_buttons = radio_buttons
        container.button_group = button_group
        
        return container    
    def _create_footer(self):
        """Footer con stile coerente"""
        footer = QWidget()
        footer.setFixedHeight(self.scaling.scale(60))
        footer.setStyleSheet("""
            QWidget {
                background-color: #2a2d33;
                border-top: 1px solid #63666c;
                border-left: none;
            }
        """)
        
        layout = QHBoxLayout(footer)
        layout.setContentsMargins(
            self.scaling.scale(30), 
            self.scaling.scale(15), 
            self.scaling.scale(30), 
            self.scaling.scale(15)
        )
        
        hint = QLabel("Navigate: ↑↓ | Select: Enter/A | Close: Esc/B/Start")
        hint.setStyleSheet(f"""
            color: #b8c5dd;
            font-size: {self.scaling.scale_font(11)}px;
            background: transparent;
            border: none;
        """)
        layout.addWidget(hint)
        
        return footer
        
    def _add_section_title(self, layout, text):
        header = QPushButton("▾  " + text)
        header.setAccessibleName(text)
        header.setProperty("actionHeight", self.scaling.scale(50))
        header.setCheckable(True)
        header.setChecked(True)
        layout.addWidget(header)
        self.menu_items.append(header)
        section = QWidget()
        children = QVBoxLayout(section)
        children.setContentsMargins(self.scaling.scale(9),0,0,self.scaling.scale(6))
        children.setSpacing(self.scaling.scale(11))
        layout.addWidget(section)
        self.section_headers[header] = section

        def expand(opened):
            section.setVisible(opened)
            header.setText(("▾  " if opened else "▸  ") + text)
            self.current_index = self.menu_items.index(header)
            self.update_focus()
            header.setFocus(Qt.FocusReason.OtherFocusReason)
            self._ensure_visible()

        header.toggled.connect(expand)
        return children

    def _toggle_website_passwords(self):
        enabled = not self.launcher.config_data.get("save_website_passwords", False)
        self.launcher.config_data["save_website_passwords"] = enabled
        self.launcher.save_config()
        browser = self.launcher.room.browser
        if hasattr(browser, "apply_password_preference"):
            browser.apply_password_preference()
        self._refresh_website_passwords()

    def _refresh_website_passwords(self):
        enabled = self.launcher.config_data.get("save_website_passwords", False)
        status = "On" if enabled else "Off"
        self._update_btn_desc(self.website_passwords, f"{status}  ·  Save passwords in this app’s browser profile")
        
    def _create_menu_button(self, title, description, callback, icon_path=None):
        """Pulsante menu con supporto icone"""
        btn = QPushButton()
        btn.setProperty("actionHeight", self.scaling.scale(70))
        btn.setMinimumHeight(self.scaling.scale(70))
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        
        btn_layout = QHBoxLayout(btn)
        btn_layout.setContentsMargins(
            self.scaling.scale(15), 
            self.scaling.scale(10), 
            self.scaling.scale(15), 
            self.scaling.scale(10)
        )
        btn_layout.setSpacing(self.scaling.scale(12))
        
        
        if icon_path and Path(icon_path).exists():
            icon_label = QLabel()
            pixmap = QPixmap(str(icon_path))  
            if not pixmap.isNull():
                scaled_pixmap = pixmap.scaled(
                    self.scaling.scale(40), 
                    self.scaling.scale(40), 
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation
                )
                icon_label.setPixmap(scaled_pixmap)
                icon_label.setFixedSize(self.scaling.scale(40), self.scaling.scale(40))
                icon_label.setStyleSheet("background: transparent; border: none;")
                btn_layout.addWidget(icon_label)
                
        
        # TESTO 
        text_layout = QVBoxLayout()
        text_layout.setSpacing(self.scaling.scale(5))
        
        title_label = QLabel(title)
        title_label.setStyleSheet(f"""
            QLabel {{
                color: white;
                font-size: {self.scaling.scale_font(14)}px;
                font-weight: bold;
                background: transparent;
                border: none;
            }}
        """)
        text_layout.addWidget(title_label)
        
        desc_label = QLabel(description)
        desc_label.setStyleSheet(f"""
            QLabel {{
                color: #b8c5dd;
                font-size: {self.scaling.scale_font(12)}px;
                background: transparent;
                border: none;
            }}
        """)
        text_layout.addWidget(desc_label)
        
        btn_layout.addLayout(text_layout)
        btn_layout.addStretch()
        
        btn.setStyleSheet(f"""
            QPushButton {{
                min-height: {self.scaling.scale(70)}px;
                padding: 0;
                background-color: #2a2d33;
                border: 1px solid #63666c;
                border-radius: {self.scaling.scale(16)}px;
                text-align: left;
            }}
            QPushButton:hover {{
                background-color: #3f4248;
            }}
        """)
        
        btn.clicked.connect(callback)
        btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        
        return btn
        
    def _create_toggle(self, title, description, default_value, callback, icon_path=None):
        """Toggle migliorato con animazione scorrevole"""
        container = QWidget()
        container.setMinimumHeight(self.scaling.scale(70))
        
        container.setStyleSheet(f"""
            QWidget {{
                background-color: #2a2d33;
                border: 1px solid #63666c;
                border-radius: {self.scaling.scale(16)}px;
            }}
        """)
        
        layout = QHBoxLayout(container)
        layout.setSpacing(self.scaling.scale(12))
        layout.setContentsMargins(
            self.scaling.scale(15), 
            self.scaling.scale(10), 
            self.scaling.scale(15), 
            self.scaling.scale(10)
        )
        if icon_path and Path(icon_path).exists():
            icon_label = QLabel()
            pixmap = QPixmap(str(icon_path))
            if not pixmap.isNull():
                scaled_pixmap = pixmap.scaled(
                    self.scaling.scale(40), 
                    self.scaling.scale(40), 
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation
                )
                icon_label.setPixmap(scaled_pixmap)
                icon_label.setFixedSize(self.scaling.scale(40), self.scaling.scale(40))
                icon_label.setStyleSheet("background: transparent; border: none;")
                layout.addWidget(icon_label)
                

        text_layout = QVBoxLayout()
        text_layout.setSpacing(self.scaling.scale(5))
        
        title_label = QLabel(title)
        title_label.setWordWrap(True)
        title_label.setStyleSheet(f"""
            QLabel {{
                color: white;
                font-size: {self.scaling.scale_font(14)}px;
                font-weight: bold;
                background: transparent;
                border: none;
            }}
        """)
        text_layout.addWidget(title_label)
        
        desc_label = QLabel(description)
        desc_label.setWordWrap(True)
        desc_label.setStyleSheet(f"""
            QLabel {{
                color: #b8c5dd;
                font-size: {self.scaling.scale_font(12)}px;
                background: transparent;
                border: none;
            }}
        """)
        text_layout.addWidget(desc_label)
        
        layout.addLayout(text_layout, 1)
        
        # Usa il nuovo toggle animato
        toggle = AnimatedToggle(self.scaling)
        toggle.setChecked(default_value)
        
        # Wrapper per il callback
        def on_toggle_changed(event):
            toggle.setChecked(not toggle.isChecked())
            callback(toggle.isChecked())
            super(AnimatedToggle, toggle).mousePressEvent(event)
        
        def click_row(event):
            if event.button() == Qt.MouseButton.LeftButton:
                toggle.setChecked(not toggle.isChecked())
                callback(toggle.isChecked())
                event.accept()
        toggle.mousePressEvent = click_row
        container.mousePressEvent = click_row
        container.setCursor(Qt.CursorShape.PointingHandCursor)
        for label in container.findChildren(QLabel):
            label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        
        layout.addWidget(toggle)
        
        container._on_enter_press = lambda: (toggle.setChecked(not toggle.isChecked()), callback(toggle.isChecked()))
        container.checkbox = toggle  
        return container

    def _create_slider(self, title, description, default_value, min_val, max_val, callback, icon_path=None, default_reset_value=None, value_suffix="%"):
        """Slider con stile coerente + bottone reset. default_value/min_val/max_val sono valori raw (es. 0-100)."""
        if default_reset_value is None:
            default_reset_value = default_value

        container = QWidget()
        container.setFixedHeight(self.scaling.scale(100))

        container.setStyleSheet(f"""
            QWidget {{
                background-color: #2a2d33;
                border: 1px solid #63666c;
                border-radius: {self.scaling.scale(16)}px;
            }}
        """)

        outer_layout = QVBoxLayout(container)
        outer_layout.setSpacing(self.scaling.scale(6))
        outer_layout.setContentsMargins(
            self.scaling.scale(15),
            self.scaling.scale(10),
            self.scaling.scale(15),
            self.scaling.scale(10)
        )

        top_layout = QHBoxLayout()
        top_layout.setSpacing(self.scaling.scale(12))

        if icon_path:
            icon_size = self.scaling.scale(40)
            pixmap = QPixmap(str(icon_path)) if Path(icon_path).exists() else None
            icon_label = QLabel()
            icon_label.setFixedSize(icon_size, icon_size)
            icon_label.setStyleSheet("background: transparent; border: none;")
            if pixmap is not None and not pixmap.isNull():
                scaled_pixmap = pixmap.scaled(
                    icon_size,
                    icon_size,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation
                )
                icon_label.setPixmap(scaled_pixmap)
            # Se il file non esiste ancora, la QLabel resta vuota ma occupa
            # comunque lo slot: la riga resta allineata con le altre voci del
            # menu che hanno già la loro icona in assets/icons.
            top_layout.addWidget(icon_label)

        text_layout = QVBoxLayout()
        text_layout.setSpacing(self.scaling.scale(5))

        title_label = QLabel(title)
        title_label.setStyleSheet(f"""
            QLabel {{
                color: white;
                font-size: {self.scaling.scale_font(14)}px;
                font-weight: bold;
                background: transparent;
                border: none;
            }}
        """)
        text_layout.addWidget(title_label)

        desc_label = QLabel(description)
        desc_label.setStyleSheet(f"""
            QLabel {{
                color: #b8c5dd;
                font-size: {self.scaling.scale_font(12)}px;
                background: transparent;
                border: none;
            }}
        """)
        text_layout.addWidget(desc_label)

        top_layout.addLayout(text_layout)
        top_layout.addStretch()

        value_label = QLabel(f"{int(default_value)}{value_suffix}")
        value_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        value_font = QFont()
        value_font.setPixelSize(self.scaling.scale_font(13))
        value_font.setBold(True)
        value_label.setFont(value_font)
        # Larghezza fissa calcolata sulla stringa più larga possibile
        # ("100%") con il font effettivo, non un valore arbitrario: cosi la
        # label non cambia mai dimensione passando da 1-2-3 a 4 caratteri
        # senza però riservare più spazio del necessario (che altrimenti fa
        # uscire il contenitore dall'area visibile).
        widest_text = f"100{value_suffix}"
        value_label.setFixedWidth(
            QFontMetrics(value_font).horizontalAdvance(widest_text) + self.scaling.scale(2)
        )
        value_label.setStyleSheet(f"""
            QLabel {{
                color: #cdd0d6;
                font-size: {self.scaling.scale_font(13)}px;
                font-weight: bold;
                background: transparent;
                border: none;
            }}
        """)
        top_layout.addWidget(value_label)

        reset_btn = QPushButton("↺")
        reset_btn.setFixedSize(self.scaling.scale(28), self.scaling.scale(28))
        reset_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        reset_btn.setToolTip("Reset to default")
        reset_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        reset_btn.setStyleSheet(f"""
            QPushButton {{
                color: #ccc;
                background-color: #3f4248;
                border: 1px solid #465677;
                border-radius: {self.scaling.scale(14)}px;
                font-size: {self.scaling.scale_font(14)}px;
            }}
            QPushButton:hover {{
                background-color: #465677;
                color: white;
            }}
        """)
        top_layout.addWidget(reset_btn)

        outer_layout.addLayout(top_layout)

        slider = QSlider(Qt.Orientation.Horizontal)
        slider.setMinimum(min_val)
        slider.setMaximum(max_val)
        slider.setValue(int(default_value))
        slider.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        slider.setStyleSheet(SLIDERS)

        def on_slider_moved(v):
            value_label.setText(f"{v}{value_suffix}")
            callback(v)

        slider.valueChanged.connect(on_slider_moved)

        def do_reset():
            slider.setValue(int(default_reset_value))

        reset_btn.clicked.connect(do_reset)

        outer_layout.addWidget(slider)

        container.slider = slider
        container.value_label = value_label
        container._default_reset_value = int(default_reset_value)

        def on_enter_press():
            # Enter/click sul container resetta lo slider al valore di default
            do_reset()

        container._on_enter_press = on_enter_press

        step = max(1, (max_val - min_val) // 20)

        def on_left():
            slider.setValue(max(min_val, slider.value() - step))

        def on_right():
            slider.setValue(min(max_val, slider.value() + step))

        container._on_left_press = on_left
        container._on_right_press = on_right

        return container

    def _create_info_widget(self):
        """Widget info con stile coerente"""
        info_widget = QWidget()
        info_widget.setStyleSheet(f"""
            QWidget {{
                background-color: #2a2d33;
                border: 1px solid #63666c;
                border-radius: {self.scaling.scale(16)}px;
                padding: {self.scaling.scale(15)}px;
            }}
        """)
        info_layout = QVBoxLayout(info_widget)
        info_layout.setSpacing(self.scaling.scale(8))

        # Pulsante Check for Updates con icona GitHub
        update_btn = QPushButton("  View on GitHub")
        update_btn.setFixedHeight(self.scaling.scale(50))
        update_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        
        # Carica l'icona GitHub
        icon_path = Path("assets/icons/github.png")
        if icon_path.exists():
            icon = QIcon(str(icon_path))
            update_btn.setIcon(icon)
            update_btn.setIconSize(QSize(self.scaling.scale(20), self.scaling.scale(20)))
        
        update_btn.setStyleSheet(f"""
            QPushButton {{
                background-color: #3f4248;
                border: 2px solid #465677;
                border-radius: {self.scaling.scale(6)}px;
                color: white;
                font-size: {self.scaling.scale_font(13)}px;
                font-weight: bold;
                text-align: left;
                padding-left: {self.scaling.scale(12)}px;
                padding-right: {self.scaling.scale(12)}px;
            }}
            QPushButton:hover {{
                background-color: #465677;
                border-color: #666;
            }}
        """)
        
        update_btn.clicked.connect(self._open_github)
        update_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        
        info_layout.addWidget(update_btn)
        
        from .channelroom_release import VERSION
        version_label = QLabel(f"Channelroom {VERSION}")
        version_label.setStyleSheet(f"color: white; font-size: {self.scaling.scale_font(13)}px;")
        info_layout.addWidget(version_label)
  
        author_label = QLabel("Channelroom by VirdsEyeBiew")
        author_label.setStyleSheet(f"color: #b8c5dd; font-size: {self.scaling.scale_font(12)}px;")
        info_layout.addWidget(author_label)
        
        self.apps_count_label = QLabel("Library tiles")
        self.apps_count_label.setStyleSheet(f"color: #888; font-size: {self.scaling.scale_font(11)}px;")
        info_layout.addWidget(self.apps_count_label)
        info_widget.update_btn = update_btn
        return info_widget
        
    # ===== HANDLERS =====
    
    def _handle_api_key(self):
        if not self.launcher:
            return
        self.close_menu()
        QTimer.singleShot(350, self.launcher.set_api_key)
        
    def _handle_scan(self):
        if not self.launcher:
            return
        self.close_menu()
        QTimer.singleShot(350, self.launcher.scan_programs)
        
    def _handle_add_app(self):
        if not self.launcher:
            return
        self.close_menu()
        QTimer.singleShot(350, self.launcher.add_app)
        
    def _handle_download_covers(self):
        if not self.launcher:
            return
        self.close_menu()
        QTimer.singleShot(350, self.launcher.download_covers_for_existing_apps)
        
    def _handle_background(self):
        if not self.launcher:
            return
        self.close_menu()
        QTimer.singleShot(350, self.launcher.set_background)

    def _open_github(self):
        room = self.launcher.room
        self.close_menu()
        room.navigate("https://github.com/VirdsEyeBiew/Channelroom-TV-Launcher-for-PC")
        
    
    def _handle_open_update(self):
        """Apre la release page dell'aggiornamento disponibile nel browser"""
        url = getattr(self, '_update_release_url',
                      "https://github.com/VirdsEyeBiew/Channelroom-TV-Launcher-for-PC/releases/latest")
        room = self.launcher.room
        self.close_menu()
        room.navigate(url)

    def _refresh_update_button(self, launcher):
        """Mostra/aggiorna il pulsante update se il launcher ha rilevato un aggiornamento"""
        if not hasattr(self, 'update_available_btn'):
            return
        update_info = getattr(launcher, '_update_info', None)
        if update_info:
            latest_tag  = update_info.get('latest_tag', '')
            release_url = update_info.get('release_url', '')
            current_ver = update_info.get('current_version', '')
            # Aggiorna il sottotesto con le versioni 
            self._update_btn_desc(
                self.update_available_btn,
                f"v{current_ver.lstrip('vV')}  ->  {latest_tag}  |  Click to download"
            )
            self._update_release_url = release_url
            self.update_available_btn.setVisible(True)
        else:
            self.update_available_btn.setVisible(False)

    def _update_btn_desc(self, btn, new_desc):
        """Aggiorna la QLabel descrizione dentro un pulsante creato con _create_menu_button"""
        btn_layout = btn.layout()
        if not btn_layout:
            return
        for i in range(btn_layout.count()):
            item = btn_layout.itemAt(i)
            if item and item.layout():
                vbox = item.layout()
                if vbox.count() >= 2:
                    desc_item = vbox.itemAt(1)
                    if desc_item and desc_item.widget():
                        desc_item.widget().setText(new_desc)
                        return

    def _handle_carousel_position(self, value):
        """Chiamato quando lo slider di posizione verticale del carosello cambia (0=top, 100=bottom)"""
        self.config['carousel_vertical_position'] = value
        if self.launcher and hasattr(self.launcher, 'set_carousel_vertical_position'):
            self.launcher.set_carousel_vertical_position(value)

    def _handle_toggle(self, key, value):
        self.config[key] = value
        
        if self.launcher:
            
            self.launcher.config_data[key] = value
            self.launcher.save_config()
            
            if key == "auto_download":
                worker = self.launcher.cover_download_worker
                if not value and worker and worker.isRunning() and not self.launcher.progress_dialog:
                    worker.stop()
                if value and hasattr(self.launcher, "room"):
                    self.launcher.room.queue_art()
            elif key == 'show_clock':
                self.launcher.toggle_clock_visibility(value)
            elif key == "gamepad_cursor_snap" and getattr(self.launcher, "room", None):
                manager = self.launcher.joystick_manager
                self.launcher.room.sync_browser_cursor(manager.hidden_pointer_at is not None)

            elif key == 'sound_effects':
                self.launcher.sound_manager.set_enabled(value)
                if value:
                    self.launcher.sound_manager.select()
            elif key == 'tile_glow':
                if getattr(self.launcher,'room',None):
                    self.launcher.room.set_tile_glow(value)
                # Ferma TUTTI i glow esistenti 
                if hasattr(self.launcher, 'tiles'):
                    for tile in self.launcher.tiles:
                        if hasattr(tile, 'glow_effect') and tile.glow_effect:
                            # Ferma il timer interno
                            if hasattr(tile.glow_effect, 'timer') and tile.glow_effect.timer:
                                try:
                                    tile.glow_effect.timer.stop()
                                    tile.glow_effect.timer.deleteLater()
                                except:
                                    pass
                            
                            # Ferma l'effetto
                            try:
                                tile.glow_effect.stop()
                            except:
                                pass
                            
                            # Elimina riferimento
                            tile.glow_effect = None
                
                
                # Questo riattiva il glow senza ricostruire tutto il carosello
                if hasattr(self.launcher, 'tiles') and hasattr(self.launcher, 'current_index'):
                    for i, tile in enumerate(self.launcher.tiles):
                        is_focused = (tile.app_index == self.launcher.current_index)
                        # Ri-applica lo stato focused corrente
                        # Questo triggera la logica del glow in base alla config aggiornata
                        tile.set_focused(is_focused)
                
                if value:
                    self.launcher.sound_manager.select()

    def _handle_backup(self):
        """Esporta TUTTA la configurazione in un file JSON"""
        if not self.launcher:
            return
            
        file_path, _ = QFileDialog.getSaveFileName(
            self,
            "Export Configuration",
            str(Path.home() / "launcher_backup.json"),
            "JSON Files (*.json);;All Files (*.*)"
        )
        
        if file_path:
            try:
                # Get key mappings from the mapper. Reuse the KeyMapper's own
                # resolved path rather than re-deriving a relative one: the
                # launcher chdir's into its install folder at startup, so a
                # bare Path("key_mappings.json") here would point at a
                # different file than the one the live KeyMapper reads from
                # (%APPDATA%\TVLauncher\key_mappings.json on Windows).
                key_mappings_data = None
                key_mappings_file = getattr(
                    getattr(self.launcher, 'key_mapper', None), 'config_file', None
                ) or Path("key_mappings.json")
                if key_mappings_file.exists():
                    with open(key_mappings_file, 'r') as f:
                        key_mappings_data = json.load(f)
                
                # Salva TUTTO dal launcher
                complete_config = {
                    'apps': self.launcher.apps,
                    'steamgriddb_api_key': self.launcher.steamgriddb_api_key,
                    'show_clock': self.launcher.config_data.get('show_clock', True),
                    'sound_effects': self.launcher.config_data.get('sound_effects', True),
                    'fullscreen': self.launcher.config_data.get('fullscreen', True),
                    'gamepad_cursor_snap': self.launcher.config_data.get('gamepad_cursor_snap',False),
                    'tile_glow': self.launcher.config_data.get('tile_glow', True),
                    'show_weather': self.launcher.config_data.get('show_weather', True),
                    'key_mappings': key_mappings_data,
                }
                
                
                if hasattr(self.launcher, 'weather_widget') and self.launcher.weather_widget:
                    complete_config['weather_city'] = getattr(self.launcher.weather_widget, 'city', 'Milan')
                    complete_config['weather_region'] = self.launcher.config_data.get('weather_region','')
                    complete_config['weather_country_code'] = getattr(self.launcher.weather_widget, 'country_code', 'IT')
                    complete_config['weather_units'] = getattr(self.launcher.weather_widget, 'units', 'metric')
                else:
                    complete_config['weather_city'] = self.launcher.config_data.get('weather_city', 'Milan')
                    complete_config['weather_region'] = self.launcher.config_data.get('weather_region','')
                    complete_config['weather_country_code'] = self.launcher.config_data.get('weather_country_code', 'IT')
                    complete_config['weather_units'] = self.launcher.config_data.get('weather_units', 'metric')
                
                
                if hasattr(self.launcher, 'background_manager') and self.launcher.background_manager is not None:
                    bg_config = self.launcher.background_manager.get_config()
                    complete_config.update(bg_config)
                else:
                    # Fallback: usa valori dal config_data
                    complete_config['background'] = self.launcher.config_data.get('background', '')
                    complete_config['auto_change_wallpaper'] = self.launcher.config_data.get('auto_change_wallpaper', False)
                    complete_config['wallpaper_interval'] = self.launcher.config_data.get('wallpaper_interval', 180000)

                if hasattr(self.launcher, 'video_wallpaper_manager') and self.launcher.video_wallpaper_manager is not None:
                    complete_config['video_wallpaper'] = self.launcher.video_wallpaper_manager.get_config()
                else:
                    complete_config['video_wallpaper'] = self.launcher.config_data.get('video_wallpaper', {})
                
                
                
                with open(file_path, 'w', encoding='utf-8') as f:
                    json.dump(complete_config, f, indent=2, ensure_ascii=False)
                
                self._show_success_dialog(
                    "✅ Export Complete",
                    f"Configuration exported successfully!\n\n"
                    f"📦 Exported:\n"
                    f"  • {len(complete_config['apps'])} apps\n"
                    f"  • Background image\n"
                    f"  • API Key\n"
                    f"  • Key mappings\n"
                    f"  • Weather settings\n"
                    f"  • All settings"
                )
                
            except Exception as e:
                self._show_error_dialog("Export Failed", f"Failed to export configuration:\n\n{str(e)}")
                
    def _handle_restore(self):
        """Ripristina TUTTA la configurazione da un file JSON"""
        if not self.launcher:
            return
            
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Import Configuration",
            str(Path.home()),
            "JSON Files (*.json);;All Files (*.*)"
        )
        
        if not file_path:
            return
            
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                imported_config = json.load(f)
            
            # Mostra cosa verrà importato usando il nuovo dialog
            apps_count = len(imported_config.get('apps', []))
            has_background = bool(imported_config.get('background'))
            has_api_key = bool(imported_config.get('steamgriddb_api_key'))
            has_key_mappings = bool(imported_config.get('key_mappings'))
            
            # Usa il nuovo dialog di conferma stilizzato
            if self._show_confirm_dialog(
                "⚠️ Confirm Restore",
                f"This will REPLACE your current configuration:\n\n"
                f"📦 Will import:\n"
                f"  • {apps_count} apps\n"
                f"  • Background: {'Yes' if has_background else 'No'}\n"
                f"  • API Key: {'Yes' if has_api_key else 'No'}\n"
                f"  • Key Mappings: {'Yes' if has_key_mappings else 'No'}\n"
                f"  • All settings\n\n"
                f"⚠️ Current data will be OVERWRITTEN!\n\n"
                f"Continue?"
            ):
                # STEP 1: Pulisci tiles esistenti PRIMA del restore
                if hasattr(self.launcher, 'tiles'):
                    for tile in self.launcher.tiles:
                        if hasattr(tile, 'glow_effect') and tile.glow_effect:
                            try:
                                tile.glow_effect.stop()
                                tile.glow_effect = None
                            except:
                                pass
                        
                        if hasattr(tile, 'shadow'):
                            try:
                                tile.setGraphicsEffect(None)
                            except:
                                pass
                
                if hasattr(self.launcher, 'tiles'):
                    for tile in self.launcher.tiles:
                        tile.setParent(None)
                        tile.deleteLater()
                    self.launcher.tiles.clear()
                
                # STEP 2: Ripristina TUTTO
                self.launcher.apps = imported_config.get('apps', [])
                
                if hasattr(self.launcher, 'background_manager') and self.launcher.background_manager is not None:
                    self.launcher.background_manager.background_image = imported_config.get('background', '')
                    self.launcher.background_manager.auto_change_wallpaper = imported_config.get('auto_change_wallpaper', False)
                    self.launcher.background_manager.wallpaper_interval = imported_config.get('wallpaper_interval', 180000)

                if hasattr(self.launcher, 'video_wallpaper_manager') and self.launcher.video_wallpaper_manager is not None:
                    was_enabled = self.launcher.video_wallpaper_manager.enabled
                    self.launcher.video_wallpaper_manager.load_config(
                        {'video_wallpaper': imported_config.get('video_wallpaper', {})}
                    )
                    if self.launcher.video_wallpaper_manager.enabled != was_enabled:
                        self.launcher.video_wallpaper_manager.toggle_enabled(
                            self.launcher.video_wallpaper_manager.enabled
                        )
                
                self.launcher.steamgriddb_api_key = imported_config.get('steamgriddb_api_key', '')
                
                # Restore key mappings. Write to the KeyMapper's own resolved
                # path (see the export code above for why a relative path
                # here would silently target the wrong file).
                if imported_config.get('key_mappings'):
                    key_mappings_file = getattr(
                        getattr(self.launcher, 'key_mapper', None), 'config_file', None
                    ) or Path("key_mappings.json")
                    with open(key_mappings_file, 'w') as f:
                        json.dump(imported_config['key_mappings'], f, indent=2)
                    # Reload mappings
                    if hasattr(self.launcher, 'key_mapper'):
                        self.launcher.key_mapper.load_mappings()
            
                # STEP 3: Aggiorna config_data
                self.launcher.config_data = {
                    'apps': self.launcher.apps,
                    'steamgriddb_api_key': self.launcher.steamgriddb_api_key,
                    'show_clock': imported_config.get('show_clock', True),
                    'sound_effects': imported_config.get('sound_effects', True),
                    'fullscreen': imported_config.get('fullscreen', True),
                    'gamepad_cursor_snap': imported_config.get('gamepad_cursor_snap',False),
                    'tile_glow': imported_config.get('tile_glow', True),
                    'show_weather': imported_config.get('show_weather', False),
                    'weather_city': imported_config.get('weather_city', 'Milan'),
                    'weather_region': imported_config.get('weather_region',''),
                    'weather_country_code': imported_config.get('weather_country_code', 'IT'),
                    'weather_units': imported_config.get('weather_units', 'metric'),
                }
                
                
                if hasattr(self.launcher, 'weather_widget') and self.launcher.weather_widget:
                    weather_city = imported_config.get('weather_city', 'Milan')
                    weather_country = imported_config.get('weather_country_code', 'IT')
                    weather_units = imported_config.get('weather_units', 'metric')
                    show_weather = imported_config.get('show_weather', False)
                    
                    # Applica la configurazione
                    self.launcher.weather_widget.set_location(weather_city, weather_country, imported_config.get("weather_region",""))
                    self.launcher.weather_widget.set_units(weather_units)
                    self.launcher.weather_widget.setVisible(show_weather)
                
                
                if hasattr(self.launcher, 'background_manager') and self.launcher.background_manager is not None:
                    self.launcher.config_data.update(self.launcher.background_manager.get_config())
                else:
                    self.launcher.config_data['background'] = imported_config.get('background', '')
                    self.launcher.config_data['auto_change_wallpaper'] = imported_config.get('auto_change_wallpaper', False)
                    self.launcher.config_data['wallpaper_interval'] = imported_config.get('wallpaper_interval', 180000)

                if hasattr(self.launcher, 'video_wallpaper_manager') and self.launcher.video_wallpaper_manager is not None:
                    self.launcher.config_data['video_wallpaper'] = self.launcher.video_wallpaper_manager.get_config()
                else:
                    self.launcher.config_data['video_wallpaper'] = imported_config.get('video_wallpaper', {})
            
                # STEP 4: Reset index e backup categorie
                self.launcher.current_index = 0
                
                # Rimuovi backup se esiste
                if hasattr(self.launcher, '_all_apps_backup'):
                    delattr(self.launcher, '_all_apps_backup')
                
                # STEP 5: Salva su disco
                self.launcher.save_config()
                
                # STEP 6: Aggiorna UI
                self.launcher.update_background()
                
                # Aggiorna ImageManager con nuova API key
                self.launcher.image_manager.api_key = self.launcher.steamgriddb_api_key
                
                # STEP 7: Ricostruisci carousel 
                self.launcher.build_infinite_carousel()
                
                # STEP 8: Sincronizza toggle nel menu settings
                self._sync_toggles_from_config(self.launcher.config_data)
                
                
                if hasattr(self, 'weather_btn') and hasattr(self.weather_btn, '_refresh_toggle'):
                    self.weather_btn._refresh_toggle()
                
                # Aggiorna conteggio app
                if hasattr(self, 'apps_count_label'):
                    self.apps_count_label.setText(f"Library tiles: {len(self.launcher.room.apps.keys() - self.launcher.room.removed)}" if hasattr(self.launcher,"room") else "Library tiles")
                
                self._show_success_dialog(
                    "✅ Restore Complete",
                    f"Configuration restored successfully!\n\n"
                    f"📦 Imported {apps_count} apps"
                    + ("\n🎮 Key mappings restored" if has_key_mappings else "")
                )
                
        except json.JSONDecodeError:
            self._show_error_dialog(
                "Invalid File",
                "Invalid JSON file!\n\nPlease select a valid backup file."
            )
        except Exception as e:
            self._show_error_dialog("Restore Failed", f"Failed to import configuration:\n\n{str(e)}")
                
    def _handle_open_config_folder(self):
        """Apre la cartella di configurazione nel file manager"""
        import platform
        import subprocess
        import os

        # Determina USER_DATA_DIR in base all'OS
        if platform.system() == "Windows":
            config_dir = Path(os.environ.get('APPDATA', Path.home())) / 'Channelroom'
        else:
            xdg = Path(os.environ.get('XDG_CONFIG_HOME', Path.home() / '.config'))
            config_dir = xdg / 'Channelroom'

        config_dir.mkdir(parents=True, exist_ok=True)

        try:
            if platform.system() == "Windows":
                os.startfile(str(config_dir))
            elif platform.system() == "Darwin":
                subprocess.Popen(["open", str(config_dir)])
            else:
                subprocess.Popen(["xdg-open", str(config_dir)])
        except Exception as e:
            self._show_error_dialog("Error", f"Cannot open folder:\n{config_dir}\n\n{e}")

    def _handle_reset(self):
        """Mostra dialog per scegliere tipo di reset"""
        dialog = ResetDialog(self.launcher, self.scaling, self)
        
        if dialog.exec() == QDialog.DialogCode.Accepted:
            reset_type = dialog.get_reset_type()
            
            if reset_type == "soft":
                self._do_soft_reset()
            elif reset_type == "full":
                self._do_full_reset()

    def _do_soft_reset(self):
        """Reset solo impostazioni (mantiene apps, background, API key)"""
        if self._show_confirm_dialog(
            "🔄 Soft Reset",
            "This will reset only preferences:\n\n"
            "✅ Your apps will be PRESERVED\n"
            "✅ Background will be PRESERVED\n"
            "✅ API Key will be PRESERVED\n\n"
            "  Settings reset to:\n"
            "  • Show Clock → ON\n"
            "  • Sound Effects → OFF\n"
            "  • Fullscreen → ON\n\n"
            "Continue?"
        ):
            # Mantiene apps, background, API key
            default_settings = {
                'show_clock': True,
                'sound_effects': True,
            'auto_download': True,
                'fullscreen': True,
                'carousel_vertical_position': 50,
                
            }
            
            # Aggiorna solo i settings, non tocca apps/background/api
            self.launcher.config_data.update(default_settings)
            
            # Salva
            self.launcher.save_config()
            
            # Sincronizza toggle
            self._sync_toggles_from_config(default_settings)
            
            # Applica visivamente
            self.launcher.toggle_clock_visibility(True)
            if hasattr(self.launcher, 'set_carousel_vertical_position'):
                self.launcher.set_carousel_vertical_position(50)
            
            self._show_success_dialog(
                "✅ Soft Reset Complete",
                f"Settings reset to default!\n\n"
                f"✅ Your {len(self.launcher.apps)} apps are safe\n"
                f"✅ Background preserved\n"
                f"✅ API Key preserved"
            )

    def _do_full_reset(self):
        """Reset COMPLETO: cancella tutto"""
        # Prima conferma
        if not self._show_confirm_dialog(
            "⚠️ Full Reset",
            "DANGER: This will DELETE EVERYTHING:\n\n"
            "❌ ALL apps will be REMOVED\n"
            "❌ Background will be CLEARED\n"
            "❌ API Key will be DELETED\n"
            "❌ All settings reset to default\n\n"
            "⚠️ This action CANNOT be undone!\n\n"
            "💡 TIP: Export a backup first!\n\n"
            "Continue?"
        ):
            return
        
        # Seconda conferma per sicurezza
        if not self._show_confirm_dialog(
            "⚠️ Final Confirmation",
            "Are you ABSOLUTELY SURE?\n\n"
            "🔴 All your data will be permanently deleted!\n\n"
            f"You will lose {len(self.launcher.apps)} app(s)."
        ):
            return
        
        
        if hasattr(self.launcher, 'tiles'):
            for tile in self.launcher.tiles:
                if hasattr(tile, 'glow_effect') and tile.glow_effect:
                    try:
                        tile.glow_effect.stop()
                        tile.glow_effect = None
                    except:
                        pass
                
                # Rimuovi anche il shadow effect per evitare conflitti
                if hasattr(tile, 'shadow'):
                    try:
                        tile.setGraphicsEffect(None)
                    except:
                        pass
        
        # STEP 2: Cancella tutte le tiles esistenti
        if hasattr(self.launcher, 'tiles'):
            for tile in self.launcher.tiles:
                tile.setParent(None)
                tile.deleteLater()
            self.launcher.tiles.clear()
        
        # STEP 3: Reset COMPLETO 
        default_config = {
            'apps': [],
            'background': '',
            'steamgriddb_api_key': '',
            'show_clock': True,
            'sound_effects': True,
            'auto_download': True,
            'fullscreen': True,
            'gamepad_cursor_snap': False,
            'tile_glow': True,
            'carousel_vertical_position': 50,
        }
        
        # Delete the KeyMapper's own resolved file (see export/restore above
        # for why a bare relative path here would miss the real file and
        # make "Reset to Defaults" appear to do nothing).
        key_mappings_file = getattr(
            getattr(self.launcher, 'key_mapper', None), 'config_file', None
        ) or Path("key_mappings.json")
        if key_mappings_file.exists():
            key_mappings_file.unlink()
        
        # Reload default mappings
        if hasattr(self.launcher, 'key_mapper'):
            self.launcher.key_mapper.load_mappings()
        
        #Rimuovi backup PRIMA di resettare apps
        if hasattr(self.launcher, '_all_apps_backup'):
            delattr(self.launcher, '_all_apps_backup')
        
        # Applica al launcher
        self.launcher.apps = []
        
        if hasattr(self.launcher, 'background_manager') and self.launcher.background_manager is not None:
            self.launcher.background_manager.background_image = ''
            self.launcher.background_manager.auto_change_wallpaper = False
            self.launcher.background_manager.wallpaper_interval = 180000

        if hasattr(self.launcher, 'video_wallpaper_manager') and self.launcher.video_wallpaper_manager is not None:
            if self.launcher.video_wallpaper_manager.enabled:
                self.launcher.video_wallpaper_manager.toggle_enabled(False)
            self.launcher.video_wallpaper_manager.categories = []
            self.launcher.video_wallpaper_manager.quality = '1080p'
            self.launcher.video_wallpaper_manager.interval_seconds = 600
        
        self.launcher.steamgriddb_api_key = ''
        self.launcher.config_data = default_config
        self.launcher.current_index = 0
        
        # 
        self.launcher.save_config()
        
      
        self.launcher.update_background()
        
        # Aggiorna ImageManager
        self.launcher.image_manager.api_key = ''
        
        
        self.launcher.build_infinite_carousel()
        
        if hasattr(self.launcher, 'set_carousel_vertical_position'):
            self.launcher.set_carousel_vertical_position(50)
        
        # Sincronizza toggle
        self._sync_toggles_from_config(default_config)
        
        # Aggiorna conteggio app
        if hasattr(self, 'apps_count_label'):
            self.apps_count_label.setText("Library tiles: 0")
        
        self._show_success_dialog(
            "✅ Full Reset Complete",
            "All data has been deleted.\n\n"
            "The launcher is now in its default state."
        )
    
    def _open_category_editor(self):
        """Apre il category editor"""
        from modules.category_editor import CategoryEditorDialog
        from PyQt6.QtCore import Qt
        
        if not hasattr(self.launcher, 'category_manager'):
            msg_box = QMessageBox(self.launcher)
            msg_box.setWindowTitle("Not Available")
            msg_box.setText("Category system is not initialized!")
            msg_box.setIcon(QMessageBox.Icon.Warning)
            msg_box.setStandardButtons(QMessageBox.StandardButton.Ok)
            
            msg_box.setStyleSheet("""
                QMessageBox {
                    background-color: #1c1f25;
                    color: white;
                }
                QMessageBox QLabel {
                    color: white;
                    font-size: 14px;
                    padding: 10px;
                }
                QMessageBox QPushButton {
                    background-color: #2a2d33;
                    color: white;
                    border: 1px solid #63666c;
                    padding: 10px 30px;
                    border-radius: 8px;
                    font-size: 14px;
                    font-weight: bold;
                    min-width: 80px;
                }
                QMessageBox QPushButton:hover {
                    background-color: #3f4248;
                    border-color: #666;
                }
            """)
            
            msg_box.exec()
            return
        
        self.close_menu()
        
        def open_editor():
            dialog = CategoryEditorDialog(
                self.launcher.category_manager,
                self.scaling,
                self.launcher
            )
            
            if dialog.exec() == QDialog.DialogCode.Accepted:
                self.launcher.save_config()

                # Ricostruisce subito la barra delle categorie (i QLabel
                # venivano creati solo all'avvio e mai piu' aggiornati,
                # causando sia un IndexError dopo un delete sia rename
                # che sembravano "non salvarsi" finche' non si riavviava).
                if hasattr(self.launcher, 'category_selector'):
                    try:
                        self.launcher.category_selector.rebuild()
                    except Exception as e:
                        print(f"⚠️ Could not rebuild category selector: {e}")

                # Usa il metodo helper già esistente per il messaggio di successo
                self._show_success_dialog(
                    "Changes Saved",
                    "Categories updated!"
                )
            
            self.launcher.setFocus()
        
        QTimer.singleShot(350, open_editor)
    def change_sign_in_startup(self, enabled):
        try:
            set_sign_in_startup(enabled)
        except OSError as exc:
            self.startup_toggle.checkbox.setChecked(starts_at_sign_in())
            QMessageBox.warning(self, "Windows startup", str(exc))

    def _handle_controller_layout(self):
        self.open_controller_layout()

    def open_controller_layout(self, owner=None):
        from .controller_layout import ControllerLayoutDialog
        launcher = self.launcher if owner is None else owner.parentWidget()
        reopen_settings = owner is None and self.is_open
        if reopen_settings:
            self.close_menu()
        dialog = ControllerLayoutDialog(launcher, owner)
        self._controller_layout_dialog = dialog
        def finish():
            dialog.deleteLater()
            self._controller_layout_dialog = None
            if reopen_settings:
                self.open_menu(launcher)
                self.setFocus()
        dialog.finished.connect(finish)
        dialog.open()

    def _handle_key_remapper(self):
            """Apre il dialog per rimappare i tasti"""
            if not self.launcher:
                return
            
            # Chiudi il settings menu
            self.close_menu()
            
            # Apri il key remapper dopo un piccolo delay
            QTimer.singleShot(350, lambda: self._open_key_remapper_dialog())

    def _handle_network_settings(self):
        """Apre le impostazioni di rete del sistema operativo"""
        import subprocess
        import platform
        
        try:
            system = platform.system()
            
            if system == "Windows":
                # Windows 10/11: Apre il pannello Network & Internet
                subprocess.Popen('explorer.exe ms-settings:network', shell=True)
                
                
            elif system == "Linux":
                
                
                if self.launcher:
                    print("🔽 Minimizing launcher (Linux) before opening network settings")
                    self.launcher.showMinimized()
                
                # Prova diversi gestori di rete Linux in ordine di priorità
                network_managers = [
                    # GNOME Settings (Ubuntu, Fedora, ecc.)
                    ['gnome-control-center', 'network'],
                    # KDE System Settings (Kubuntu, KDE Neon, ecc.)
                    ['systemsettings5', 'kcm_networkmanagement'],
                    # nm-connection-editor (NetworkManager GUI generico)
                    ['nm-connection-editor'],
                    # XFCE Settings
                    ['xfce4-settings-manager', '--socket-id=network'],
                    # Fallback generico
                    ['nm-applet']
                ]
                
                opened = False
                for cmd in network_managers:
                    try:
                        subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                        
                        opened = True
                        break
                    except FileNotFoundError:
                        continue
                
                if not opened:
                    raise Exception("No network manager GUI found")
                    
            else:
                raise Exception(f"Unsupported operating system: {system}")
            
            # Chiudi il menu dopo aver aperto le impostazioni
            self.close_menu()
            
        except Exception as e:
            print(f"⚠️ Error opening network settings: {e}")
            
            
            if platform.system() == "Linux" and self.launcher:
                self.launcher.showNormal()
                if self.launcher.config_data.get('fullscreen', True):
                    self.launcher.showFullScreen()
            
            self._show_error_dialog(
                "Error",
                f"Could not open network settings.\n\n"
                f"System: {platform.system()}\n"
                f"Error: {str(e)}\n\n"
                f"Please open network settings manually."
            )     

    def _handle_parental_control(self):
        """Apre le impostazioni Parental Control. Integra il modulo se non ancora fatto."""
        if not self.launcher:
            return

        # Se il manager non è ancora stato attaccato al launcher, inizializzalo ora
        if not hasattr(self.launcher, "parental_control"):
            integrate_parental_control(self.launcher)

        # Delega tutta la logica (verifica PIN, menu opzioni, setup) al modulo
        self.launcher.open_parental_control_settings()

        # Aggiorna la descrizione del pulsante con il nuovo stato
        self._refresh_parental_control_btn()

    def _refresh_parental_control_btn(self):
        """Aggiorna solo il testo descrittivo del pulsante Parental Control"""
        if not hasattr(self, 'parental_control_btn') or not self._parental_desc_label:
            return

        if not self.launcher or not hasattr(self.launcher, "parental_control"):
            new_status = "Not configured"
        else:
            pc = self.launcher.parental_control
            if hasattr(pc, "get_status_text"):
                new_status = pc.get_status_text()
            elif getattr(pc, "is_configured", False):
                new_status = "Active" if getattr(pc, "is_enabled", False) else "Inactive — disabled"
            else:
                new_status = "Not configured"

        # Aggiorna solo la descrizione (secondo label)
        self._parental_desc_label.setText(new_status)

    def _open_key_remapper_dialog(self):
        """Apre effettivamente il dialog del key remapper"""
        existing = getattr(self, "_mapping_dialog", None)
        if existing is not None:
            existing.raise_()
            return
        dialog = KeyRemapperDialog(self.launcher, self.scaling, self.launcher)
        self._mapping_dialog = dialog

        def finished(result):
            if result == QDialog.DialogCode.Accepted:
                self.launcher.key_mapper.load_mappings()
            self._mapping_dialog = None
            dialog.deleteLater()
            self.open_menu(self.launcher)
            self.setFocus()

        dialog.finished.connect(finished)
        dialog.open()

    #  PUBLIC METHODS 

    def _sync_toggles_from_config(self, config):
        """Sincronizza i toggle con i valori della config"""
        if hasattr(self, 'clock_toggle') and hasattr(self.clock_toggle, 'checkbox'):
            self.clock_toggle.checkbox.setChecked(config.get('show_clock', True))
        
        if hasattr(self, "startup_toggle"):
            self.startup_toggle.checkbox.setChecked(starts_at_sign_in())
        self.snap_toggle.checkbox.setChecked(config.get("gamepad_cursor_snap",False))
        self.cover_toggle.checkbox.setChecked(config.get("auto_download", True))
        if hasattr(self, 'sound_toggle') and hasattr(self.sound_toggle, 'checkbox'):
            self.sound_toggle.checkbox.setChecked(config.get('sound_effects', True))
        
        if hasattr(self, 'fullscreen_toggle') and hasattr(self.fullscreen_toggle, 'checkbox'):
            self.fullscreen_toggle.checkbox.setChecked(config.get('fullscreen', True))
        
        if hasattr(self, 'glow_toggle') and hasattr(self.glow_toggle, 'checkbox'):
            self.glow_toggle.checkbox.setChecked(config.get('tile_glow', True))
        
        if hasattr(self, 'wallpaper_toggle') and hasattr(self.wallpaper_toggle, 'checkbox'):
            self.wallpaper_toggle.checkbox.setChecked(config.get('auto_change_wallpaper', False))

        if hasattr(self, 'carousel_position_slider') and hasattr(self.carousel_position_slider, 'slider'):
            value = int(config.get('carousel_vertical_position', 50))
            self.carousel_position_slider.slider.blockSignals(True)
            self.carousel_position_slider.slider.setValue(value)
            self.carousel_position_slider.slider.blockSignals(False)
            self.carousel_position_slider.value_label.setText(f"{value}%")

            
    def open_menu(self, launcher):
        """Apre menu SENZA ricreare content"""
        if self.is_open:
            return
            
        self.launcher = launcher
        self.is_open = True
        
        # Sincronizza config
        if hasattr(launcher, 'config_data'):
            for key in self.config:
                if key in launcher.config_data:
                    self.config[key] = launcher.config_data[key]
            self._sync_toggles_from_config(launcher.config_data)
            # Aggiorna toggle weather (usa _refresh_toggle se disponibile)
            if hasattr(self, 'weather_btn') and hasattr(self.weather_btn, '_refresh_toggle'):
                self.weather_btn._refresh_toggle()
        
        # Aggiorna solo il conteggio app
        if hasattr(launcher, 'apps'):
            self.apps_count_label.setText(f"Library tiles: {len(launcher.room.apps.keys() - launcher.room.removed)}" if hasattr(launcher,"room") else "Library tiles")
        self._refresh_update_button(launcher)
        self._refresh_parental_control_btn()
        self._refresh_website_passwords()
        
        parent_rect = launcher.geometry()
        parent_width = parent_rect.width()
        parent_height = parent_rect.height()
        
        width = min(self.width(), parent_width)
        height = int(parent_height * 0.86)
        self.setGeometry((parent_width-width)//2, (parent_height-height)//2, width, height)
        self.show()
        QApplication.instance().installEventFilter(self)
        self.raise_()
        self.setFocus()
        self.current_index = 0
        self.update_focus()
        
    def close_menu(self):
        if hasattr(self.launcher, 'sound_manager'):
            self.launcher.sound_manager.back()  # ← Indietro
            
        if not self.is_open:
            return
        
        self._on_close_finished()

    def eventFilter(self, watched, event):
        if self.is_open and not QApplication.activeModalWidget():
            if event.type() == QEvent.Type.MouseButtonPress:
                if isinstance(watched, QWidget) and watched.window() is self.launcher:
                    if not self.rect().contains(self.mapFromGlobal(event.globalPosition().toPoint())):
                        self.close_menu()
                        return True
        return super().eventFilter(watched, event)

    def show_update_status(self, message, available=False):
        self.update_status.setText(message)
        self.update_status.setVisible(bool(message))
        self.update_action.setText("Retry download and restart")
        self.update_action.setVisible(available)
        if available and self.update_action not in self.menu_items:
            self.menu_items.insert(self.menu_items.index(self.update_check_button) + 1, self.update_action)
            self.update_focus()
        if not available and self.update_action in self.menu_items:
            self.menu_items.remove(self.update_action)

    def _on_close_finished(self):
        QApplication.instance().removeEventFilter(self)
        self.show_update_status("")
        checker = getattr(getattr(self.launcher, "room", None), "release_check", None)
        if checker and checker.busy:
            checker.dismissed = True
        self.hide()
        self.is_open = False
        self.menu_closed.emit()
        
    def update_focus(self):
        """Focus con stile coerente"""
        for i, item in enumerate(self.menu_items):
            if item is getattr(self, "update_action", None):
                border = "white" if i == self.current_index else "#8bc6ff"
                item.setStyleSheet(f"QPushButton {{background:#27557e;color:white;border:2px solid {border};border-radius:8px;font-size:20px;font-weight:600;padding:8px;}} QPushButton:hover,QPushButton:focus {{background:#346e9e;border-color:white;}} QPushButton:pressed {{background:#193c5d;}}")
                continue
            if i == self.current_index:
                if isinstance(item, QPushButton):
                    # Check se è il pulsante GitHub (ha l'icona)
                    if hasattr(item, 'icon') and not item.icon().isNull():
                        # Stile specifico per pulsante GitHub
                        item.setStyleSheet(f"""
                            QPushButton {{
                                background-color: #3f4248;
                                border: 3px solid white;
                                border-radius: {self.scaling.scale(16)}px;
                                color: white;
                                font-size: {self.scaling.scale_font(13)}px;
                                font-weight: bold;
                                text-align: left;
                                padding-left: {self.scaling.scale(12)}px;
                                padding-right: {self.scaling.scale(12)}px;
                            }}
                        """)
                    else:
                        # Stile per altri pulsanti (quick actions)
                        item.setStyleSheet(f"""
                            QPushButton {{
                                min-height: {item.property("actionHeight") or self.scaling.scale(50)}px;
                                padding: 0;
                                background-color: #3f4248;
                                border: 3px solid white;
                                border-radius: {self.scaling.scale(16)}px;
                                text-align: left;
                            }}
                        """)
                else:
                    item.setStyleSheet(f"""
                        QWidget {{
                            background-color: #3f4248;
                            border: 3px solid white;
                            border-radius: {self.scaling.scale(16)}px;
                        }}
                    """)
            else:
                if isinstance(item, QPushButton):
                    # Check se è il pulsante GitHub
                    if hasattr(item, 'icon') and not item.icon().isNull():
                        # Stile specifico per pulsante GitHub unfocused
                        item.setStyleSheet(f"""
                            QPushButton {{
                                background-color: #3f4248;
                                border: 2px solid #465677;
                                border-radius: {self.scaling.scale(6)}px;
                                color: white;
                                font-size: {self.scaling.scale_font(13)}px;
                                font-weight: bold;
                                text-align: left;
                                padding-left: {self.scaling.scale(12)}px;
                                padding-right: {self.scaling.scale(12)}px;
                            }}
                            QPushButton:hover {{
                                background-color: #465677;
                                border-color: #666;
                            }}
                        """)
                    else:
                        # Stile per altri pulsanti unfocused
                        item.setStyleSheet(f"""
                            QPushButton {{
                                min-height: {item.property("actionHeight") or self.scaling.scale(50)}px;
                                padding: 0;
                                background-color: #2a2d33;
                                border: 1px solid #63666c;
                                border-radius: {self.scaling.scale(16)}px;
                                text-align: left;
                            }}
                            QPushButton:hover {{
                                background-color: #3f4248;
                            }}
                        """)
                else:
                    item.setStyleSheet(f"""
                        QWidget {{
                            background-color: #2a2d33;
                            border: 1px solid #63666c;
                            border-radius: {self.scaling.scale(16)}px;
                        }}
                    """)
                    
    def navigate_up(self):
        """Naviga in alto, saltando automaticamente i widget nascosti"""
        if self.current_index > 0:
            if hasattr(self.launcher, 'sound_manager'):
                self.launcher.sound_manager.navigate()
            
            
            original_index = self.current_index
            self.current_index -= 1
            
            # Continua a saltare finché il widget non è visibile
            while self.current_index >= 0 and not self.menu_items[self.current_index].isVisible():
                self.current_index -= 1
            
            # Se non ci sono widget visibili sopra, rimani dove sei
            if self.current_index < 0:
                self.current_index = original_index
                return
            
            self.update_focus()
            self._ensure_visible()
            
    def navigate_down(self):
        """Naviga in basso, saltando automaticamente i widget nascosti"""
        if self.current_index < len(self.menu_items) - 1:
            if hasattr(self.launcher, 'sound_manager'):
                self.launcher.sound_manager.navigate()
            
            
            original_index = self.current_index
            self.current_index += 1
            
            # Continua a saltare finché il widget non è visibile
            while self.current_index < len(self.menu_items) and not self.menu_items[self.current_index].isVisible():
                self.current_index += 1
            
            # Se non ci sono widget visibili sotto, rimani dove sei
            if self.current_index >= len(self.menu_items):
                self.current_index = original_index
                return
            
            self.update_focus()
            self._ensure_visible()
            
    def activate_current(self):
        if hasattr(self.launcher, 'sound_manager'):
            self.launcher.sound_manager.select()
        current_item = self.menu_items[self.current_index]
        
        if isinstance(current_item, QPushButton):
            current_item.click()
        else:
            
            if hasattr(current_item, '_on_enter_press'):
                
                current_item._on_enter_press()
                return
            
            
            toggle = current_item.checkbox
            new_state = not toggle.isChecked()
            toggle.setChecked(new_state)
            
            
            if current_item == self.clock_toggle:
                self._handle_toggle('show_clock', new_state)
            elif current_item is getattr(self, "startup_toggle", None):
                self.change_sign_in_startup(new_state)
            elif current_item == self.cover_toggle:
                self._handle_toggle("auto_download", new_state)
            elif current_item == self.sound_toggle:
                self._handle_toggle('sound_effects', new_state)
            elif current_item == self.fullscreen_toggle:
                self._handle_toggle('fullscreen', new_state)
            elif current_item == self.glow_toggle:
                self._handle_toggle('tile_glow', new_state)
            elif current_item == self.wallpaper_toggle:
                
                self._handle_wallpaper_toggle(new_state)
            
    def _ensure_visible(self):
        if not self.menu_items or self.current_index >= len(self.menu_items):
            return
        
        current_item = self.menu_items[self.current_index]
        
        # Trova lo scroll area
        scroll_area = None
        parent = current_item.parent()
        while parent:
            if isinstance(parent, QScrollArea):
                scroll_area = parent
                break
            parent = parent.parent()
        
        if not scroll_area:
            return
        
        
        item_y = 0
        widget = current_item
        
        
        scroll_content = scroll_area.widget()
        while widget and widget != scroll_content:
            item_y += widget.y()
            widget = widget.parent()
            if widget == scroll_content:
                break
        
        item_height = current_item.height()
        viewport_height = scroll_area.viewport().height()
        scrollbar = scroll_area.verticalScrollBar()
        current_scroll = scrollbar.value()
        
        visible_top = current_scroll
        visible_bottom = current_scroll + viewport_height
        item_top = item_y
        item_bottom = item_y + item_height
        padding = self.scaling.scale(20)
        
        # Scrolla se necessario
        if item_bottom + padding > visible_bottom:
            new_scroll = item_bottom - viewport_height + padding
            scrollbar.setValue(int(new_scroll))
        elif item_top - padding < visible_top:
            new_scroll = item_top - padding
            scrollbar.setValue(int(new_scroll))
            
    def keyPressEvent(self, event):
        """Gestisce input da tastiera/controller"""
        if event.isAutoRepeat():
            return
            
        key = event.key()
        
        current_item = self.menu_items[self.current_index] if self.menu_items and 0 <= self.current_index < len(self.menu_items) else None
        
        if key == Qt.Key.Key_Up:
            self.navigate_up()
        elif key == Qt.Key.Key_Down:
            self.navigate_down()
        elif current_item in self.section_headers and key in (Qt.Key.Key_Left, Qt.Key.Key_Right):
            current_item.setChecked(key == Qt.Key.Key_Right)
        elif key == Qt.Key.Key_Left and current_item is not None and hasattr(current_item, '_on_left_press'):
            current_item._on_left_press()
        elif key == Qt.Key.Key_Right and current_item is not None and hasattr(current_item, '_on_right_press'):
            current_item._on_right_press()
        elif key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.activate_current()
        elif key in (Qt.Key.Key_Escape, Qt.Key.Key_S):
            self.close_menu()
        else:
            super().keyPressEvent(event)

    #  DIALOG HELPER METHODS 

    def _show_confirm_dialog(self, title, message):
        """Mostra un dialog di conferma stilizzato (Yes/No)"""
        dialog = QDialog(self)
        dialog.setWindowTitle(title)
        dialog.setModal(True)
        dialog.setFixedSize(self.scaling.scale(550), self.scaling.scale(450))
        
        dialog.setStyleSheet("""
            QDialog { 
                background-color: #1c1f25; 
            }
        """)
        
        layout = QVBoxLayout()
        layout.setSpacing(self.scaling.scale(20))
        layout.setContentsMargins(
            self.scaling.scale(30), 
            self.scaling.scale(30), 
            self.scaling.scale(30), 
            self.scaling.scale(30)
        )
        
        # === HEADER CON TITOLO ===
        header_widget = QWidget()
        header_widget.setStyleSheet(f"""
            QWidget {{
                background-color: #2a2d33;
                border-radius: {self.scaling.scale(10)}px;
                padding: {self.scaling.scale(15)}px;
            }}
        """)
        header_layout = QVBoxLayout(header_widget)
        header_layout.setContentsMargins(
            self.scaling.scale(15),
            self.scaling.scale(15),
            self.scaling.scale(15),
            self.scaling.scale(15)
        )
        
        title_label = QLabel(title)
        title_label.setStyleSheet(f"""
            QLabel {{
                font-size: {self.scaling.scale_font(20)}px; 
                font-weight: bold;
                color: white;
                background: transparent;
                border: none;
            }}
        """)
        title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        header_layout.addWidget(title_label)
        
        layout.addWidget(header_widget)
        
        #  MESSAGGIO IN RETTANGOLO 
        message_widget = QWidget()
        message_widget.setStyleSheet(f"""
            QWidget {{
                background-color: #2a2d33;
                border-radius: {self.scaling.scale(10)}px;
                padding: {self.scaling.scale(15)}px;
            }}
        """)
        message_layout = QVBoxLayout(message_widget)
        message_layout.setContentsMargins(
            self.scaling.scale(15),
            self.scaling.scale(15),
            self.scaling.scale(15),
            self.scaling.scale(15)
        )
        
        message_label = QLabel(message)
        message_label.setStyleSheet(f"""
            QLabel {{
                font-size: {self.scaling.scale_font(13)}px;
                color: #e0e3e9;
                background: transparent;
                border: none;
            }}
        """)
        message_label.setAlignment(Qt.AlignmentFlag.AlignLeft)
        message_label.setWordWrap(True)
        message_layout.addWidget(message_label)
        
        layout.addWidget(message_widget)
        layout.addStretch()
        
        #  PULSANTI 
        button_layout = QHBoxLayout()
        button_layout.setSpacing(self.scaling.scale(15))
        
        yes_button = QPushButton("Yes")
        yes_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        yes_button.clicked.connect(dialog.accept)
        
        no_button = QPushButton("No")
        no_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        no_button.clicked.connect(dialog.reject)
        
        button_layout.addWidget(yes_button)
        button_layout.addWidget(no_button)
        
        layout.addLayout(button_layout)
        dialog.setLayout(layout)
        
        # Navigazione con tastiera
        confirm_buttons = [yes_button, no_button]
        confirm_index = [1]  # Default su "No"
        
        def update_confirm_focus():
            for i, btn in enumerate(confirm_buttons):
                if i == confirm_index[0]:
                    btn.setStyleSheet(f"""
                        QPushButton {{
                            background-color: #2a2d33;
                            color: white;
                            border: 3px solid white;
                            padding: {self.scaling.scale(12)}px {self.scaling.scale(30)}px;
                            border-radius: {self.scaling.scale(16)}px;
                            font-size: {self.scaling.scale_font(14)}px;
                            font-weight: bold;
                        }}
                        QPushButton:hover {{ background-color: #3f4248; }}
                    """)
                else:
                    btn.setStyleSheet(f"""
                        QPushButton {{
                            background-color: #2a2d33;
                            color: white;
                            border: 1px solid #63666c;
                            padding: {self.scaling.scale(12)}px {self.scaling.scale(30)}px;
                            border-radius: {self.scaling.scale(16)}px;
                            font-size: {self.scaling.scale_font(14)}px;
                            font-weight: bold;
                        }}
                        QPushButton:hover {{ background-color: #3f4248; }}
                    """)
        
        def confirm_key_handler(event):
            if event.isAutoRepeat():
                return
            key = event.key()
            if key == Qt.Key.Key_Left:
                confirm_index[0] = (confirm_index[0] - 1) % 2
                update_confirm_focus()
            elif key == Qt.Key.Key_Right:
                confirm_index[0] = (confirm_index[0] + 1) % 2
                update_confirm_focus()
            elif key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                confirm_buttons[confirm_index[0]].click()
            elif key == Qt.Key.Key_Escape:
                dialog.reject()
        
        dialog.keyPressEvent = confirm_key_handler
        update_confirm_focus()
        
        return dialog.exec() == QDialog.DialogCode.Accepted

    def _show_success_dialog(self, title, message):
        """Mostra un dialog di successo stilizzato (solo OK)"""
        dialog = QDialog(self)
        dialog.setWindowTitle(title)
        dialog.setModal(True)
        dialog.setFixedSize(self.scaling.scale(500), self.scaling.scale(400))
        
        dialog.setStyleSheet("""
            QDialog { 
                background-color: #1c1f25; 
            }
        """)
        
        layout = QVBoxLayout()
        layout.setSpacing(self.scaling.scale(20))
        layout.setContentsMargins(
            self.scaling.scale(30), 
            self.scaling.scale(30), 
            self.scaling.scale(30), 
            self.scaling.scale(30)
        )
        
        
        header_widget = QWidget()
        header_widget.setStyleSheet(f"""
            QWidget {{
                background-color: #2a3a2a;
                border: 2px solid #888b91;
                border-radius: {self.scaling.scale(10)}px;
                padding: {self.scaling.scale(15)}px;
            }}
        """)
        header_layout = QVBoxLayout(header_widget)
        header_layout.setContentsMargins(
            self.scaling.scale(15),
            self.scaling.scale(15),
            self.scaling.scale(15),
            self.scaling.scale(15)
        )
        
        title_label = QLabel(title)
        title_label.setStyleSheet(f"""
            QLabel {{
                font-size: {self.scaling.scale_font(20)}px; 
                font-weight: bold;
                color: #888b91;
                background: transparent;
                border: none;
            }}
        """)
        title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        header_layout.addWidget(title_label)
        
        layout.addWidget(header_widget)
        
       
        message_widget = QWidget()
        message_widget.setStyleSheet(f"""
            QWidget {{
                background-color: #2a2d33;
                border-radius: {self.scaling.scale(10)}px;
                padding: {self.scaling.scale(15)}px;
            }}
        """)
        message_layout = QVBoxLayout(message_widget)
        message_layout.setContentsMargins(
            self.scaling.scale(15),
            self.scaling.scale(15),
            self.scaling.scale(15),
            self.scaling.scale(15)
        )
        
        message_label = QLabel(message)
        message_label.setStyleSheet(f"""
            QLabel {{
                font-size: {self.scaling.scale_font(13)}px;
                color: #e0e3e9;
                background: transparent;
                border: none;
            }}
        """)
        message_label.setAlignment(Qt.AlignmentFlag.AlignLeft)
        message_label.setWordWrap(True)
        message_layout.addWidget(message_label)
        
        layout.addWidget(message_widget)
        layout.addStretch()
        
        # PULSANTE OK 
        ok_button = QPushButton("OK")
        ok_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        ok_button.clicked.connect(dialog.accept)
        ok_button.setStyleSheet(f"""
            QPushButton {{
                background-color: #2a2d33;
                color: white;
                border: 3px solid #888b91;
                padding: {self.scaling.scale(12)}px {self.scaling.scale(40)}px;
                border-radius: {self.scaling.scale(16)}px;
                font-size: {self.scaling.scale_font(14)}px;
                font-weight: bold;
            }}
            QPushButton:hover {{ background-color: #3f4248; }}
        """)
        
        button_layout = QHBoxLayout()
        button_layout.addStretch()
        button_layout.addWidget(ok_button)
        button_layout.addStretch()
        
        layout.addLayout(button_layout)
        dialog.setLayout(layout)
        
        # Gestione tasti
        def ok_key_handler(event):
            if event.isAutoRepeat():
                return
            key = event.key()
            if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Escape):
                dialog.accept()
        
        dialog.keyPressEvent = ok_key_handler
        dialog.exec()
        
    
    
    def _show_error_dialog(self, title, message):
        """Mostra un dialog di errore stilizzato (solo OK)"""
        dialog = QDialog(self)
        dialog.setWindowTitle(title)
        dialog.setModal(True)
        dialog.setFixedSize(self.scaling.scale(500), self.scaling.scale(400))
        
        dialog.setStyleSheet("""
            QDialog { 
                background-color: #1c1f25; 
            }
        """)
        
        layout = QVBoxLayout()
        layout.setSpacing(self.scaling.scale(20))
        layout.setContentsMargins(
            self.scaling.scale(30), 
            self.scaling.scale(30), 
            self.scaling.scale(30), 
            self.scaling.scale(30)
        )
        
        
        header_widget = QWidget()
        header_widget.setStyleSheet(f"""
            QWidget {{
                background-color: #3a2a2a;
                border: 2px solid #ff4a4a;
                border-radius: {self.scaling.scale(10)}px;
                padding: {self.scaling.scale(15)}px;
            }}
        """)
        header_layout = QVBoxLayout(header_widget)
        header_layout.setContentsMargins(
            self.scaling.scale(15),
            self.scaling.scale(15),
            self.scaling.scale(15),
            self.scaling.scale(15)
        )
        
        title_label = QLabel(title)
        title_label.setStyleSheet(f"""
            QLabel {{
                font-size: {self.scaling.scale_font(20)}px; 
                font-weight: bold;
                color: #ff4a4a;
                background: transparent;
                border: none;
            }}
        """)
        title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        header_layout.addWidget(title_label)
        
        layout.addWidget(header_widget)
        
        
        message_widget = QWidget()
        message_widget.setStyleSheet(f"""
            QWidget {{
                background-color: #2a2d33;
                border-radius: {self.scaling.scale(10)}px;
                padding: {self.scaling.scale(15)}px;
            }}
        """)
        message_layout = QVBoxLayout(message_widget)
        message_layout.setContentsMargins(
            self.scaling.scale(15),
            self.scaling.scale(15),
            self.scaling.scale(15),
            self.scaling.scale(15)
        )
        
        message_label = QLabel(message)
        message_label.setStyleSheet(f"""
            QLabel {{
                font-size: {self.scaling.scale_font(13)}px;
                color: #e0e3e9;
                background: transparent;
                border: none;
            }}
        """)
        message_label.setAlignment(Qt.AlignmentFlag.AlignLeft)
        message_label.setWordWrap(True)
        message_layout.addWidget(message_label)
        
        layout.addWidget(message_widget)
        layout.addStretch()
        
        #  PULSANTE OK 
        ok_button = QPushButton("OK")
        ok_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        ok_button.clicked.connect(dialog.accept)
        ok_button.setStyleSheet(f"""
            QPushButton {{
                background-color: #2a2d33;
                color: white;
                border: 3px solid #ff4a4a;
                padding: {self.scaling.scale(12)}px {self.scaling.scale(40)}px;
                border-radius: {self.scaling.scale(16)}px;
                font-size: {self.scaling.scale_font(14)}px;
                font-weight: bold;
            }}
            QPushButton:hover {{ background-color: #3f4248; }}
        """)
        
        button_layout = QHBoxLayout()
        button_layout.addStretch()
        button_layout.addWidget(ok_button)
        button_layout.addStretch()
        
        layout.addLayout(button_layout)
        dialog.setLayout(layout)
        
        # Gestione tasti
        def ok_key_handler(event):
            if event.isAutoRepeat():
                return
            key = event.key()
            if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Escape):
                dialog.accept()
        
        dialog.keyPressEvent = ok_key_handler
        dialog.exec()
    
