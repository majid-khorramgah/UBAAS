import uuid,pytest
from PySide6.QtCore import QSettings
from src.database.connection import SessionLocal
from src.services.project_catalogue_service import ProjectCatalogue
from src.gui.desktop import MainWindow

def test_project_lifecycle():
    svc=ProjectCatalogue(SessionLocal)
    r=svc.create("Research "+uuid.uuid4().hex)
    changed=svc.update(r,name="Edited")
    assert changed.revision==r.revision+1
    with pytest.raises(ValueError):svc.update(r,archive=True)
    archived=svc.update(changed,archive=True)
    assert archived.archived
    assert archived.id not in {x.id for x in svc.list()}
    assert svc.update(archived,archive=False).archived is False

def test_reject_blank():
    with pytest.raises(ValueError):ProjectCatalogue(SessionLocal).create(" ")

def test_gui_open_project(qtbot,tmp_path):
    svc=ProjectCatalogue(SessionLocal)
    r=svc.create("Qt research "+uuid.uuid4().hex)
    w=MainWindow(session_factory=SessionLocal,settings=QSettings(str(tmp_path/"prefs"),QSettings.IniFormat))
    qtbot.addWidget(w); w.projects.reload()
    for i in range(w.projects.projects.count()):
        if w.projects.projects.item(i).text()==r.name:w.projects.projects.setCurrentRow(i)
    w.projects.open_project()
    assert w.workspace.state.project_id==r.id
