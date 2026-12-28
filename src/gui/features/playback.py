"""Frame-authoritative registered CFR video viewer with playback controls."""
from math import isclose
import cv2
from PySide6.QtCore import Qt,QTimer,QSignalBlocker
from PySide6.QtGui import QImage,QPixmap
from PySide6.QtWidgets import (QWidget,QVBoxLayout,QHBoxLayout,QLabel,QPushButton,
    QSlider,QComboBox,QSpinBox,QMessageBox,QInputDialog)
from src.video.playback import VideoPlaybackEngine
from src.gui.workspace import VideoScope
from src.services.video_catalogue_service import hash_file

from src.gui.video_canvas import VideoCanvas
from src.gui.compact_controls import CompactControls

class VideoViewer(QWidget):
    def __init__(self,window):
        super().__init__();self.window=window;self.engine=VideoPlaybackEngine()
        self.timer=QTimer(self);self.timer.timeout.connect(self.tick)
        self.loop=False;self.loop_range=None
        try:self.precision=int(window.settings.value("time_precision",3))
        except (ValueError,TypeError):self.precision=3
        if not 0<=self.precision<=6:self.precision=3
        self.clock_format=str(window.settings.value("time_format","seconds"))=="clock"
        layout=QVBoxLayout(self);layout.setContentsMargins(4,4,4,4);layout.setSpacing(4);self.surface=VideoCanvas(window.workspace);layout.addWidget(self.surface,1)
        self.time_label=QLabel("No video");self.time_label.setWordWrap(True);layout.addWidget(self.time_label)
        self.slider=QSlider(Qt.Horizontal);self.slider.setRange(0,0);layout.addWidget(self.slider)
        self.slider.sliderPressed.connect(self.pause);self.slider.valueChanged.connect(self.slider_changed)
        row=CompactControls();layout.addLayout(row)
        for label,handler in (("|◀",lambda:self.seek(0)),("◀",lambda:self.step(-1)),("Play",self.play),("Pause",self.pause),("Stop",self.stop),("▶",lambda:self.step(1)),("▶|",self.last),("Loop on/off",self.toggle_loop)):
            button=QPushButton(label);row.addWidget(button);button.clicked.connect(lambda _,f=handler:window.guarded(f))
        self.speed=QComboBox()
        for v in (.25,.5,1,1.5,2):self.speed.addItem(f"{v:g}×",v)
        custom=QPushButton("Custom speed");row.addWidget(custom);custom.clicked.connect(lambda:window.guarded(self.custom_speed))
        self.speed.setCurrentIndex(2);self.speed.currentIndexChanged.connect(self.update_timer);row.addWidget(self.speed)
        self.jump=QSpinBox();self.jump.setRange(0,0);self.jump.setPrefix("Frame ");self.jump.setMinimumWidth(90)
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
            scope=VideoScope(record.project_id,record.id,self.engine.width,self.engine.height,record.fps,self.engine.frame_count)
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
        self.pause();self.loop_range=None;self.engine.close();self.surface.reset();self.time_label.setText("No video")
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
        self.update_readout()
        self.window.frame_changed.emit()
    def update_readout(self):
        from src.annotation.time_display import format_time
        state=self.window.workspace.state
        if not state.frame_ready:return
        i=state.frame_index;scope=state.scope
        current=format_time(scope.timestamp(i),self.precision,clock=self.clock_format)
        duration=format_time(scope.duration,self.precision,clock=self.clock_format)
        self.time_label.setText(f"Frame {i:,} / {scope.frame_count-1:,}   |   {current} / {duration}   |   nominal CFR")
    def time_preferences(self):
        precision,ok=QInputDialog.getInt(self,"Display precision","Decimal places (stored times unchanged)",self.precision,0,6)
        if not ok:return
        choices=["Seconds","HH:MM:SS"]
        style,ok=QInputDialog.getItem(self,"Time display","Format",choices,int(self.clock_format),False)
        if not ok:return
        self.precision=precision;self.clock_format=style==choices[1]
        self.window.settings.setValue("time_precision",precision);self.window.settings.setValue("time_format","clock" if self.clock_format else "seconds")
        if hasattr(self.window,"timeline"):self.window.timeline.sync_time_display()
        self.update_readout()
    def slider_changed(self,index):
        if self.engine.is_opened:self.window.guarded(lambda:self.seek(index))
    def step(self,delta):
        self.pause();state=self.window.workspace.state
        if state.scope is None:raise ValueError("No video")
        self.seek(max(0,min(state.scope.frame_count-1,(state.frame_index or 0)+delta)))
    def last(self):
        self.pause();self.seek(self.window.workspace.state.scope.frame_count-1)
    def toggle_loop(self):
        self.loop=not self.loop;self.loop_range=None
        self.window.statusBar().showMessage(f"Loop {'on' if self.loop else 'off'}")
    def custom_speed(self):
        value,ok=QInputDialog.getDouble(self,"Playback speed","Speed multiplier (timestamps unchanged)",float(self.speed.currentData()),0.05,8.0,2)
        if ok:
            idx=self.speed.findData(value)
            if idx<0:self.speed.addItem(f"{value:g}×",value);idx=self.speed.count()-1
            self.speed.setCurrentIndex(idx)
    def update_timer(self):
        if self.timer.isActive():self.play()
    def play(self):
        if not self.engine.is_opened:raise ValueError("No video")
        self.timer.start(max(1,round(1000/(self.engine.fps*self.speed.currentData()))))
    def stop(self):
        self.pause()
        if self.engine.is_opened:self.seek(0)
    def pause(self):
        self.timer.stop()
    def tick(self):
        state=self.window.workspace.state
        if not state.frame_ready:self.pause();return
        index=state.frame_index+1
        if self.loop and self.loop_range and index>self.loop_range[1]:index=self.loop_range[0]
        if index>=state.scope.frame_count:
            if not self.loop:self.pause();return
            index=0
        self.window.guarded(lambda:self.seek(index))

def install(window):
    viewer=VideoViewer(window);window.viewer=viewer;window.setCentralWidget(viewer)
    window.add_action(window.research_menu,"Draw / edit box",lambda:(viewer.pause(),viewer.surface.set_draw_mode(True)),"B",toolbar=True)
    window.add_action(window.research_menu,"Pan canvas",lambda:viewer.surface.set_draw_mode(False),"H",toolbar=True)
    window.add_action(window.research_menu,"Clear box draft",viewer.surface.clear_draft)
    window.add_action(window.view_menu,"Time display preferences",viewer.time_preferences)
    window.add_action(window.view_menu,"Fit video",viewer.surface.fit_image,"Ctrl+0")
    window.add_action(window.view_menu,"Zoom in",lambda:viewer.surface.zoom(1.2),"Ctrl++")
    window.add_action(window.view_menu,"Zoom out",lambda:viewer.surface.zoom(1/1.2),"Ctrl+-")
    window.add_action(window.view_menu,"Fullscreen",lambda:window.showNormal() if window.isFullScreen() else window.showFullScreen(),"F11")
    window.add_action(window.view_menu,"Play video",viewer.play)
    window.add_action(window.view_menu,"Pause video",viewer.pause,"Space")
    window.add_action(window.view_menu,"Next frame",lambda:viewer.step(1),"Right")
    window.add_action(window.view_menu,"Previous frame",lambda:viewer.step(-1),"Left")
