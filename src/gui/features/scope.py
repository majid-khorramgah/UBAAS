"""Researcher identity and scope display, automatically bound to named media."""
import re
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QWidget,QFormLayout,QLineEdit,QLabel,QPushButton

class ScopePanel(QWidget):
    def __init__(self,window):
        super().__init__();self.window=window;self.media=None
        form=QFormLayout(self)
        self.project=QLabel("No project");self.video=QLabel("No video");self.video.setWordWrap(True)
        self.reviewer=QLineEdit(str(window.settings.value("reviewer","")))
        self.reviewer.setPlaceholderText("e.g. researcher_01")
        save=QPushButton("Save researcher");save.clicked.connect(lambda:window.guarded(self.save))
        form.addRow("Project",self.project);form.addRow("Video",self.video);form.addRow("Researcher",self.reviewer);form.addRow(save)
        window.projects.project_selected.connect(lambda r:self.project.setText(r.name))
        window.media.video_selected.connect(self.select_media)
        window.scope_changed.connect(self.refresh)
    def save(self):
        value=self.actor()
        self.window.settings.setValue("reviewer",value)
    def actor(self):
        value=self.reviewer.text().strip()
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}",value):
            raise ValueError("Set a valid researcher identity before editing")
        return value
    def select_media(self,r):
        if r.project_id!=self.window.workspace.state.project_id:raise ValueError("Mismatched video scope")
        self.media=r;self.video.setText(r.filename)
    def refresh(self):
        state=self.window.workspace.state
        if state.project_id is None:self.project.setText("No project")
        if state.scope is None:
            self.media=None;self.video.setText("No video")

def install(window):
    panel=ScopePanel(window);window.scope_panel=panel
    window.add_panel("Scope","Research scope",panel,Qt.RightDockWidgetArea)
