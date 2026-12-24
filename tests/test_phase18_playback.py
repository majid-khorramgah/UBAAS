import cv2,numpy as np,pytest
from PySide6.QtCore import QSettings
from src.gui.desktop import MainWindow
from src.services.project_catalogue_service import ProjectCatalogue
from src.services.video_catalogue_service import VideoCatalogue
from src.database.connection import SessionLocal

def test_registered_video_playback(qtbot,tmp_path):
    p=ProjectCatalogue(SessionLocal).create("Playback test")
    path=tmp_path/"test.avi"
    writer=cv2.VideoWriter(str(path),cv2.VideoWriter_fourcc(*"MJPG"),10,(64,48))
    assert writer.isOpened()
    for i in range(10):writer.write(np.full((48,64,3),i*20,np.uint8))
    writer.release()
    record=VideoCatalogue(SessionLocal).import_video(p.id,path)
    w=MainWindow(session_factory=SessionLocal,settings=QSettings(str(tmp_path/"prefs"),QSettings.IniFormat))
    qtbot.addWidget(w);w.select_project(p.id)
    with pytest.raises(ValueError):w.viewer.open_video(record)
    w.viewer.open_video(record,cfr_confirmed=True)
    assert w.workspace.state.frame_ready
    assert w.workspace.state.frame_index==0
    w.viewer.seek(7);assert w.workspace.state.frame_index==7
    assert w.viewer.surface.original.width()==64
    w.viewer.step(1);assert w.workspace.state.frame_index==8
    w.select_project(None);assert not w.viewer.engine.is_opened
    assert not w.workspace.state.frame_ready
