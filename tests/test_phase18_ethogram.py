from PySide6.QtCore import QSettings
from src.gui.desktop import MainWindow
from src.annotation import EthogramDefinition,EthogramChange
from src.services.project_catalogue_service import ProjectCatalogue
from src.services.batch_annotation_service import EditableEthogramService
from src.database.connection import SessionLocal

def test_desktop_ethogram_version_and_archive(qtbot,tmp_path,monkeypatch):
    from PySide6.QtWidgets import QInputDialog
    monkeypatch.setattr(QInputDialog,"getText",lambda *a,**k:("Observed definition",True))
    p=ProjectCatalogue(SessionLocal).create("Behaviour test")
    w=MainWindow(session_factory=SessionLocal,settings=QSettings(str(tmp_path/"prefs"),QSettings.IniFormat))
    qtbot.addWidget(w);w.select_project(p.id);w.scope_panel.reviewer.setText("tester")
    spec=EthogramDefinition("WALK","Walking","Observed forward steps","MOVEMENT")
    w.ethogram.save(EthogramChange(p.id,spec))
    rows=w.ethogram.panel.rows;assert len(rows)==1
    old=rows[0].category
    archived=EthogramDefinition("WALK","Walking","Observed forward steps","MOVEMENT",is_active=False)
    w.ethogram.save(EthogramChange(p.id,archived,old.category_id,old.definition_version))
    assert not w.ethogram.panel.rows[0].is_active
    assert w.ethogram.panel.rows[0].category.definition_version==2
