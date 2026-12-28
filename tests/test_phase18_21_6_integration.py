"""Run on the dedicated migrated PostgreSQL database and pytest-qt."""
from dataclasses import replace
import pytest
from PySide6.QtCore import Qt, QPoint
from src.annotation import SelectionContext, ManualEventRequest, EventKind
from src.annotation.timeline import TimelineOperation as Op, TimelineSegmentPolicy
from src.annotation.timeline_drafts import DraftLedger, FinalIntervalEdit
from src.database.connection import SessionLocal
from src.services.timeline_service import TimelineService
from src.services.manual_event_service import ManualEventService
from src.services.ethogram_exchange_service import EthogramExchangeService
from src.services.subject_video_service import SubjectVideoService
from test_phase18_21_1_integration import scope
from test_phase18_21_5_integration import spec


def seeded(scope):
    pid,vid=scope.project_id,scope.video_id
    subject=SubjectVideoService(SessionLocal).create(pid,vid,"S","tester")
    with SessionLocal.begin() as s:
        for code in ("WALK","PHONE","TALK"):
            EthogramExchangeService(s).save(pid,spec(code,event_kind="state"),None,None,"tester","Define")
        svc=ManualEventService(s)
        ctx=SelectionContext(pid,vid,1);token=svc.selection.catalog(ctx,video_only=True).select_subject(subject.subject_id)
        for cat,(start,end) in zip(svc.categories(ctx),((1,3),(5,7),(9,11))):
            svc.save(ManualEventRequest(token,cat,EventKind.DURATION,start,end,"tester","Observed"))
        return TimelineService(s).snapshot(pid,vid)


def test_atomic_absolute_intervals_one_revision_each(scope):
    snap=seeded(scope);first,second,third=snap.events
    ledger=DraftLedger()
    for e in snap.events:
        ledger.stage(e,e.start+.1,e.end+.3,snap.duration)
        ledger.gesture(e,Op.MOVE,e.start+.2,snap.duration)
    requests=ledger.requests(snap,[e.target.event_id for e in snap.events],"tester","Reviewed final intervals",TimelineSegmentPolicy.KEEP,False,{})
    # Invalid later request must roll back earlier writes.
    invalid=replace(requests[-1],final_end=snap.duration+1)
    with SessionLocal.begin() as s:
        svc=TimelineService(s)
        with pytest.raises(ValueError):svc.apply_many((*requests[:-1],invalid))
        assert svc.snapshot(scope.project_id,scope.video_id)==snap
        svc.apply_many(requests)
        after=svc.snapshot(scope.project_id,scope.video_id)
        for e,r in zip(after.events,requests):
            assert (e.start,e.end)==pytest.approx((r.final_start,r.final_end))
            assert e.target.expected_revision==r.target.expected_revision+1
            assert e.status.value=="pending"
        with pytest.raises(Exception):svc.apply_many(requests)
        assert svc.snapshot(scope.project_id,scope.video_id)==after


def test_qt_three_consecutive_mouse_operations(qtbot):
    from src.gui.timeline_editor import TimelineEditorPanel
    from src.annotation.timeline import TimelineEvent, TimelineSnapshot
    from src.annotation.domain import ValidationStatus
    from src.annotation.event_editing import EventEditTarget
    e=TimelineEvent(EventEditTarget(1,2,1,1),10,20,"WALK",ValidationStatus.PENDING,track_id=3)
    p=TimelineEditorPanel();qtbot.addWidget(p);p.resize(1100,800)
    p.set_snapshot(TimelineSnapshot(1,2,40,(e,)));p.set_coverage({3:(0,40)},10);p.show();qtbot.wait(40)
    c=p.canvas
    def drag(edge,delta):
        c.repaint();rect,current=next((r,v) for r,v in c.hits if v.target.event_id==1)
        x=c.x_at(current.start)+2 if edge=="start" else c.x_at(current.end)-2 if edge=="end" else rect.center().x()
        y=round(rect.center().y());dx=round(c.x_at(delta)-c.x_at(0))
        qtbot.mousePress(c,Qt.LeftButton,pos=QPoint(round(x),y))
        qtbot.mouseMove(c,QPoint(round(x)+dx,y));qtbot.mouseRelease(c,Qt.LeftButton,pos=QPoint(round(x)+dx,y))
    drag("start",2);drag("end",5);drag("body",3)
    d=p.drafts.items[1]
    assert (d.start,d.end)==pytest.approx((15,28),abs=.15)
    p.actor.setText("tester");p.reason.setText("Observed")
    req=p.request();assert isinstance(req,FinalIntervalEdit)
    assert (req.final_start,req.final_end)==pytest.approx((15,28),abs=.15)
    p._undo_redo(False);assert p.drafts.items[1].start==pytest.approx(12,abs=.15)
    p._undo_redo(True);assert p.drafts.items[1].start==pytest.approx(15,abs=.15)


def test_numeric_draft_selection_refresh_and_explicit_form_handoff(qtbot):
    from src.gui.timeline_editor import TimelineEditorPanel
    from src.annotation.timeline import TimelineEvent, TimelineSnapshot
    from src.annotation.domain import ValidationStatus
    from src.annotation.event_editing import EventEditTarget
    a=TimelineEvent(EventEditTarget(1,2,1,1),10,20,"WALK",ValidationStatus.PENDING,track_id=3)
    b=replace(a,target=EventEditTarget(1,2,2,1),start=30,end=40,code="PHONE")
    snap=TimelineSnapshot(1,2,100,(a,b))
    p=TimelineEditorPanel();qtbot.addWidget(p);p.set_snapshot(snap)
    p.select_event(1,seek=False);p.operation.setCurrentIndex(p.operation.findData(Op.RESIZE_START.value));p.timestamp.setText("12")
    p.operation.setCurrentIndex(p.operation.findData(Op.RESIZE_END.value));p.timestamp.setText("25")
    p.operation.setCurrentIndex(p.operation.findData(Op.MOVE.value));p.timestamp.setText("15")
    p.select_event(2,seek=False);p.stage_interval(b.target,31,43)
    p.set_snapshot(snap,preserve_view=True)
    assert {i:(d.start,d.end) for i,d in p.drafts.items.items()}=={1:(15,28),2:(31,43)}
    p.set_snapshot(None);p.set_snapshot(snap,preserve_view=True)
    assert set(p.drafts.items)=={1,2}
    p.actor.setText("tester");p.reason.setText("Verified")
    assert len(p._requests(True))==2


def test_video_description_revision_and_metadata(scope):
    from src.services.video_catalogue_service import VideoCatalogue
    from src.database.models import Video
    svc=VideoCatalogue(SessionLocal)
    old=svc.get(scope.project_id,scope.video_id)
    changed=svc.update(old,description="Reviewed field footage")
    assert changed.description=="Reviewed field footage"
    assert changed.path==old.path and changed.revision==old.revision+1
    assert svc.get(scope.project_id,scope.video_id)==changed
    with pytest.raises(ValueError):svc.update(old,description="stale")
    assert svc.update(changed,description="").description is None

def test_point_only_does_not_create_box(scope):
    from test_phase18_21_1_integration import track
    from src.services.geometry_review_service import propose,accept_point_only
    from src.services.bounding_box_service import BoundingBoxService
    from src.services.trajectory_point_edit_service import TrajectoryPointEditService
    tid=track(scope);proposal=propose(SessionLocal,scope,tid,200,None)
    key=scope.project_id,scope.video_id,tid
    accept_point_only(SessionLocal,proposal,(22,30),actor="tester",reason="Verified independently",confirmed=True)
    assert all(b.frame_number!=200 for b in BoundingBoxService(SessionLocal).list_boxes(*key))
    snap=TrajectoryPointEditService(SessionLocal).read(*key)
    assert len(snap.points)==1 and snap.points[0].data.source=="manual"
    with pytest.raises(ValueError):accept_point_only(SessionLocal,proposal,(23,30),actor="tester",reason="No overwrite",confirmed=True)


def test_bulk_unused_ethogram_delete(scope):
    pid=scope.project_id
    with SessionLocal.begin() as s:
        svc=EthogramExchangeService(s)
        a=svc.save(pid,spec("A",is_active=False),None,None,"tester","Define")
        b=svc.save(pid,spec("B",is_active=False),None,None,"tester","Define")
        previews=[svc.deletion_preview(pid,r.id) for r in (a,b)]
        with pytest.raises(ValueError):svc.delete_many_unreferenced(pid,previews,actor="tester",reason="Unused",confirmation="DELETE 1 DEFINITIONS")
        assert svc.versions(pid).keys()=={"A","B"}
        assert svc.delete_many_unreferenced(pid,previews,actor="tester",reason="Unused",confirmation="DELETE 2 DEFINITIONS")==2
        assert not svc.versions(pid)


def test_duplicate_media_and_appearance_fake(tmp_path):
    import numpy as np
    from test_phase18_media import tiny_video
    from src.services.project_catalogue_service import ProjectCatalogue
    from src.services.video_catalogue_service import VideoCatalogue
    from src.services.desktop_track_capture import TrackCaptureService
    from src.services.appearance_review_service import compare_observed_boxes
    from src.reid.interfaces import ReIDExtractor
    from src.reid.models import ModelIdentity
    from src.gui.workspace import VideoScope
    pid=ProjectCatalogue(SessionLocal).create("Review media").id
    path=tiny_video(tmp_path/"review.avi")
    service=VideoCatalogue(SessionLocal)
    record=service.import_video(pid,path)
    with pytest.raises(ValueError,match="Identical media"):service.import_video(pid,path)
    assert len(service.list(pid))==1
    scope=VideoScope(pid,record.id,64,48,10,5)
    capture=TrackCaptureService(SessionLocal)
    a=capture.start(scope,0,(1,1,24,44),"A","tester")
    b=capture.start(scope,3,(2,2,25,45),"B","tester")
    class Fake(ReIDExtractor):
        def __init__(self,config):super().__init__(ModelIdentity("fake","1","synthetic",2))
        def _extract(self,crop):return np.array([1.,2.])
    evidence=compare_observed_boxes(SessionLocal,scope,(a.track_id,0),(b.track_id,3),None,extractor_factory=Fake)
    assert evidence.cosine==pytest.approx(1)
    assert evidence.media_sha256==record.content_sha256
    assert [r.track.subject_id for r in capture.list(scope)]==[None,None]
