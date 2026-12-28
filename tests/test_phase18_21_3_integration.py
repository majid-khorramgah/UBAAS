"""Dedicated migrated PostgreSQL + Qt acceptance."""
from dataclasses import replace
import pytest
from sqlalchemy import select
from src.annotation import EthogramDefinition,EventKind,ManualEventRequest,TimelineOperation
from src.annotation.selection import SelectionContext
from src.annotation.timeline_batch import preview_batch
from src.annotation.recovery_batch import RecoveryCommand
from src.database.connection import SessionLocal
from src.database.models import ResearchBoundingBox
from src.services.desktop_track_capture import TrackCaptureService
from src.services.subject_workspace_service import SubjectWorkspaceService
from src.services.subject_video_service import SubjectVideoService
from src.services.ethogram_exchange_service import EthogramExchangeService
from src.services.manual_event_service import ManualEventService
from src.services.timeline_service import TimelineService
from src.services.bounding_box_service import BoundingBoxService
from src.services.workspace_recovery_service import WorkspaceRecoveryService
from src.services.track_service import TrackService
from test_phase18_21_1_integration import scope,track

def test_observed_boundary_extension(scope):
    svc=TrackCaptureService(SessionLocal)
    t=svc.start(scope,50,(1,1,20,20),"T","tester");r=svc.list(scope)[0]
    svc.extend_boundary(scope,r,0,(2,2,21,21),actor="tester",reason="Observed earlier",confirmed=True)
    updated=svc.list(scope)[0];assert updated.first_frame==0 and updated.track.start_time==0
    with pytest.raises(Exception):svc.extend_boundary(scope,r,60,(3,3,22,22),actor="tester",reason="Stale",confirmed=True)
    svc.extend_boundary(scope,updated,100,(3,3,22,22),actor="tester",reason="Observed later",confirmed=True)
    result=svc.list(scope)[0];assert result.last_observed_frame==100 and result.track.end_time==10
    with SessionLocal() as s:assert set(s.scalars(select(ResearchBoundingBox.frame_number).where(ResearchBoundingBox.track_id==t.track_id)))=={0,50,100}

def test_identity_split_merge_attributes(scope):
    pid,vid=scope.project_id,scope.video_id
    subj=SubjectVideoService(SessionLocal).create(pid,vid,"A","tester")
    t=TrackCaptureService(SessionLocal).start(scope,1,(1,1,20,20),"T","tester",subject_id=subj.subject_id)
    svc=SubjectWorkspaceService(SessionLocal)
    rev=svc.set_attributes(pid,subj.subject_id,subj.revision,{"cohort":"A"},confirmed=True,actor="tester",reason="Define")
    assert svc.attributes(pid,subj.subject_id)=={"cohort":"A"}
    with pytest.raises(Exception):svc.set_attributes(pid,subj.subject_id,subj.revision,{},confirmed=True,actor="tester",reason="Stale")
    dest=svc.reorganize(pid,subj.subject_id,rev,[(t.track_id,t.revision)],new_code="B",confirmed=True,actor="tester",reason="Separate identity")
    t2=TrackService(SessionLocal).get(pid,vid,t.track_id);assert t2.subject_id==dest and t2.revision>t.revision
    from src.services.subject_service import SubjectService
    service=SubjectService(SessionLocal);source=service.get(pid,subj.subject_id);target=service.get(pid,dest)
    svc.reorganize(pid,dest,target.revision,[(t2.track_id,t2.revision)],target_id=source.subject_id,target_rev=source.revision,confirmed=True,actor="tester",reason="Verified")
    assert TrackService(SessionLocal).get(pid,vid,t.track_id).subject_id==source.subject_id
    assert not service.get(pid,dest).is_active;assert len(svc.history(pid,source.subject_id))==3

def test_batch_timeline_atomic(scope):
    pid,vid=scope.project_id,scope.video_id
    identity=SubjectVideoService(SessionLocal).create(pid,vid,"A","tester")
    with SessionLocal.begin() as s:
        EthogramExchangeService(s).save(pid,EthogramDefinition("WALK","Walk","Observed walk","ACTIVITY",event_kind="state"),None,None,"tester","Define")
        svc=ManualEventService(s);cat=svc.categories(SelectionContext(pid,vid,1))[0]
        for a,b in ((1,2),(4,5)):
            token=svc.selection.catalog(SelectionContext(pid,vid,a)).select_subject(identity.subject_id)
            svc.save(ManualEventRequest(token,cat,EventKind.DURATION,a,b,"tester","Observed"))
    with SessionLocal.begin() as s:
        service=TimelineService(s);before=service.snapshot(pid,vid)
        edits=tuple(x.edit for x in preview_batch(before,[e.target.event_id for e in before.events],TimelineOperation.MOVE,1,{},actor="tester",reason="Adjust"))
        stale=replace(edits[1],target=replace(edits[1].target,expected_revision=edits[1].target.expected_revision+1))
        with pytest.raises(Exception):service.apply_many((edits[0],stale))
        assert service.snapshot(pid,vid)==before
        with pytest.raises(Exception):service.apply_many((edits[0],replace(edits[1],timestamp=31)))
        assert service.snapshot(pid,vid)==before
        assert len(service.apply_many(edits))==2
        assert sorted((e.start,e.end) for e in service.snapshot(pid,vid).events)==[(2,3),(5,6)]

def test_recovery_batch_rolls_back(scope):
    pid,vid=scope.project_id,scope.video_id;tid=track(scope);svc=BoundingBoxService(SessionLocal)
    box=svc.list_boxes(pid,vid,tid,after_frame=99,limit=1)[0]
    svc.change(pid,vid,tid,box.box_id,operation="correct",expected_revision=box.revision,coordinates=(12,12,31,31),confirmed=True,reviewer_id="tester",reason="Correct")
    now=svc.list_boxes(pid,vid,tid,after_frame=99,limit=1)[0];recovery=WorkspaceRecoveryService(SessionLocal)
    bad=RecoveryCommand("box","undo",box.box_id+999999,1,track_id=tid);good=RecoveryCommand("box","undo",now.box_id,now.revision,track_id=tid)
    with pytest.raises(Exception):recovery.apply(pid,vid,(good,bad),confirmed=True,actor="tester",reason="Batch")
    assert svc.list_boxes(pid,vid,tid,after_frame=99,limit=1)[0].revision==now.revision
    recovery.apply(pid,vid,(good,),confirmed=True,actor="tester",reason="Undo")
    assert svc.list_boxes(pid,vid,tid,after_frame=99,limit=1)[0].coordinates==box.coordinates

def test_lane_lock_and_hidden_rows(qtbot):
    from dataclasses import asdict
    from src.annotation.lane_preferences import LanePreference
    from src.gui.timeline_editor import TimelineEditorPanel
    from scripts.demo_timeline_editor import synthetic_timeline
    panel=TimelineEditorPanel();qtbot.addWidget(panel);panel.set_snapshot(synthetic_timeline())
    original=panel._rows();assert original;key=panel._row_key(original[0])
    panel.set_lane_preferences([asdict(LanePreference(key,hidden=True))]);assert key not in [panel._row_key(r) for r in panel._rows()]
    panel.set_lane_preferences([asdict(LanePreference(key,locked=True))]);assert all(r.locked for r in panel._rows() if panel._row_key(r)==key)
