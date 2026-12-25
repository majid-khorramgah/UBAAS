import numpy as np
from PySide6.QtCore import QSettings
from src.gui.desktop import MainWindow
from src.gui.workspace import VideoScope

def test_crop_linked_to_draft(qtbot,tmp_path):
    w=MainWindow(settings=QSettings(str(tmp_path/"prefs"),QSettings.IniFormat))
    qtbot.addWidget(w)
    c=w.workspace;c.select_project(1);c.complete_video(c.request_video(2),VideoScope(1,2,100,50,10,5));c.complete_frame(c.request_frame(0),0)
    w.viewer.surface.display(np.zeros((50,100,3),np.uint8))
    w.viewer.surface.set_draft((10,5),(30,15))
    assert w.inspector.crop.width()==20 and w.inspector.crop.height()==10
    assert "20.0" in w.inspector.metrics.text()
    w.viewer.surface.clear_draft()
    assert w.inspector.crop is None
