from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QWidget,QVBoxLayout,QHBoxLayout,QListWidget,QListWidgetItem,
    QLineEdit,QPushButton,QCheckBox,QDialog,QFormLayout,QDialogButtonBox,QMessageBox)
from src.services.project_catalogue_service import ProjectCatalogue

class ProjectDialog(QDialog):
    def __init__(self,parent,record=None):
        super().__init__(parent)
        self.setWindowTitle("Edit project" if record else "New research project")
        layout=QFormLayout(self); self.fields={}
        for key,label in (("name","Name"),("description","Description"),("city","City"),("country","Country")):
            field=QLineEdit(getattr(record,key) or "" if record else "")
            self.fields[key]=field; layout.addRow(label,field)
        buttons=QDialogButtonBox(QDialogButtonBox.Ok|QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept); buttons.rejected.connect(self.reject); layout.addRow(buttons)
    def values(self):
        return {key:field.text() for key,field in self.fields.items()}

class ProjectPanel(QWidget):
    project_selected=Signal(object)
    def __init__(self,window):
        super().__init__(); self.window=window; self.records={}
        layout=QVBoxLayout(self)
        self.search=QLineEdit(placeholderText="Find project…"); layout.addWidget(self.search)
        self.archived=QCheckBox("Include archived"); layout.addWidget(self.archived)
        self.projects=QListWidget(); layout.addWidget(self.projects)
        self.search.textChanged.connect(self.render)
        self.projects.itemDoubleClicked.connect(lambda _:window.guarded(self.open_project))
        self.archived.toggled.connect(lambda _:window.guarded(self.reload))
        for commands in ((("Refresh",self.reload),("New",self.create),("Open",self.open_project)),
                         (("Edit",self.edit),("Archive / Restore",self.toggle_archive),("Delete empty archived",self.delete_empty))):
            row=QHBoxLayout(); layout.addLayout(row)
            for label,handler in commands:
                button=QPushButton(label); row.addWidget(button)
                button.clicked.connect(lambda _,f=handler:window.guarded(f))
    def service(self): return ProjectCatalogue(self.window.db())
    def reload(self):
        self.records={r.id:r for r in self.service().list(include_archived=self.archived.isChecked())}
        self.render()
    def render(self):
        current=self.projects.currentItem()
        chosen=current.data(Qt.UserRole) if current else None
        self.projects.clear()
        for r in self.records.values():
            if self.search.text().casefold() not in r.name.casefold(): continue
            item=QListWidgetItem(r.name+(" [Archived]" if r.archived else ""))
            item.setData(Qt.UserRole,r.id); self.projects.addItem(item)
            if chosen==r.id:self.projects.setCurrentItem(item)
    def selected(self):
        item=self.projects.currentItem()
        if not item:raise ValueError("Choose a project")
        return self.records[item.data(Qt.UserRole)]
    def open_project(self):
        record=self.selected()
        current=next((x for x in self.service().list() if x.id==record.id),None)
        if current is None: raise ValueError("Project archived or missing")
        self.window.select_project(current.id)
        self.window.statusBar().showMessage(f"Project: {current.name}")
        self.project_selected.emit(current)
    def create(self):
        dialog=ProjectDialog(self)
        if dialog.exec(): self.service().create(**dialog.values()); self.reload()
    def edit(self):
        current=self.selected(); dialog=ProjectDialog(self,current)
        if dialog.exec(): self.service().update(current,**dialog.values()); self.reload()
    def delete_empty(self):
        from src.gui.features.catalogue_deletion import delete_empty
        r=self.selected()
        if delete_empty(self.window,"project",r.id,r.id):self.reload()
    def toggle_archive(self):
        current=self.selected()
        if QMessageBox.question(self,"Change project state","Restore this project?" if current.archived else "Archive this project and keep all data?")!=QMessageBox.Yes:return
        self.service().update(current,archive=not current.archived)
        if self.window.workspace.state.project_id==current.id:self.window.select_project(None)
        self.reload()

def install(window):
    panel=ProjectPanel(window)
    window.projects=panel
    window.add_panel("Projects","Projects",panel,Qt.LeftDockWidgetArea)
    window.add_action(window.file_menu,"New project",panel.create,"Ctrl+N")
    window.add_action(window.file_menu,"Refresh projects",panel.reload,"Ctrl+R")
