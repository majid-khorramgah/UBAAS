"""Integration with real PostgreSQL and the original research services."""
import pytest
from sqlalchemy import select
from src.database.connection import SessionLocal
from src.database.models import Track, BehaviouralEvent
from src.database.repositories import TrackRepository
from src.services import (TrackLifecycleRevisionService, TrackTopologyRevisionService,
    TrackEditService, TrackStateError, TrackRevisionConflict, TrackEditConflict, ValidationError)
from test_track_subject_assignment import case, svc, make, key, approval, assign, event, event_data
from test_track_split_merge import split, merge


@pytest.fixture
def life():
    return TrackLifecycleRevisionService(SessionLocal)


@pytest.fixture
def topology():
    return TrackTopologyRevisionService(SessionLocal)


def act(life, t, op="undo"):
    return life.apply(*key(t), operation=op, **approval(t))


def fresh(svc, t):
    return svc.get(*key(t))


def topology_act(topology, svc, result, op="undo", **kw):
    tracks = result.sources + result.results
    revs = {t.track_id: fresh(svc, t).revision for t in tracks}
    args = dict(operation=op, expected_revisions=revs, confirmed=True, reviewer_id="R", reason="review") | kw
    return topology.apply(tracks[0].project_id, tracks[0].video_id, result.decision.operation_id, **args)


def test_lifecycle_create_update_archive_restore(svc, life, case):
    t = make(svc, case)
    b = svc.update(*key(t), expected_revision=t.revision, track_code="RENAMED", start_time=1)
    c = svc.archive(*key(b), expected_revision=b.revision, reason="archive")
    d = svc.restore(*key(c), expected_revision=c.revision)
    assert [r.operation for r in life.history(*key(t))] == ["create","update","archive","restore"]
    for code, active in [("RENAMED",False),("RENAMED",True),("T1",True),("T1",False)]:
        row = act(life, fresh(svc,t))
        assert (fresh(svc,t).track_code, fresh(svc,t).is_active) == (code,active)
        assert row.target_id is not None
    for code, active in [("T1",True),("RENAMED",True),("RENAMED",False),("RENAMED",True)]:
        act(life, fresh(svc,t), "redo")
        assert (fresh(svc,t).track_code, fresh(svc,t).is_active) == (code,active)
    assert len(life.history(*key(t))) == 12
    assert len(life.history(*key(t),limit=2)) == 2


def test_new_branch_and_noop(svc,life,case):
    t = make(svc,case)
    b = svc.update(*key(t),expected_revision=t.revision,track_code="B")
    act(life,b)
    u = fresh(svc,t)
    c = svc.update(*key(u),expected_revision=u.revision,track_code="C")
    with pytest.raises(TrackStateError):
        act(life,c,"redo")
    assert svc.update(*key(c),expected_revision=c.revision,track_code="C") == c
    assert len(life.history(*key(t))) == 4


def test_creation_with_evidence_blocked(svc,life,case):
    t=make(svc,case)
    e=event(case,t)
    before=event_data(e)
    with pytest.raises(TrackStateError):
        act(life,t)
    assert fresh(svc,t)==t and event_data(e)==before


def test_restore_interval_rejects_later_events(svc,life,case):
    t=svc.create(case["pid"],case["vid"],"S",1,2)
    b=svc.update(*key(t),expected_revision=t.revision,end_time=10)
    with SessionLocal.begin() as s:
        from src.services import AnnotationService
        AnnotationService(s).create_event(case["vid"],case["cat"],3,4,track_id=t.track_id)
    with pytest.raises(TrackStateError):
        act(life,b)
    assert fresh(svc,t)==b


def test_revision_gap_and_stale(svc,life,case):
    t=make(svc,case)
    b=assign(svc,t,case["a"])
    with pytest.raises(TrackRevisionConflict):
        act(life,t)
    with pytest.raises(TrackRevisionConflict):
        act(life,b)
    c=svc.update(*key(b),expected_revision=b.revision,track_code="C")
    act(life,c)
    with pytest.raises(TrackStateError):
        act(life,fresh(svc,t))


def test_reviewed_creation_cannot_hard_delete(svc,life,case):
    t=make(svc,case)
    with SessionLocal.begin() as s:
        with pytest.raises(ValueError):
            TrackRepository(s).delete(t.track_id)


def test_split_undo_redo_preserves_events(svc,topology,case):
    t=make(svc,case)
    eid=event(case,t)
    result=split(TrackEditService(SessionLocal),t)
    original=event_data(eid)
    u=topology_act(topology,svc,result)
    assert fresh(svc,t).is_active
    assert all(not fresh(svc,r).is_active for r in result.results)
    assert event_data(eid)[3]==t.track_id
    assert event_data(eid)[:3]+event_data(eid)[4:8]==original[:3]+original[4:8]
    for r in result.results:
        with pytest.raises(TrackStateError):
            svc.restore(*key(r),expected_revision=fresh(svc,r).revision)
    topology_act(topology,svc,result,"redo")
    assert not fresh(svc,t).is_active
    assert event_data(eid)[3]==original[3]
    assert len(topology.history(t.project_id,t.video_id,result.decision.operation_id))==2
    topology_act(topology,svc,result)
    second=split(TrackEditService(SessionLocal),fresh(svc,t),left_code="L2",right_code="R2")
    with pytest.raises(TrackEditConflict):
        topology_act(topology,svc,result,"redo")


def test_merge_undo_redo(svc,topology,case):
    a=svc.create(case["pid"],case["vid"],"A",0,10)
    b=svc.create(case["pid"],case["vid"],"B",10,20)
    eid=event(case,a)
    result=merge(TrackEditService(SessionLocal),a,b)
    topology_act(topology,svc,result)
    assert fresh(svc,a).is_active and fresh(svc,b).is_active
    assert event_data(eid)[3]==a.track_id
    topology_act(topology,svc,result,"redo")
    assert event_data(eid)[3]==result.results[0].track_id


@pytest.mark.parametrize("kind", ["new_event","metadata","wrong_direction","stale","missing_token","unconfirmed"])
def test_split_conflict_is_atomic(svc,topology,case,kind):
    t=make(svc,case)
    result=split(TrackEditService(SessionLocal),t)
    left=result.results[0]
    kw={}
    error=TrackEditConflict
    direction="undo"
    if kind=="new_event":
        event(case,left)
    elif kind=="metadata":
        svc.update(*key(left),expected_revision=left.revision,track_code="NEW")
    elif kind=="wrong_direction":
        direction="redo"
    elif kind=="stale":
        kw["expected_revisions"]={r.track_id:r.revision-1 if r.revision>1 else 2 for r in result.sources+result.results}
        error=TrackRevisionConflict
    elif kind=="missing_token":
        kw["expected_revisions"]={}
        error=ValidationError
    else:
        kw["confirmed"]=False
        error=ValidationError
    before=[fresh(svc,r) for r in result.sources+result.results]
    with pytest.raises(error):
        topology_act(topology,svc,result,direction,**kw)
    assert before==[fresh(svc,r) for r in result.sources+result.results]
    assert topology.history(t.project_id,t.video_id,result.decision.operation_id)==()


def test_deleted_original_event_blocks_undo(svc,topology,case):
    t=make(svc,case)
    eid=event(case,t)
    result=split(TrackEditService(SessionLocal),t)
    with SessionLocal.begin() as s:
        s.delete(s.get(BehaviouralEvent,eid))
    with pytest.raises(TrackEditConflict):
        topology_act(topology,svc,result)


def test_concurrent_topology_undo_has_one_winner(svc,topology,case):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    t=make(svc,case)
    result=split(TrackEditService(SessionLocal),t)
    revisions={x.track_id:x.revision for x in result.sources+result.results}
    barrier=Barrier(2)
    def worker(_):
        barrier.wait(timeout=10)
        try:
            return topology_act(topology,svc,result,expected_revisions=revisions)
        except TrackRevisionConflict:
            return "stale"
    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes=list(pool.map(worker,range(2)))
    assert outcomes.count("stale")==1
    assert len(topology.history(t.project_id,t.video_id,result.decision.operation_id))==1
    assert fresh(svc,t).is_active


def test_topology_flush_failure_reverts_tracks_and_events(svc,topology,case,monkeypatch):
    from sqlalchemy.orm import Session
    from src.database.track_revision_models import TrackTopologyRevision
    t=make(svc,case)
    eid=event(case,t)
    result=split(TrackEditService(SessionLocal),t)
    before=[fresh(svc,r) for r in result.sources+result.results]
    evidence=event_data(eid)
    original_flush=Session.flush
    def fail_after_flush(session,*args,**kwargs):
        has_revision=any(isinstance(row,TrackTopologyRevision) for row in session.new)
        original_flush(session,*args,**kwargs)
        if has_revision:
            raise RuntimeError("synthetic transaction failure")
    with monkeypatch.context() as m:
        m.setattr(Session,"flush",fail_after_flush)
        with pytest.raises(RuntimeError,match="synthetic"):
            topology_act(topology,svc,result)
    assert before==[fresh(svc,r) for r in result.sources+result.results]
    assert event_data(eid)==evidence
    assert topology.history(t.project_id,t.video_id,result.decision.operation_id)==()
