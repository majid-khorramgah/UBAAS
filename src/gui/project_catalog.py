"""Project catalogue with explicit selection and reversible archive."""
from PySide6.QtCore import Signal
from PySide6.QtWidgets import (QWidget,QVBoxLayout,QHBoxLayout,QComboBox,QPushButton,QCheckBox,
    QLabel,QDialog,QDialogButtonBox,QFormLayout,QLineEdit,QPlainTextEdit,QMessageBox)

def project_dialog(parent, row=None):
    dialog=QDialog(parent);dialog.setWindowTitle("Edit project" if row else "New research project")
    form=QFormLayout(dialog);name=QLineEdit(row.name if row else "")
    description=QPlainTextEdit(row.description or "" if row else "")
    city=QLineEdit(row.city or "" if row else "");country=QLineEdit(row.country or "" if row else "")
    for label,w in (("Name",name),("Description",description),("City",city),("Country",country)):form.addRow(label,w)
    buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel)
    buttons.accepted.connect(dialog.accept);buttons.rejected.connect(dialog.reject);form.addRow(buttons)
    if dialog.exec()!=QDialog.DialogCode.Accepted:return None
    return name.text(),description.toPlainText(),city.text(),country.text()

class ProjectCatalog(QWidget):
    project_changed=Signal(object)
    def __init__(self, factory):
        super().__init__();self.factory=factory
        layout=QVBoxLayout(self);layout.addWidget(QLabel("Research project"))
        self.projects=QComboBox();layout.addWidget(self.projects)
        self.archived=QCheckBox("Include archived projects");layout.addWidget(self.archived)
        for label,slot in (("Refresh projects",self.reload),("New project…",self.create),("Edit project…",self.edit),
                           ("Archive / restore project",self.archive),("Inspect possible test data",self.audit)):
            button=QPushButton(label);button.clicked.connect(slot);layout.addWidget(button)
        self.status=QLabel("Refresh to connect to the database");self.status.setWordWrap(True);layout.addWidget(self.status)
        self.projects.currentIndexChanged.connect(self.changed);self.archived.toggled.connect(self.reload)
    def changed(self,*_):
        self.project_changed.emit(self.projects.currentData())
    def reload(self,*_,select_id=None):
        old=self.projects.currentData();target=select_id or (old.id if old else None)
        self.projects.blockSignals(True);self.projects.clear();self.projects.addItem("Select project",None)
        try:
            rows=self.factory().projects(self.archived.isChecked())
            for row in rows:self.projects.addItem(f"{row.name}  ·  #{row.id}"+(" (archived)" if row.is_archived else ""),row)
            self.projects.setCurrentIndex(next((i for i in range(1,self.projects.count()) if self.projects.itemData(i).id==target),0))
            self.status.setText(f"{len(rows)} projects")
        except Exception as exc:self.status.setText(f"Database unavailable: {type(exc).__name__}. Check database configuration and migration.")
        finally:self.projects.blockSignals(False);self.changed()
    def create(self):
        values=project_dialog(self)
        if values is not None:
            try:row=self.factory().project(*values);self.reload(select_id=row.id)
            except Exception as exc:self.error(exc)
    def edit(self):
        row=self.projects.currentData()
        if row is None or row.is_archived:return
        values=project_dialog(self,row)
        if values is not None:
            try:self.factory().project(*values,previous=row);self.reload(select_id=row.id)
            except Exception as exc:self.error(exc)
    def archive(self):
        row=self.projects.currentData()
        if row is None:return
        if QMessageBox.question(self,"Confirm archive / restore","Change archive state? No video files or annotations will be deleted.")!=QMessageBox.StandardButton.Yes:return
        try:self.factory().archive_project(row,not row.is_archived);self.reload()
        except Exception as exc:self.error(exc)
    def audit(self):
        try:
            rows=self.factory().audit()
            dialog=QDialog(self);dialog.setWindowTitle("Possible test data — read only")
            layout=QVBoxLayout(dialog);layout.addWidget(QLabel("These are candidates, not verified test records. Archive manually if appropriate."))
            out=QPlainTextEdit();out.setReadOnly(True);out.setPlainText("\n".join(f"#{p.id} {p.name}: {', '.join(flags)}" for p,flags in rows) or "No candidates");layout.addWidget(out)
            dialog.resize(780,450);dialog.exec()
        except Exception as exc:self.error(exc)
    def error(self,exc):QMessageBox.warning(self,"Catalogue operation failed",str(exc) if isinstance(exc,ValueError) else type(exc).__name__)

class VideoCatalog(QWidget):
    open_requested=Signal(object)
    invalidated=Signal()
    def __init__(self,factory):
        super().__init__();self.factory=factory;self.project=None
        layout=QVBoxLayout(self);layout.addWidget(QLabel("Imported videos"))
        self.videos=QComboBox();layout.addWidget(self.videos)
        self.archived=QCheckBox("Include archived videos");layout.addWidget(self.archived)
        self.status=QLabel("Select a project");self.status.setWordWrap(True);layout.addWidget(self.status)
        for label,slot in (("Import video…",self.import_video),("Open research video",self.open_video),("Rename display name…",self.rename),("Archive / restore video",self.archive),("Refresh videos",self.reload)):
            b=QPushButton(label);b.clicked.connect(slot);layout.addWidget(b)
        self.archived.toggled.connect(self.reload);self.videos.currentIndexChanged.connect(lambda *_: self.invalidated.emit())
    def set_project(self,project):
        self.project=project;self.reload()
    def reload(self,*_,select_id=None):
        self.invalidated.emit();self.videos.blockSignals(True);self.videos.clear();self.videos.addItem("Select video",None)
        try:
            if self.project is None or self.project.is_archived:
                self.status.setText("Select an active project");return
            rows=self.factory().videos(self.project.id,self.archived.isChecked())
            for row in rows:self.videos.addItem(f"{row.filename} · #{row.id}"+(" (archived)" if row.is_archived else ""),row)
            self.videos.setCurrentIndex(next((i for i in range(1,self.videos.count()) if self.videos.itemData(i).id==select_id),0))
            self.status.setText(f"{len(rows)} imported videos")
        except Exception as exc:self.status.setText(type(exc).__name__)
        finally:self.videos.blockSignals(False)
    def import_video(self):
        from PySide6.QtWidgets import QFileDialog
        if self.project is None or self.project.is_archived:return
        path,_=QFileDialog.getOpenFileName(self,"Import original video","","Videos (*.mp4 *.avi *.mov *.mkv *.m4v *.webm)")
        if not path:return
        try:row=self.factory().import_video(self.project.id,path);self.reload(select_id=row.id)
        except Exception as exc:self.error(exc)
    def open_video(self):
        row=self.videos.currentData()
        if row is None or row.is_archived:return
        self.open_requested.emit(row)
    def rename(self):
        from PySide6.QtWidgets import QInputDialog
        row=self.videos.currentData()
        if row is None:return
        name,ok=QInputDialog.getText(self,"Rename video","Display name (file unchanged)",text=row.filename)
        if ok:
            try:self.factory().rename_video(row,name);self.reload(select_id=row.id)
            except Exception as exc:self.error(exc)
    def archive(self):
        row=self.videos.currentData()
        if row is None:return
        if QMessageBox.question(self,"Confirm archive / restore","Change archive state? Original media and annotations are preserved.")!=QMessageBox.StandardButton.Yes:return
        try:self.factory().archive_video(row,not row.is_archived);self.reload(select_id=row.id)
        except Exception as exc:self.error(exc)
    def error(self,exc):QMessageBox.warning(self,"Video operation failed",str(exc) if isinstance(exc,ValueError) else type(exc).__name__)
