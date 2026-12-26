from src.database.connection import SessionLocal
from src.services.desktop_track_capture import TrackCaptureService
from src.services.subject_service import SubjectService
from src.services.ethogram_service import EthogramService
from src.services.manual_event_service import ManualEventService
from src.annotation import SelectionContext,EthogramDefinition,EventKind,ManualEventRequest
from src.gui.features.annotations import DurationDraft
from test_phase18_capture import scope

def test_independent_overlapping_drafts_and_persistence(scope):
    subject=SubjectService(SessionLocal).create(scope.project_id,"PERSON")
    svc=TrackCaptureService(SessionLocal)
    t=svc.start(scope,0,(1,1,20,20),"T001","tester",subject.subject_id)
    svc.keyframe(scope,svc.list(scope)[0],20,(6,6,25,25),"tester",finish_reason="exited")
    with SessionLocal.begin() as s:
        for code,dim in (("WALK","MOVEMENT"),("PHONE","ACTIVITY")):
            EthogramService(s).create(scope.project_id,EthogramDefinition(code,code,"Observed behaviour",dim))
    c1=SelectionContext(scope.project_id,scope.video_id,0.2);c2=SelectionContext(scope.project_id,scope.video_id,1.2)
    with SessionLocal.begin() as s:
        service=ManualEventService(s);cats=service.categories(c1)
        start=service.selection.catalog(c1).select_track(t.track_id)
        end=service.selection.catalog(c2).select_track(t.track_id)
        drafts=[DurationDraft(start,c,c1.timestamp,"tester") for c in cats]
        assert drafts[0].key!=drafts[1].key
        for d in drafts:
            lo,hi=d.finish(end,d.category,c2.timestamp,"tester")
            service.save(ManualEventRequest(end,d.category,EventKind.DURATION,lo,hi,"tester","observe"))
    with SessionLocal() as s:
        events=ManualEventService(s).events(scope.project_id,scope.video_id)
        assert len(events)==2
        assert {e.after["validation_status"] for e in events}=={"pending"}
        assert all(e.after["start_time"]==.2 and e.after["end_time"]==1.2 for e in events)

def test_duration_draft_qt_storage(qtbot):
    from PySide6.QtWidgets import QComboBox
    box=QComboBox();qtbot.addWidget(box)
    key=(1,2,("track",3,4,()),5)
    box.addItem("Draft",key)
    assert box.currentData()==key
