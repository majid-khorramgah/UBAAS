"""Database/GUI-facing integration acceptance; run only against isolated PostgreSQL."""
from dataclasses import replace
import pytest
from sqlalchemy import select
from src.annotation import EthogramDefinition
from src.annotation.duration_draft import DurationDraft
from src.annotation.selection import SelectionContext
from src.annotation.event_editing import ManualEventRequest,EventKind
from src.database.connection import SessionLocal
from src.database.models import CaptureDecision,DesktopDurationDraft,ResearchBoundingBox
from src.services.desktop_track_capture import TrackCaptureService
from src.services.duration_draft_service import DurationDraftService
from src.services.ethogram_exchange_service import EthogramExchangeService
from src.services.geometry_review_service import preview_batch,accept_batch
from src.services.manual_event_service import ManualEventService
from src.services.subject_video_service import SubjectVideoService
from src.services.workspace_quality_service import quality_report
from test_phase18_21_1_integration import scope,track

def test_persistent_draft_transaction(scope):
    identity=SubjectVideoService(SessionLocal).create(scope.project_id,scope.video_id,"P01","tester")
    with SessionLocal.begin() as s:
        EthogramExchangeService(s).save(scope.project_id,EthogramDefinition("WALK","Walk","Observed walking","ACTIVITY",event_kind="state"),None,None,"tester","Define")
        svc=ManualEventService(s)
        c=SelectionContext(scope.project_id,scope.video_id,1)
        token=svc.selection.catalog(c).select_subject(identity.subject_id)
        cat=svc.categories(c)[0]
        draft=DurationDraft(token,cat,1,"tester")
        DurationDraftService(s).start(draft)
    with SessionLocal.begin() as s:
        svc=DurationDraftService(s)
        assert svc.list(scope.project_id,scope.video_id,"tester")== (draft,)
        assert not svc.list(scope.project_id,scope.video_id,"other")
    with pytest.raises(RuntimeError):
        with SessionLocal.begin() as s:
            DurationDraftService(s).consume(draft)
            raise RuntimeError("Simulated rollback")
    with SessionLocal.begin() as s:
        svc=ManualEventService(s)
        token=svc.selection.catalog(SelectionContext(scope.project_id,scope.video_id,2)).select_subject(identity.subject_id)
        start,end=draft.finish(token,draft.category,2,"tester")
        DurationDraftService(s).consume(draft)
        evt=svc.save(ManualEventRequest(token,draft.category,EventKind.DURATION,start,end,"tester","Confirm observed duration"))
        assert evt is not None
    with SessionLocal.begin() as s:
        assert not DurationDraftService(s).list(scope.project_id,scope.video_id,"tester")
        with pytest.raises(ValueError):DurationDraftService(s).consume(draft)

def test_rich_definition_parent_and_kind(scope):
    pid=scope.project_id
    root=EthogramDefinition("MOTION","Motion","Motion","ACTIVITY")
    state=EthogramDefinition("WALK","Walk","Observed walk","ACTIVITY",parent_code="MOTION",event_kind="state",
        shortcut="W",alternate_shortcuts=["K"],custom_fields={"method":{"type":"text","value":"Observed"}})
    with SessionLocal.begin() as s:
        svc=EthogramExchangeService(s)
        assert svc.import_selected(pid,(state,root),{},policy="reject",actor="tester",reason="Import")== (2,0)
        versions=svc.versions(pid)
        r,v=versions[root.code]
        with pytest.raises(ValueError,match="cycle"):
            svc.save(pid,replace(root,parent_code="WALK"),r,v,"tester","Invalid hierarchy")
        with pytest.raises(ValueError,match="Shortcut"):
            svc.save(pid,EthogramDefinition("RUN","Run","Run","ACTIVITY",shortcut="K"),None,None,"tester","Conflict")

def test_geometry_batch_accept(scope):
    tid=track(scope)
    batch=preview_batch(SessionLocal,scope,tid,101,103,None,"linear")
    assert len(batch.proposals)==3 and not batch.blocked
    boxes=accept_batch(SessionLocal,batch,[101,103],with_point=True,confirmed=True,actor="tester",reason="Reviewed selected frames")
    assert {b.frame_number for b in boxes}=={101,103}
    with pytest.raises(ValueError):
        accept_batch(SessionLocal,batch,[101,102],with_point=False,confirmed=True,actor="tester",reason="Stale preview")
    with SessionLocal() as s:
        assert s.scalar(select(ResearchBoundingBox.id).where(ResearchBoundingBox.track_id==tid,ResearchBoundingBox.frame_number==102)) is None

def test_reopen_capture_audit(scope):
    svc=TrackCaptureService(SessionLocal)
    t=svc.start(scope,0,(1,1,20,20),"T","tester")
    svc.keyframe(scope,svc.list(scope)[0],10,(2,2,21,21),"tester",finish_reason="manual_stop")
    ended=svc.list(scope)[0];assert not ended.open
    svc.reopen(scope,ended,actor="tester",reason="Continue same observed track",confirmed=True)
    reopened=svc.list(scope)[0];assert reopened.open and reopened.capture_revision==ended.capture_revision+1
    with pytest.raises(ValueError):svc.reopen(scope,ended,actor="tester",reason="Stale",confirmed=True)
    with SessionLocal() as s:
        decisions=list(s.scalars(select(CaptureDecision).where(CaptureDecision.track_id==t.track_id).order_by(CaptureDecision.capture_revision)))
        assert [x.operation for x in decisions]==["end","reopen"]

def test_quality_read_only(scope):
    tid=track(scope)
    report=quality_report(SessionLocal,scope.project_id,scope.video_id)
    assert "Active tracks: 1" in report.summary
    assert any(f[1]=="track" and f[2]==tid for f in report.findings)
