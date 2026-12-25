from PySide6.QtCore import Qt
from PySide6.QtWidgets import QWidget,QVBoxLayout,QHBoxLayout,QListWidget,QListWidgetItem,QPushButton,QCheckBox,QInputDialog,QMessageBox
from src.services.subject_service import SubjectService
from src.services.annotation_selection_service import AnnotationSelectionService

class SubjectPanel(QWidget):
    def __init__(self,window):
        super().__init__();self.window=window;self.records={}
        layout=QVBoxLayout(self)
        self.archived=QCheckBox("Include archived subjects");layout.addWidget(self.archived)
        self.items=QListWidget();layout.addWidget(self.items)
        self.archived.toggled.connect(lambda _:window.guarded(self.reload))
        for commands in ((("Refresh",self.reload),("New subject",self.create),("Select",self.select)),
                         (("Edit",self.edit),("Archive/Restore",self.archive),("Clear selection",self.clear_selection))):
            row=QHBoxLayout();layout.addLayout(row)
            for title,handler in commands:
                button=QPushButton(title);row.addWidget(button)
                button.clicked.connect(lambda _,f=handler:window.guarded(f))
        window.scope_changed.connect(self.clear)
        self.items.itemDoubleClicked.connect(lambda _:window.guarded(self.select))
    def service(self):return SubjectService(self.window.db())
    def pid(self):
        p=self.window.workspace.state.project_id
        if p is None:raise ValueError("Choose project")
        return p
    def clear(self):self.records={};self.items.clear()
    def reload(self):
        self.clear()
        for r in self.service().list_subjects(self.pid(),status="all" if self.archived.isChecked() else "active"):
            self.records[r.subject_id]=r
            item=QListWidgetItem(r.subject_code+(" [Archived]" if not r.is_active else ""));item.setData(Qt.UserRole,r.subject_id)
            self.items.addItem(item)
    def selected(self):
        item=self.items.currentItem()
        if item is None:raise ValueError("Choose subject")
        return self.records[item.data(Qt.UserRole)]
    def create(self):
        code,ok=QInputDialog.getText(self,"New subject","Research subject code")
        if ok:self.service().create(self.pid(),code);self.reload();self.changed()
    def edit(self):
        r=self.selected();code,ok=QInputDialog.getText(self,"Edit subject","Code",text=r.subject_code)
        if not ok:return
        notes,ok=QInputDialog.getMultiLineText(self,"Edit subject","Notes",r.notes or "")
        if ok:self.service().update(self.pid(),r.subject_id,expected_revision=r.revision,subject_code=code,notes=notes or None);self.reload();self.changed()
    def archive(self):
        r=self.selected()
        if r.is_active:
            reason,ok=QInputDialog.getText(self,"Archive subject","Reason")
            if not ok:return
            self.service().archive(self.pid(),r.subject_id,expected_revision=r.revision,reason=reason)
        else:
            if QMessageBox.question(self,"Restore subject","Restore subject?")!=QMessageBox.Yes:return
            self.service().restore(self.pid(),r.subject_id,expected_revision=r.revision)
        self.reload();self.changed()
    def changed(self):
        self.window.workspace.invalidate_research_snapshot();self.window.research_changed.emit()
    def select(self):
        r=self.selected();ctx=self.window.workspace.capture_context()
        with self.window.db()() as s:
            catalogue=AnnotationSelectionService(s).catalog(ctx.annotation_context)
            token=catalogue.select_subject(r.subject_id)
        self.window.workspace.apply_selection(ctx,token)
        self.window.statusBar().showMessage(f"Selected subject: {r.subject_code}")
    def clear_selection(self):
        self.window.workspace.clear_selection();self.window.research_changed.emit()

def install(window):
    window.subjects=SubjectPanel(window)
    window.add_panel("Subjects","Subjects",window.subjects,Qt.LeftDockWidgetArea)
