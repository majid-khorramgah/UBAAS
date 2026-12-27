from PySide6.QtCore import QSettings
from src.gui.desktop import MainWindow
from src.database.connection import SessionLocal
from src.services.desktop_track_capture import TrackCaptureService
from src.services.subject_service import SubjectService
from src.services.ethogram_service import EthogramService
from src.services.manual_event_service import ManualEventService
from src.services.manual_review_service import ReviewRequest,ReviewDecision
from src.annotation import SelectionContext,EthogramDefinition,EventKind,ManualEventRequest
from test_phase18_capture import scope

def test_desktop_review_reject_and_reopen(qtbot,tmp_path,scope):
    subject=SubjectService(SessionLocal).create(scope.project_id,"PERSON")
    svc=TrackCaptureService(SessionLocal)
    t=svc.start(scope,0,(1,1,20,20),"T001","tester",subject.subject_id)
    svc.keyframe(scope,svc.list(scope)[0],20,(6,6,25,25),"tester",finish_reason="exited")
    c=SelectionContext(scope.project_id,scope.video_id,1)
    with SessionLocal.begin() as s:
        EthogramService(s).create(scope.project_id,EthogramDefinition("WALK","Walking","Observed steps","MOVEMENT"))
        service=ManualEventService(s)
        token=service.selection.catalog(c).select_track(t.track_id)
        service.save(ManualEventRequest(token,service.categories(c)[0],EventKind.DURATION,.2,1.2,"tester","observe"))
    w=MainWindow(session_factory=SessionLocal,settings=QSettings(str(tmp_path/"prefs"),QSettings.IniFormat));qtbot.addWidget(w)
    w.select_project(scope.project_id);w.scope_panel.reviewer.setText("tester")
    ticket=w.workspace.request_video(scope.video_id);w.workspace.complete_video(ticket,scope)
    w.review.reload();e=w.review.panel.events[0]
    w.review.panel.picker.setCurrentIndex(1)
    assert w.review.history.target==e.target
    w.review.decide(ReviewRequest(e.target,ReviewDecision.REJECT,"tester","not clear",True))
    e=w.review.panel.events[0];assert e.status.value=="rejected"
    w.review.decide(ReviewRequest(e.target,ReviewDecision.REOPEN,"tester","review again",True))
    assert w.review.panel.events[0].status.value=="pending"
