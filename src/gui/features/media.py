from PySide6.QtCore import Qt,Signal
from PySide6.QtWidgets import (QWidget,QVBoxLayout,QHBoxLayout,QListWidget,QListWidgetItem,
    QPushButton,QCheckBox,QFileDialog,QInputDialog,QMessageBox)
from src.services.video_catalogue_service import VideoCatalogue

class MediaPanel(QWidget):
    video_selected=Signal(object)
    def __init__(self,window):
        super().__init__();self.window=window;self.records={}
        layout=QVBoxLayout(self)
        self.archived=QCheckBox("Include archived videos");layout.addWidget(self.archived)
        self.videos=QListWidget();layout.addWidget(self.videos)
        self.archived.toggled.connect(lambda _:window.guarded(self.reload))
        self.videos.itemDoubleClicked.connect(lambda _:window.guarded(self.open_video))
        for commands in ((("Refresh",self.reload),("Import",self.import_video),("Open",self.open_video)),
                         (("Rename",self.rename),("Relink",self.relink),("Archive / Restore",self.toggle_archive),("Delete empty archived",self.delete_empty))):
            row=QHBoxLayout();layout.addLayout(row)
            for title,handler in commands:
                button=QPushButton(title);row.addWidget(button)
                button.clicked.connect(lambda _,f=handler:window.guarded(f))
        window.scope_changed.connect(self.scope_changed)
    def service(self):return VideoCatalogue(self.window.db())
    def project_id(self):
        value=self.window.workspace.state.project_id
        if value is None:raise ValueError("Open a project first")
        return value
    def scope_changed(self):
        if self.window.workspace.state.scope is None:
            self.records={};self.videos.clear()
            if self.window.workspace.state.project_id is not None:self.window.guarded(self.reload)
    def reload(self):
        self.records={r.id:r for r in self.service().list(self.project_id(),self.archived.isChecked())}
        self.videos.clear()
        for r in self.records.values():
            item=QListWidgetItem(r.filename+(" [Archived]" if r.archived else ""))
            item.setData(Qt.UserRole,r.id);self.videos.addItem(item)
    def selected(self):
        item=self.videos.currentItem()
        if not item:raise ValueError("Choose a video")
        return self.records[item.data(Qt.UserRole)]
    def import_video(self):
        pid=self.project_id()
        path,_=QFileDialog.getOpenFileName(self,"Import video","","Videos (*.mp4 *.mov *.avi *.mkv *.m4v *.webm)")
        if path:self.service().import_video(pid,path);self.reload()
    def open_video(self):
        record=self.service().get(self.project_id(),self.selected().id)
        self.video_selected.emit(record)
        self.window.statusBar().showMessage(f"Video selected: {record.filename}")
    def rename(self):
        r=self.selected();name,ok=QInputDialog.getText(self,"Rename video","Display name",text=r.filename)
        if ok:self.service().update(r,filename=name);self.reload()
    def relink(self):
        r=self.selected();path,_=QFileDialog.getOpenFileName(self,"Relink identical managed video")
        if path:self.service().update(r,relink=path);self.reload()
    def delete_empty(self):
        from src.gui.features.catalogue_deletion import delete_empty
        r=self.selected()
        if delete_empty(self.window,"video",self.project_id(),r.id):self.reload()
    def toggle_archive(self):
        r=self.selected()
        if QMessageBox.question(self,"Change media state","Restore video?" if r.archived else "Archive video and preserve its research data?")!=QMessageBox.Yes:return
        self.service().update(r,archive=not r.archived)
        if self.window.workspace.state.scope and self.window.workspace.state.scope.video_id==r.id:
            self.window.workspace.close_video();self.window.scope_changed.emit()
        self.reload()

def install(window):
    panel=MediaPanel(window);window.media=panel
    window.add_panel("Media","Videos",panel,Qt.LeftDockWidgetArea)
    window.add_action(window.file_menu,"Import video",panel.import_video,"Ctrl+I")
