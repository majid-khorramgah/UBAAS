import pytest
from PySide6.QtCore import QSettings
from src.gui.desktop import MainWindow
from src.services.video_catalogue_service import VideoRecord

def test_scope_and_actor(qtbot,tmp_path):
    w=MainWindow(settings=QSettings(str(tmp_path/"prefs"),QSettings.IniFormat))
    qtbot.addWidget(w)
    w.workspace.select_project(1)
    r=VideoRecord(2,1,"Example.avi","unused",1,10,64,48,1,False,None)
    w.scope_panel.select_media(r)
    assert w.scope_panel.video.text()=="Example.avi"
    with pytest.raises(ValueError):w.scope_panel.actor()
    w.scope_panel.reviewer.setText("researcher_01");w.scope_panel.save()
    assert w.settings.value("reviewer")=="researcher_01"
    w.workspace.select_project(3);w.scope_panel.refresh()
    assert w.scope_panel.media is None
