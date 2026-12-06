from .control_theme import SLIDERS
from PyQt6.QtCore import Qt,QUrl
from PyQt6.QtWidgets import QWidget,QVBoxLayout,QHBoxLayout,QComboBox,QSlider,QLabel
from PyQt6.QtMultimedia import QMediaPlayer,QAudioOutput,QMediaMetaData
from PyQt6.QtMultimediaWidgets import QVideoWidget

MEDIA_SUFFIXES=(".mp4",".m4v",".mov",".webm",".mkv",".avi",".mpeg",".mpg",".m2ts",".m3u8",".mpd",".ts",".ogv",".flv",".wmv",".mp3",".m4a",".aac",".opus",".ogg",".flac",".wav")

class DirectPlayer(QWidget):
    def __init__(self,room):
        super().__init__()
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.room = room
        self.restore_ms = 0
        self.video = QVideoWidget()
        self.video.installEventFilter(self)
        self.video.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        layout=QVBoxLayout(self)
        self.controls = QWidget()
        controls = QHBoxLayout(self.controls)
        layout.addWidget(self.controls)
        room.home_button(controls)
        room.lists_button(controls)
        self.play=room.button(controls,"Pause",self.toggle)
        self.seek=QSlider(Qt.Orientation.Horizontal);self.seek.setStyleSheet(SLIDERS);self.seek.setAccessibleName("Seek");controls.addWidget(self.seek)
        self.captions = QComboBox()
        self.captions.setAccessibleName("Captions")
        controls.addWidget(self.captions)
        self.status=QLabel();layout.addWidget(self.status)
        video=self.video;layout.addWidget(video,1)
        self.media=QMediaPlayer(self);self.audio=QAudioOutput(self)
        self.media.setAudioOutput(self.audio);self.media.setVideoOutput(video)
        self.captions.activated.connect(lambda index: self.media.setActiveSubtitleTrack(index - 1))
        self.media.tracksChanged.connect(self.refresh_caption_tracks)
        self.media.activeTracksChanged.connect(self.refresh_caption_tracks)
        self.refresh_caption_tracks()
        self.media.durationChanged.connect(lambda ms:self.seek.setRange(0,min(ms,2147483647)))
        self.media.positionChanged.connect(lambda ms:self.seek.setValue(ms) if not self.seek.isSliderDown() else None)
        self.media.positionChanged.connect(self.record_position)
        self.media.seekableChanged.connect(self.restore_position)
        self.seek.sliderMoved.connect(self.media.setPosition)
        self.seek.actionTriggered.connect(lambda _:self.media.setPosition(self.seek.sliderPosition()))
        self.media.seekableChanged.connect(self.seek.setEnabled)
        self.media.playbackStateChanged.connect(lambda _:self.play.setText("Pause" if self.media.isPlaying() else "Play"))
        self.media.errorOccurred.connect(lambda _,msg:self.status.setText(msg))
    def eventFilter(self, obj, event):
        if obj is self.video and event.type() == event.Type.KeyPress and self.handle_key(event):
            return True
        return super().eventFilter(obj,event)

    def keyPressEvent(self,event):
        if not self.handle_key(event):
            super().keyPressEvent(event)

    def handle_key(self,event):
        if event.modifiers():
            return False
        key = event.key()
        if key == Qt.Key.Key_Escape and self.room.exit_playback_fullscreen():
            return True
        if key not in (Qt.Key.Key_F, Qt.Key.Key_C, Qt.Key.Key_Space, Qt.Key.Key_K,
                       Qt.Key.Key_M, Qt.Key.Key_J, Qt.Key.Key_L):
            return False
        if event.isAutoRepeat() and key not in (Qt.Key.Key_J,Qt.Key.Key_L):
            return True
        if key == Qt.Key.Key_F:
            self.room.toggle_playback_fullscreen()
            self.video.setFocus()
        elif key == Qt.Key.Key_C:
            if self.media.subtitleTracks():
                self.media.setActiveSubtitleTrack(0 if self.media.activeSubtitleTrack()<0 else -1)
            else:
                self.room.notice("This file has no available caption tracks")
        elif key == Qt.Key.Key_M:
            self.audio.setMuted(not self.audio.isMuted())
        elif key in (Qt.Key.Key_Space,Qt.Key.Key_K):
            self.toggle()
        elif self.media.isSeekable():
            step = -10000 if key == Qt.Key.Key_J else 10000
            self.media.setPosition(max(0,min(self.media.duration(),self.media.position()+step)))
        return True

    def toggle(self):
        if self.media.isPlaying():self.media.pause()
        else:self.media.play()
    def set_playback_fullscreen(self, enabled):
        margin = 0 if enabled else 9
        self.layout().setContentsMargins(margin, margin, margin, margin)

    def refresh_caption_tracks(self):
        tracks = self.media.subtitleTracks()
        self.captions.clear()
        self.captions.addItem("Captions off" if tracks else "No embedded captions")
        for index, track in enumerate(tracks, 1):
            title = track.stringValue(QMediaMetaData.Key.Title) or track.stringValue(QMediaMetaData.Key.Language)
            self.captions.addItem(title or f"Caption track {index}")
        self.captions.setEnabled(bool(tracks))
        self.captions.setCurrentIndex(self.media.activeSubtitleTrack() + 1)

    def restore_position(self, seekable):
        if seekable and self.restore_ms:
            target, self.restore_ms = self.restore_ms, 0
            self.media.setPosition(target)

    def record_position(self, ms):
        if self.restore_ms or ms <= 0 or ms//1000 == getattr(self,"last_second",-1):
            return
        self.last_second = ms//1000
        self.room.record_progress(dict(key=bytes(self.media.source().toEncoded()).decode("ascii"),
                                       position=ms/1000,duration=self.media.duration()/1000))

    def open(self,url):
        mark = self.room.playback
        self.last_second = -1
        self.restore_ms = round(mark["position"]*1000) if mark.get("key") == self.room.last_page else 0
        self.video.setFocus();self.status.clear();self.media.setSource(url);self.media.play()
    def stop(self):
        if self.isVisible():
            self.room.exit_playback_fullscreen()
        self.media.stop();self.media.setSource(QUrl())
