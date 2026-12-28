"""Scoped registered media catalogue; metadata never inferred from file names."""
from src.gui.compact_controls import CompactControls
from pathlib import Path
from PySide6.QtCore import Qt,Signal
from PySide6.QtWidgets import (QWidget,QVBoxLayout,QHBoxLayout,QListWidget,QListWidgetItem,
    QPushButton,QCheckBox,QFileDialog,QInputDialog,QMessageBox,QLineEdit,QComboBox,
    QDialog,QFormLayout,QDialogButtonBox,QPlainTextEdit,QLabel)
from src.services.video_catalogue_service import VideoCatalogue

class MediaPanel(QWidget):
    video_selected=Signal(object)
    def __init__(self,window):
        super().__init__();self.window=window;self.records={}
        layout=QVBoxLayout(self)
        self.search=QLineEdit(placeholderText="Find video by name or description");layout.addWidget(self.search)
        filters=CompactControls();layout.addLayout(filters)
        self.archived=QCheckBox("Include archived videos");filters.addWidget(self.archived)
        self.order=QComboBox()
        for label in ("Name A–Z","Name Z–A","Newest ID","Duration"):self.order.addItem(label)
        filters.addWidget(self.order)
        self.videos=QListWidget();layout.addWidget(self.videos)
        self.details=QLabel("Select a video to see its metadata.");self.details.setWordWrap(True)
        self.details.setTextFormat(Qt.PlainText);self.details.setTextInteractionFlags(Qt.TextSelectableByMouse);layout.addWidget(self.details)
        self.search.textChanged.connect(self.render);self.order.currentIndexChanged.connect(self.render)
        self.archived.toggled.connect(lambda _:window.guarded(self.reload))
        self.videos.currentItemChanged.connect(self.show_details)
        self.videos.itemDoubleClicked.connect(lambda _:window.guarded(self.open_video))
        for commands in ((("Refresh",self.reload),("Import",self.import_video),("Open",self.open_video)),
                         (("Edit details",self.rename),("Metadata",self.metadata),("Relink",self.relink)),
                         (("Archive / Restore",self.toggle_archive),("Delete empty archived",self.delete_empty))):
            row=CompactControls();layout.addLayout(row)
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
        self.render()
    def render(self,*_):
        current=self.videos.currentItem();chosen=current.data(Qt.UserRole) if current else None
        values=list(self.records.values());sort=self.order.currentIndex()
        values.sort(key=(lambda r:(r.duration is None,r.duration or 0,r.id)) if sort==3 else
                    (lambda r:-r.id) if sort==2 else (lambda r:(r.filename.casefold(),r.id)),reverse=sort==1)
        needle=self.search.text().casefold()
        self.videos.clear()
        for r in values:
            if needle not in (r.filename+" "+(r.description or "")).casefold():continue
            item=QListWidgetItem(r.filename+(" [Archived]" if r.archived else ""))
            item.setData(Qt.UserRole,r.id);self.videos.addItem(item)
            if chosen==r.id:self.videos.setCurrentItem(item)
        self.show_details()
    def selected(self):
        item=self.videos.currentItem()
        if not item:raise ValueError("Choose a video")
        return self.records[item.data(Qt.UserRole)]
    def describe(self,r,full=False):
        scope=self.window.workspace.state.scope
        count=(str(scope.frame_count)+" decoded-source frames (viewer)") if scope and scope.video_id==r.id else (
            f"approx. {round(r.duration*r.fps)} frames (duration × nominal FPS)" if r.duration and r.fps else "Frame count unavailable")
        summary=f"#{r.id} · {r.width or '?'} × {r.height or '?'} px · {r.fps or '?'} FPS · {r.duration if r.duration is not None else '?'} s\n{count}\nCodec: {r.codec or 'unknown'} · bytes: {r.file_size if r.file_size is not None else 'unknown'}"
        if full:summary+=f"\nProject #{r.project_id}\nName: {r.filename}\nDescription: {r.description or '—'}\nPath: {r.path}\nFile available: {Path(r.path).is_file()}\nSHA-256: {r.content_sha256 or 'not recorded'}\nCatalogue revision: {r.revision}\nArchived: {r.archived}"
        return summary
    def show_details(self,*_):
        try:self.details.setText(self.describe(self.selected()))
        except ValueError:self.details.setText("Select a video to see its metadata.")
    def metadata(self):
        r=self.selected()
        dialog=QDialog(self);dialog.setWindowTitle("Video metadata");dialog.resize(720,420)
        layout=QVBoxLayout(dialog);info=QPlainTextEdit(self.describe(r,True));info.setReadOnly(True);layout.addWidget(info)
        buttons=QDialogButtonBox(QDialogButtonBox.Close);buttons.rejected.connect(dialog.reject);layout.addWidget(buttons);dialog.exec()
    def import_video(self):
        pid=self.project_id()
        paths,_=QFileDialog.getOpenFileNames(self,"Import videos","","Videos (*.mp4 *.mov *.avi *.mkv *.m4v *.webm)")
        if not paths:return
        report=[]
        for path in paths:
            try:
                if self.project_id()!=pid:raise ValueError("Project changed")
                r=self.service().import_video(pid,path);report.append(f"Imported: {r.filename} (#{r.id})")
            except Exception as exc:
                report.append(f"Not imported: {Path(path).name} ({str(exc) if isinstance(exc,ValueError) else type(exc).__name__})")
        self.reload()
        QMessageBox.information(self,"Import results (independent files)","\n".join(report))
    def open_video(self):
        record=self.service().get(self.project_id(),self.selected().id)
        self.video_selected.emit(record);self.show_details()
        self.window.statusBar().showMessage(f"Video selected: {record.filename}")
    def rename(self):
        r=self.selected();d=QDialog(self);d.setWindowTitle("Edit video details")
        form=QFormLayout(d);name=QLineEdit(r.filename);description=QPlainTextEdit(r.description or "")
        form.addRow("Display name",name);form.addRow("Description",description)
        buttons=QDialogButtonBox(QDialogButtonBox.Ok|QDialogButtonBox.Cancel);form.addRow(buttons);buttons.accepted.connect(d.accept);buttons.rejected.connect(d.reject)
        if d.exec():
            new=self.service().update(r,filename=name.text(),description=description.toPlainText());self.reload()
            if self.window.workspace.state.scope and self.window.workspace.state.scope.video_id==r.id:self.window.scope_panel.select_media(new)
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
    window.add_action(window.file_menu,"Selected video metadata",panel.metadata)
