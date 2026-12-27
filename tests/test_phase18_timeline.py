import cv2,numpy as np
from PySide6.QtCore import QSettings
from src.gui.desktop import MainWindow
from src.database.connection import SessionLocal
from src.services.project_catalogue_service import ProjectCatalogue
from src.services.video_catalogue_service import VideoCatalogue
from src.services.desktop_track_capture import TrackCaptureService
from src.services.ethogram_service import EthogramService
from src.annotation import EthogramDefinition

def test_registered_video_annotation_timeline(qtbot,tmp_path):
    p=ProjectCatalogue(SessionLocal).create("Timeline integration")
    path=tmp_path/"test.avi";writer=cv2.VideoWriter(str(path),cv2.VideoWriter_fourcc(*"MJPG"),10,(64,48))
    assert writer.isOpened()
    for i in range(20):writer.write(np.zeros((48,64,3),np.uint8))
    writer.release()
    record=VideoCatalogue(SessionLocal).import_video(p.id,path)
    w=MainWindow(session_factory=SessionLocal,settings=QSettings(str(tmp_path/"prefs"),QSettings.IniFormat));qtbot.addWidget(w)
    w.select_project(p.id);w.scope_panel.reviewer.setText("tester");w.viewer.open_video(record,cfr_confirmed=True)
    scope=w.workspace.state.scope;tracks=TrackCaptureService(SessionLocal)
    t=tracks.start(scope,0,(1,1,20,20),"T001","tester")
    tracks.keyframe(scope,tracks.list(scope)[0],10,(4,4,25,25),"tester",finish_reason="exited")
    with SessionLocal.begin() as s:EthogramService(s).create(p.id,EthogramDefinition("WALK","Walking","Observed steps","MOVEMENT"))
    w.viewer.seek(2);panel=w.annotations;panel.reload()
    panel.selection.mode_combo.setCurrentIndex(1);panel.selection.track_combo.setCurrentIndex(1)
    panel.selection.apply_button.click()
    panel.editor.category.setCurrentIndex(1);panel.start()
    assert len(panel.drafts)==1
    w.viewer.seek(7);panel.reload()
    panel.selection.mode_combo.setCurrentIndex(1);panel.selection.track_combo.setCurrentIndex(1);panel.selection.apply_button.click()
    panel.stop();panel.editor.reason.setText("Observation");panel.editor.save_button.click()
    assert len(panel.drafts)==0,panel.editor.status.text()
    w.timeline.reload();events=w.timeline.panel.snapshot.events
    assert len(events)==1 and events[0].start==.2 and events[0].end==.7
    w.timeline.panel.select_event(events[0].target.event_id);w.timeline.panel.timestamp.setText("0.3");w.timeline.panel.reason.setText("Correct interval")
    w.timeline.panel.apply.click()
    event=w.timeline.panel.snapshot.events[0]
    assert event.target.expected_revision==2 and event.start==.3
