"""Main desktop shell. Local video preview does not import into the database."""
from pathlib import Path
import cv2
from PySide6.QtCore import Qt, QTimer, QSignalBlocker
from PySide6.QtGui import QAction, QActionGroup, QImage, QPixmap, QKeySequence
from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QLabel, QVBoxLayout,
    QHBoxLayout, QPushButton, QSlider, QComboBox, QDockWidget, QFileDialog,
    QMessageBox, QToolBar, QTreeWidget, QTreeWidgetItem)
from src.gui.design_system import Theme, apply_theme, WORKSPACES
from src.gui.video_session import VideoSession
from src.gui.project_catalog import ProjectCatalog, VideoCatalog

def session_factory():
    from src.database.connection import SessionLocal
    return SessionLocal

class LazySessionFactory:
    def __call__(self):
        return session_factory()()
    def begin(self):
        return session_factory().begin()

def catalogue():
    from src.database.connection import SessionLocal
    from src.services.workspace_catalog import WorkspaceCatalog
    return WorkspaceCatalog(SessionLocal)

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle('UBAAS — Research Workspace')
        self.resize(1280, 800)
        self.session = VideoSession()
        self.active_scope = None
        self.active_video = None
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.theme = Theme.SYSTEM
        self.pixmap = QPixmap()
        self.viewer = QLabel('Open a local video to begin')
        self.viewer.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.viewer.setMinimumSize(320, 180)
        from PySide6.QtWidgets import QSizePolicy
        self.viewer.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)
        self.viewer.setStyleSheet('background:#111827;color:#f1f5f9;')
        central = QWidget(); layout = QVBoxLayout(central)
        layout.addWidget(self.viewer, 1)
        controls = QHBoxLayout(); layout.addLayout(controls)
        self.play_button = QPushButton('Play'); self.play_button.clicked.connect(self.toggle_play)
        self.prev = QPushButton('Previous frame'); self.prev.clicked.connect(lambda: self.step(-1))
        self.next = QPushButton('Next frame'); self.next.clicked.connect(lambda: self.step(1))
        for w in (self.prev, self.play_button, self.next): controls.addWidget(w)
        self.speed = QComboBox(); self.speed.addItems(['0.25','0.5','1','1.5','2']); self.speed.setCurrentText('1')
        self.speed.currentTextChanged.connect(self.update_interval); controls.addWidget(self.speed)
        self.slider = QSlider(Qt.Orientation.Horizontal); self.slider.setRange(0,0)
        self.slider.sliderPressed.connect(self.pause); self.slider.valueChanged.connect(self.seek)
        layout.addWidget(self.slider)
        self.position = QLabel('No video'); layout.addWidget(self.position)
        self.setCentralWidget(central)
        self.project_catalog = ProjectCatalog(catalogue)
        self.video_catalog = VideoCatalog(catalogue)
        self.project_catalog.project_changed.connect(self.video_catalog.set_project)
        self.video_catalog.invalidated.connect(self.clear_research_scope)
        self.video_catalog.open_requested.connect(self.open_research_video)
        explorer_widget=QWidget(); explorer_layout=QVBoxLayout(explorer_widget)
        explorer_layout.addWidget(self.project_catalog); explorer_layout.addWidget(self.video_catalog); explorer_layout.addStretch()
        self.properties = QLabel('No video'); self.properties.setWordWrap(True)
        self.explorer = self.dock('Project Explorer', explorer_widget, Qt.DockWidgetArea.LeftDockWidgetArea)
        self.inspector = self.dock('Video Properties', self.properties, Qt.DockWidgetArea.RightDockWidgetArea)
        self.timeline = self.dock('Timeline', QLabel('Behaviour timeline integration: phase 18.4'), Qt.DockWidgetArea.BottomDockWidgetArea)
        from src.gui.subject_track_panels import ResearchPanels
        self.research_panels = ResearchPanels()
        self.scope_dock = self.dock('Research Scope', self.research_panels, Qt.DockWidgetArea.LeftDockWidgetArea)
        self.subject_dock = self.dock('Subjects', self.research_panels.subjects, Qt.DockWidgetArea.RightDockWidgetArea)
        self.track_dock = self.dock('Tracks', self.research_panels.tracks, Qt.DockWidgetArea.BottomDockWidgetArea)
        from src.gui.annotation_workspace import AnnotationWorkspace
        self.annotation_workspace=AnnotationWorkspace(self,LazySessionFactory())
        self.annotation_dock=self.dock("Behaviour / Ethogram",self.annotation_workspace,Qt.DockWidgetArea.RightDockWidgetArea)
        file = self.menuBar().addMenu('&File'); view = self.menuBar().addMenu('&View')
        self.open_action = QAction('Open local video…', self); self.open_action.setShortcut(QKeySequence.StandardKey.Open); self.open_action.triggered.connect(self.choose_video); file.addAction(self.open_action)
        close = file.addAction('Close video'); close.triggered.connect(self.close_video)
        quit_action = file.addAction('Exit'); quit_action.triggered.connect(self.close)
        toolbar = QToolBar('Main tools', self); toolbar.setObjectName('mainTools'); self.addToolBar(toolbar); toolbar.addAction(self.open_action)
        self.workspace = QComboBox(); self.workspace.addItems(WORKSPACES); self.workspace.setCurrentText('Video Review'); self.workspace.currentTextChanged.connect(self.switch_workspace); toolbar.addWidget(self.workspace)
        for dock in (self.explorer,self.inspector,self.timeline,self.scope_dock,self.subject_dock,self.track_dock,self.annotation_dock): view.addAction(dock.toggleViewAction())
        themes = view.addMenu('Theme'); group = QActionGroup(self); group.setExclusive(True)
        for theme in Theme:
            action = themes.addAction(theme.value.title()); action.setCheckable(True); group.addAction(action); action.setChecked(theme is self.theme); action.triggered.connect(lambda checked=False,t=theme: self.set_theme(t))
        QApplication.instance().styleHints().colorSchemeChanged.connect(self.refresh_theme)
        self.refresh_theme(); self.refresh(); self.switch_workspace(self.workspace.currentText())

    def dock(self, name, widget, area):
        dock = QDockWidget(name,self); dock.setObjectName(name.replace(' ','_')); dock.setWidget(widget); self.addDockWidget(area,dock); return dock

    def switch_workspace(self, name):
        self.explorer.setVisible(True); self.inspector.setVisible(name != 'Projects'); self.timeline.setVisible(name in ('Tracking','Annotation','Research'))
        for dock in (self.scope_dock,self.subject_dock,self.track_dock): dock.setVisible(name in ('Tracking','Annotation'))
        self.annotation_dock.setVisible(name == 'Annotation')
        self.statusBar().showMessage(f'{name} workspace')

    def set_theme(self, theme):
        self.theme = theme; self.refresh_theme()

    def refresh_theme(self, *_):
        apply_theme(self,self.theme)

    def choose_video(self):
        path,_ = QFileDialog.getOpenFileName(self,'Open local video','','Videos (*.mp4 *.mov *.avi *.mkv);;All files (*)')
        if path: self.open_video(path)

    def clear_research_scope(self,*_):
        if self.active_scope is not None:
            self.pause(); self.session.close()
        self.active_scope = None; self.active_video = None
        if hasattr(self,"research_panels"):
            self.research_panels.set_scope(None)
        self.scope_changed()
        if hasattr(self,"position"): self.refresh()

    def require_scope(self):
        if self.active_scope is None or self.session.frame is None:
            raise ValueError("Open an imported research video")
        row=catalogue().scope(*self.active_scope)
        if str(Path(row.file_path).resolve())!=str(Path(self.session.path).resolve()):
            raise ValueError("Video path changed; reopen the research video")
        return row

    def scope_changed(self):
        if hasattr(self,"annotation_workspace"):self.annotation_workspace.set_scope(self.active_scope)

    def seek_time(self,seconds):
        if self.session.frame is not None:
            self.seek(round(seconds*self.session.engine.fps))

    def refresh_timeline(self):
        pass

    def open_research_video(self,row):
        try:
            row=catalogue().scope(row.project_id,row.id)
        except Exception as exc:
            self.clear_research_scope()
            QMessageBox.warning(self,"Invalid research scope",str(exc));return False
        self.clear_research_scope()
        if not self.open_video(row.file_path):return False
        self.active_scope=(row.project_id,row.id);self.active_video=row
        self.research_panels.set_scope(self.active_scope)
        self.scope_changed();self.refresh();return True

    def open_video(self,path):
        self.clear_research_scope()
        self.pause()
        try: self.session.open(path)
        except Exception as exc:
            QMessageBox.warning(self,'Video open failed',str(exc)); return False
        self.refresh(); return True

    def close_video(self):
        self.clear_research_scope(); self.pause(); self.session.close(); self.refresh()

    def pause(self):
        self.timer.stop(); self.play_button.setText('Play')

    def update_interval(self,*_):
        if self.session.frame is not None:
            self.timer.setInterval(max(1, min(2147483647, round(1000/self.session.engine.fps/float(self.speed.currentText())))))

    def toggle_play(self):
        if self.timer.isActive(): self.pause(); return
        if self.session.frame is None: return
        if self.session.engine.current_frame_index == self.session.engine.frame_count-1: self.seek(0)
        if self.session.frame is None: return
        self.update_interval(); self.timer.start(); self.play_button.setText('Pause')

    def seek(self,index):
        if self.session.frame is None: return
        self.pause()
        try: self.session.seek(index)
        except Exception as exc: self.statusBar().showMessage(str(exc))
        self.refresh()

    def step(self,delta):
        if self.session.frame is not None: self.seek(self.session.engine.current_frame_index+delta)

    def tick(self):
        try:
            if not self.session.advance(): self.pause()
        except Exception as exc:
            self.pause(); self.statusBar().showMessage(str(exc))
        self.refresh()

    def refresh(self):
        e=self.session.engine; active=self.session.frame is not None
        for w in (self.slider,self.play_button,self.prev,self.next,self.speed): w.setEnabled(active)
        with QSignalBlocker(self.slider):
            self.slider.setRange(0,e.frame_count-1 if active else 0); self.slider.setValue(e.current_frame_index)
        if not active:
            self.pixmap=QPixmap(); self.viewer.clear(); self.viewer.setText('Open a local video to begin'); self.position.setText('No video'); self.properties.setText('No video'); return
        self.properties.setText(f'{e.width} × {e.height} px\n{e.fps:.3f} nominal fps\n{e.frame_count} frames\n{e.duration:.3f} s nominal duration')
        self.position.setText(('Research video  |  ' if self.active_scope else 'Local preview — read only  |  ') + f'Frame {e.current_frame_index} / {e.frame_count-1}  |  {e.current_time:.3f} s (nominal)')
        rgb=cv2.cvtColor(self.session.frame,cv2.COLOR_BGR2RGB); h,w=rgb.shape[:2]
        self.pixmap=QPixmap.fromImage(QImage(rgb.data,w,h,rgb.strides[0],QImage.Format.Format_RGB888).copy()); self.fit_frame()

    def fit_frame(self):
        if not self.pixmap.isNull(): self.viewer.setPixmap(self.pixmap.scaled(self.viewer.size(),Qt.AspectRatioMode.KeepAspectRatio,Qt.TransformationMode.SmoothTransformation))

    def resizeEvent(self,event):
        super().resizeEvent(event)
        if hasattr(self,'viewer'): self.fit_frame()

    def closeEvent(self,event):
        self.pause(); self.session.close(); super().closeEvent(event)

def run():
    app=QApplication.instance() or QApplication([])
    window=MainWindow(); window.show(); return app.exec()
