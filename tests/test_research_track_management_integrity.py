"""Phase 10.8 acceptance and corruption detection with isolated PostgreSQL data."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import FrozenInstanceError
from threading import Barrier
import json

import pytest
from sqlalchemy import delete, select, update

from src.database.connection import SessionLocal
from src.database.models import Track, Video, BehaviouralEvent, ResearchBoundingBox, BoundingBoxRevision
from src.database.models import (TrackAssignmentDecision, ResearchTrackState, TrackEditOperation,
                                 TrackEditEventMove, TrackAssignmentRevision)
from src.database.track_state_models import TrackStateRevision
from src.database.track_revision_models import TrackLifecycleRevision, TrackTopologyRevision
from src.database.repositories import TrackRepository, SubjectRepository, BehaviouralEventRepository
from src.services import (TrackIntegrityService, TrackService, TrackEditService, TrackStateService,
    BoundingBoxService, UnifiedRevisionService, TrackStateError, TrackRevisionConflict,
    TrackEditConflict, TrackAssignmentConflict, EntityNotFoundError, ValidationError)
from test_track_subject_assignment import case, svc, make, key, approval, assign, detach, event, event_data
from test_track_split_merge import split, merge
from test_unified_revision_service import mixed, unified, scope, topology_apply, fresh, approve, apply
from test_reid_persistence import source, create as create_batch, candidate, review


@pytest.fixture
def audit():
    return TrackIntegrityService(SessionLocal)


def inspect(audit,case):
    return audit.inspect(case["pid"],case["vid"])


def snapshot_table(session, model, where):
    table=model.__table__
    return tuple(dict(r) for r in session.execute(select(table).where(where).order_by(*table.primary_key.columns)).mappings())


def test_complete_workflow_integrity(audit,unified,mixed):
    t,other,result,box,state=mixed
    before=unified.history(*scope(t))
    report=audit.inspect(*scope(t))
    assert report.passed,report.findings
    assert (report.tracks,report.linked_events,report.boxes,report.state_decisions,
            report.assignment_decisions,report.lifecycle_rows,report.topology_operations)==(4,1,1,1,1,5,1)
    assert report.findings==()
    assert json.loads(json.dumps(report.to_dict()))["passed"]
    assert audit.inspect(*scope(t))==report
    assert unified.history(*scope(t))==before
    with pytest.raises(FrozenInstanceError):
        report.tracks=0


def test_empty_scope_and_bad_scope(audit,case):
    report=inspect(audit,case)
    assert report.passed and report.tracks==0
    with pytest.raises(EntityNotFoundError):
        audit.inspect(case["qid"],case["vid"])
    with pytest.raises(ValidationError):
        audit.inspect(True,case["vid"])


def test_legacy_with_unknown_duration_is_warning(audit,case):
    with SessionLocal.begin() as s:
        s.execute(update(Video).where(Video.id==case["vid"]).values(duration=None))
        TrackRepository(s).create(case["vid"],"LEGACY",0,10)
    r=inspect(audit,case)
    assert r.passed and [f.code for f in r.findings]==["unknown_duration"]
    assert r.findings[0].severity=="warning"


def test_detachment_archival_and_later_edits_are_valid(audit,svc,unified,case):
    t=assign(svc,make(svc,case),case["a"])
    eid=event(case,t,case["a"],"approved")
    before=event_data(eid)
    d=detach(svc,t)
    a=svc.archive(*key(d),expected_revision=d.revision,reason="retain evidence")
    assert inspect(audit,case).passed
    assert event_data(eid)==before
    restored=svc.restore(*key(a),expected_revision=a.revision)
    svc.update(*key(restored),expected_revision=restored.revision,track_code="NEW")
    assert inspect(audit,case).passed


def test_topology_history_remains_valid_after_later_manual_changes(audit,svc,unified,case):
    t=make(svc,case)
    eid=event(case,t)
    result=split(TrackEditService(SessionLocal),t)
    topology_apply(unified,svc,result)
    t=fresh(svc,t)
    r2=split(TrackEditService(SessionLocal),t,left_code="L2",right_code="R2")
    with pytest.raises(TrackEditConflict):
        topology_apply(unified,svc,result,"redo")
    # Later deletion of the linked annotation is allowed by its own API and
    # invalidates reversibility, not the original historical move record.
    with SessionLocal.begin() as s:
        BehaviouralEventRepository(s).delete(eid)
    r=inspect(audit,case)
    assert r.passed,r.findings
    assert r.topology_operations==2


@pytest.mark.parametrize("kind,code",[
    ("track_subject","track_subject_scope"),("track_interval","track_interval"),
    ("event_subject","event_subject_scope"),("event_interval","event_interval"),
    ("event_scope","event_scope"),("foreign_event","foreign_event_link"),
    ("assignment_live","assignment_history"),("assignment_subject_history","assignment_subject_scope"),
    ("box_geometry","box_geometry"),("box_history","box_history"),
    ("state_interval","state_interval"),("state_history","state_history"),
    ("future_state","future_revision"),("duplicate_revision","duplicate_track_revision"),
    ("lifecycle_json","lifecycle_history"),("topology_json","topology_history"),
    ("topology_moves","topology_history"),("topology_suspended","topology_history"),
])
def test_detects_corruption_without_modifying_database(audit,svc,case,kind,code):
    with SessionLocal.begin() as s:
        s.execute(update(Video).where(Video.id==case["vid"]).values(fps=25,width=100,height=100))
    t=assign(svc,make(svc,case),case["a"])
    e=event(case,t,case["a"])
    state=TrackStateService(SessionLocal).record(*key(t),dimension="visibility",state="lost",
        start_time=2,end_time=4,**approval(fresh(svc,t)))
    box=BoundingBoxService(SessionLocal).create(*key(t),frame_number=50,coordinates=(1,2,10,20),**approve())
    other=make(svc,case,"TOPO")
    r=split(TrackEditService(SessionLocal),other)
    topology_apply(UnifiedRevisionService(SessionLocal),svc,r)
    t=fresh(svc,t)
    with SessionLocal.begin() as s:
        if kind=="track_subject":
            s.execute(update(Track).where(Track.id==t.track_id).values(subject_id=case["c"]))
        elif kind=="track_interval":
            s.execute(update(Track).where(Track.id==t.track_id).values(end_time=1000))
        elif kind=="event_subject":
            s.execute(update(BehaviouralEvent).where(BehaviouralEvent.id==e).values(subject_id=case["b"]))
        elif kind=="event_interval":
            s.execute(update(BehaviouralEvent).where(BehaviouralEvent.id==e).values(end_time=20))
        elif kind=="event_scope":
            foreign=TrackRepository(s).create(case["other"],"OTHER",0,10)
            s.execute(update(BehaviouralEvent).where(BehaviouralEvent.id==e).values(track_id=foreign.id))
        elif kind=="foreign_event":
            s.execute(update(BehaviouralEvent).where(BehaviouralEvent.id==e).values(video_id=case["foreign"],project_id=case["qid"]))
        elif kind=="assignment_live":
            s.execute(update(Track).where(Track.id==t.track_id).values(subject_id=None))
        elif kind=="assignment_subject_history":
            s.execute(update(TrackAssignmentDecision).where(TrackAssignmentDecision.track_id==t.track_id).values(new_subject_id=case["c"]))
        elif kind=="box_geometry":
            s.execute(update(ResearchBoundingBox).where(ResearchBoundingBox.id==box.box_id).values(timestamp=3))
        elif kind=="box_history":
            s.execute(update(ResearchBoundingBox).where(ResearchBoundingBox.id==box.box_id).values(revision=7))
        elif kind=="state_interval":
            s.execute(update(ResearchTrackState).where(ResearchTrackState.id==state.id).values(end_time=20))
        elif kind=="state_history":
            s.add(TrackStateRevision(track_id=t.track_id,track_revision=t.revision,
                target_id=state.id,operation="redo",reviewer_id="R",reason="invalid fixture"))
        elif kind=="future_state":
            s.execute(update(ResearchTrackState).where(ResearchTrackState.id==state.id).values(track_revision=t.revision+1))
        elif kind=="duplicate_revision":
            s.execute(update(ResearchTrackState).where(ResearchTrackState.id==state.id).values(track_revision=2))
        elif kind=="lifecycle_json":
            s.execute(update(TrackLifecycleRevision).where(TrackLifecycleRevision.track_id==t.track_id).values(after={"invalid":True}))
        elif kind=="topology_json":
            s.execute(update(TrackTopologyRevision).where(TrackTopologyRevision.target_id==r.decision.operation_id).values(after_revisions={}))
        elif kind=="topology_moves":
            s.execute(update(TrackEditOperation).where(TrackEditOperation.id==r.decision.operation_id).values(moved_event_count=1))
        elif kind=="topology_suspended":
            s.execute(update(Track).where(Track.id==r.results[0].track_id).values(
                is_active=True,archived_at=None,archive_reason=None))
    def live():
        with SessionLocal.begin() as s:
            return snapshot_table(s,Track,Track.video_id==case["vid"]), snapshot_table(s,BehaviouralEvent,BehaviouralEvent.id==e)
    before=live()
    report=inspect(audit,case)
    assert not report.passed and code in {f.code for f in report.findings},report
    assert inspect(audit,case)==report
    assert before==live()


def test_no_cross_video_leak(audit,svc,case):
    t=make(svc,case)
    foreign=svc.create(case["qid"],case["foreign"],"FOREIGN",0,10)
    with SessionLocal.begin() as s:
        s.execute(update(Track).where(Track.id==foreign.track_id).values(subject_id=case["a"]))
    assert inspect(audit,case).passed
    assert not audit.inspect(case["qid"],case["foreign"]).passed


def test_read_only_snapshot_enforced(audit,case):
    # The connection executing the actual audit must be marked read-only and
    # repeatable read, not simply relying on convention.
    from sqlalchemy import event as sqlalchemy_event
    from src.database.connection import engine
    seen=[]
    def before(conn,cursor,statement,parameters,context,executemany):
        if "SET TRANSACTION READ ONLY" in statement:
            seen.append(conn.get_isolation_level())
    sqlalchemy_event.listen(engine,"before_cursor_execute",before)
    try:
        assert inspect(audit,case).passed
    finally:
        sqlalchemy_event.remove(engine,"before_cursor_execute",before)
    assert seen==["REPEATABLE READ"]


def test_cli_exit_codes(audit,svc,case,capsys):
    from scripts.audit_research_tracks import main
    args=["--project-id",str(case["pid"]),"--video-id",str(case["vid"])]
    t=make(svc,case)
    assert main(args)==0
    assert json.loads(capsys.readouterr().out)["passed"]
    with SessionLocal.begin() as s:
        s.execute(update(Track).where(Track.id==t.track_id).values(subject_id=case["c"]))
    assert main(args)==1
    assert not json.loads(capsys.readouterr().out)["passed"]
    assert main(["--project-id",str(case["qid"]),"--video-id",str(case["vid"])])==2
    assert capsys.readouterr().err


def test_assignment_and_annotation_conflict_serialized(audit,svc,case):
    t=make(svc,case)
    barrier=Barrier(2)
    def assign_a():
        barrier.wait(timeout=10)
        try:
            assign(svc,t,case["a"])
            return True
        except TrackAssignmentConflict:
            return False
    def annotate_b():
        barrier.wait(timeout=10)
        try:
            event(case,t,case["b"])
            return True
        except (ValidationError,ValueError):
            return False
    with ThreadPoolExecutor(max_workers=2) as pool:
        a,b=pool.submit(assign_a),pool.submit(annotate_b)
        assert sorted([a.result(timeout=20),b.result(timeout=20)])==[False,True]
    report=inspect(audit,case)
    assert report.passed,report.findings


def test_research_edits_preserve_detection_tracking_and_reid(source,audit):
    from src.services import ReIDPersistenceService
    from src.database.models import (DetectionRun,DetectionFrame,DetectionRecord,TrackingRun,
        TrackingFrame,TrackingProposal,TrackingObservationRecord,ReIDReviewBatch,ReIDReviewCandidate,ReIDReviewEvent)
    reid=ReIDPersistenceService(SessionLocal)
    bid=create_batch(reid,source)
    cid=candidate(reid.load(bid),1,2)
    review(reid,bid,cid)
    pid,vid,d,r=(source[k] for k in ("project_id","video_id","detection_run_id","run_id"))
    def evidence():
        with SessionLocal.begin() as s:
            queries=((DetectionRun,DetectionRun.id==d),(DetectionFrame,DetectionFrame.run_id==d),
                (DetectionRecord,DetectionRecord.frame_id.in_(select(DetectionFrame.id).where(DetectionFrame.run_id==d))),
                (TrackingRun,TrackingRun.id==r),(TrackingFrame,TrackingFrame.run_id==r),
                (TrackingProposal,TrackingProposal.run_id==r),(TrackingObservationRecord,TrackingObservationRecord.run_id==r),
                (ReIDReviewBatch,ReIDReviewBatch.id==bid),(ReIDReviewCandidate,ReIDReviewCandidate.batch_id==bid),
                (ReIDReviewEvent,ReIDReviewEvent.batch_id==bid))
            return tuple(snapshot_table(s,m,w) for m,w in queries)
    before=evidence()
    tracks=TrackService(SessionLocal)
    unified=UnifiedRevisionService(SessionLocal)
    with SessionLocal.begin() as s:
        subject=SubjectRepository(s).create(pid,"S1")
        sid=subject.id
    t=tracks.create(pid,vid,"RESEARCH",0,.8)
    # Research Track IDs are independent of algorithm tracker IDs, even when
    # user-assigned codes look similar.
    a=assign(tracks,t,sid)
    apply(unified,a,"assignment")
    state=TrackStateService(SessionLocal).record(*key(t),dimension="identity",state="uncertain",
        start_time=.0,end_time=.4,**approval(fresh(tracks,t)))
    apply(unified,fresh(tracks,t),"state")
    box=BoundingBoxService(SessionLocal).create(*key(t),frame_number=2,coordinates=(10,10,30,50),**approve())
    apply(unified,fresh(tracks,t),"box",box_id=box.box_id,expected_revision=box.revision)
    topo=tracks.create(pid,vid,"TOPO",0,.8)
    result=split(TrackEditService(SessionLocal),topo,split_time=.4)
    topology_apply(unified,tracks,result)
    topology_apply(unified,tracks,result,"redo")
    assert audit.inspect(pid,vid).passed
    assert before==evidence()
