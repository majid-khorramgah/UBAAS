"""Frame-authoritative registered CFR video viewer with playback controls."""
from math import isclose
import cv2
from PySide6.QtCore import Qt,QTimer,QSignalBlocker
from PySide6.QtGui import QImage,QPixmap
from PySide6.QtWidgets import (QWidget,QVBoxLayout,QHBoxLayout,QLabel,QPushButton,
    QSlider,QComboBox,QSpinBox,QMessageBox)
from src.video.playback import VideoPlaybackEngine
from src.gui.workspace import VideoScope
from src.services.video_catalogue_service import hash_file

class FrameSurface(QLabel):
    def __init__(self):
        super().__init__("Open a registered video")
        self.setAlignment(Qt.AlignCenter)
        self.setMinimumSize(320,220)
        self.setStyleSheet("background: #10151b; color: #b6c4d2;")
        self.original=None
    def display(self,frame):
        rgb=cv2.cvtColor(frame,cv2.COLOR_BGR2RGB)
        h,w=rgb.shape[:2]
        self.original=QPixmap.fromImage(QImage(rgb.data,w,h,rgb.strides[0],QImage.Format_RGB888).copy())
        self.refresh()
    def refresh(self):
        if self.original is not None:
            self.setPixmap(self.original.scaled(self.size(),Qt.KeepAspectRatio,Qt.SmoothTransformation))
    def resizeEvent(self,event):
        super().resizeEvent(event);self.refresh()
    def reset(self):
        self.original=None;self.clear();self.setText("Open a registered video")

class VideoViewer(QWidget):
    def __init__(self,window):
        super().__init__();self.window=window;self.engine=VideoPlaybackEngine()
        self.timer=QTimer(self);self.timer.timeout.connect(self.tick)
        self.loop=False
        layout=QVBoxLayout(self);self.surface=FrameSurface();layout.addWidget(self.surface,1)
        self.time_label=QLabel("No video");layout.addWidget(self.time_label)
        self.slider=QSlider(Qt.Horizontal);self.slider.setRange(0,0);layout.addWidget(self.slider)
        self.slider.sliderPressed.connect(self.pause);self.slider.valueChanged.connect(self.slider_changed)
        row=QHBoxLayout();layout.addLayout(row)
        for label,handler in (("|◀",lambda:self.seek(0)),("◀",lambda:self.step(-1)),("Play",self.play),("Pause",self.pause),("▶",lambda:self.step(1)),("▶|",self.last),("Loop on/off",self.toggle_loop)):
            button=QPushButton(label);row.addWidget(button);button.clicked.connect(lambda _,f=handler:window.guarded(f))
        self.speed=QComboBox()
        for v in (.25,.5,1,1.5,2):self.speed.addItem(f"{v:g}×",v)
        self.speed.setCurrentIndex(2);self.speed.currentIndexChanged.connect(self.update_timer);row.addWidget(self.speed)
        self.jump=QSpinBox();self.jump.setRange(0,0);self.jump.setPrefix("Frame ")
        row.addWidget(self.jump)
        jump=QPushButton("Go");row.addWidget(jump);jump.clicked.connect(lambda:window.guarded(lambda:self.seek(self.jump.value())))
        window.scope_changed.connect(self.reset_if_closed)
        window.media.video_selected.connect(lambda r:window.guarded(lambda:self.ask_open(r)))
    def ask_open(self,record):
        if QMessageBox.question(self,"Video timing","Open using nominal constant-frame-rate timing? Confirm the source is CFR. VFR research timing is not supported.")==QMessageBox.Yes:
            self.open_video(record,cfr_confirmed=True)
    def open_video(self,record,*,cfr_confirmed=False):
        if not cfr_confirmed:raise ValueError("Confirm CFR timing")
        self.close_media();ticket=self.window.workspace.request_video(record.id)
        try:
            if record.project_id!=ticket.project_id:raise ValueError("Wrong video project")
            if record.content_sha256 and hash_file(record.path)!=record.content_sha256:raise ValueError("Media changed")
            self.engine.open(record.path)
            if (self.engine.width,self.engine.height)!=(record.width,record.height) or not record.fps or not isclose(self.engine.fps,record.fps,rel_tol=1e-4):
                raise ValueError("Video metadata differs from decoder")
            scope=VideoScope(record.project_id,record.id,self.engine.width,self.engine.height,self.engine.fps,self.engine.frame_count)
            if record.duration is None or not isclose(scope.duration,record.duration,abs_tol=1/scope.fps):
                raise ValueError("Video duration differs")
            self.window.workspace.complete_video(ticket,scope)
            with QSignalBlocker(self.slider):self.slider.setRange(0,scope.frame_count-1)
            self.jump.setRange(0,scope.frame_count-1)
            self.seek(0)
            self.window.scope_changed.emit()
        except Exception:
            self.close_media();self.window.workspace.close_video();self.window.scope_changed.emit();raise
    def reset_if_closed(self):
        if self.window.workspace.state.scope is None:self.close_media()
    def close_media(self):
        self.pause();self.engine.close();self.surface.reset();self.time_label.setText("No video")
        with QSignalBlocker(self.slider):self.slider.setRange(0,0)
        self.jump.setRange(0,0)
    def seek(self,index):
        scope=self.window.workspace.state.scope
        if scope is None:raise ValueError("No opened video")
        ticket=self.window.workspace.request_frame(index)
        try:
            self.engine.seek_frame(index);frame=self.engine.read_frame()
            if frame is None or frame.shape[:2]!=(scope.height,scope.width):raise ValueError("Frame decode failed")
            self.surface.display(frame)
            self.window.workspace.complete_frame(ticket,self.engine.current_frame_index)
        except Exception:
            self.window.workspace.fail_frame(ticket);self.surface.reset();self.pause();self.window.frame_changed.emit();raise
        with QSignalBlocker(self.slider):self.slider.setValue(index)
        self.jump.setValue(index)
        self.time_label.setText(f"Frame {index:,} / {scope.frame_count-1:,}   |   {scope.timestamp(index):.3f} s / {scope.duration:.3f} s   |   nominal CFR")
        self.window.frame_changed.emit()
    def slider_changed(self,index):
        if self.engine.is_opened:self.window.guarded(lambda:self.seek(index))
    def step(self,delta):
        self.pause();state=self.window.workspace.state
        if state.scope is None:raise ValueError("No video")
        self.seek(max(0,min(state.scope.frame_count-1,(state.frame_index or 0)+delta)))
    def last(self):
        self.pause();self.seek(self.window.workspace.state.scope.frame_count-1)
    def toggle_loop(self):
        self.loop=not self.loop
        self.window.statusBar().showMessage(f"Loop {'on' if self.loop else 'off'}")
    def update_timer(self):
        if self.timer.isActive():self.play()
    def play(self):
        if not self.engine.is_opened:raise ValueError("No video")
        self.timer.start(max(1,round(1000/(self.engine.fps*self.speed.currentData()))))
    def pause(self):
        self.timer.stop()
    def tick(self):
        state=self.window.workspace.state
        if not state.frame_ready:self.pause();return
        index=state.frame_index+1
        if index>=state.scope.frame_count:
            if not self.loop:self.pause();return
            index=0
        self.window.guarded(lambda:self.seek(index))

def install(window):
    viewer=VideoViewer(window);window.viewer=viewer;window.setCentralWidget(viewer)
    window.add_action(window.view_menu,"Play video",viewer.play)
    window.add_action(window.view_menu,"Pause video",viewer.pause,"Space")
    window.add_action(window.view_menu,"Next frame",lambda:viewer.step(1),"Right")
    window.add_action(window.view_menu,"Previous frame",lambda:viewer.step(-1),"Left")
