"""Phase 10.4: PostgreSQL split/merge, event transfer and lineage integrity."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import FrozenInstanceError
from threading import Barrier
from uuid import uuid4

import pytest
from sqlalchemy import delete, inspect, select, update
from sqlalchemy.exc import IntegrityError

from src.database.connection import SessionLocal, engine
from src.database.models import (
    BehaviouralEvent, Project, Track, TrackAssignmentDecision, TrackEditEventMove,
    TrackEditOperation, Video,
)
from src.database.repositories import BehaviourCategoryRepository, BehaviouralEventRepository, SubjectRepository, TrackRepository
from src.services import (
    AnnotationService, DuplicateTrackCodeError, EntityNotFoundError, InvalidAnnotationError,
    SubjectService, TrackEditConflict, TrackEditEventMoveSnapshot, TrackEditResult,
    TrackEditService, TrackEditSnapshot, TrackRevisionConflict, TrackService, TrackStateError,
    ValidationError,
)


@pytest.fixture
def case():
    with SessionLocal.begin() as session:
        p,q=(Project(name=f"phase104-{uuid4()}") for _ in range(2))
        session.add_all((p,q))
        session.flush()
        videos=[Video(project_id=project.id, filename=f"{i}.mp4", file_path="synthetic", duration=duration)
                for i,(project,duration) in enumerate(((p,30),(p,30),(q,30),(p,None)))]
        session.add_all(videos)
        session.flush()
        repo=SubjectRepository(session)
        a=repo.create(p.id,"S1")
        b=repo.create(p.id,"S2")
        c=repo.create(q.id,"S3")
        cat=BehaviourCategoryRepository(session).create(project_id=p.id,code="WALK",name="Walking")
        data=dict(pid=p.id,qid=q.id,vid=videos[0].id,other=videos[1].id,
                  foreign=videos[2].id,unknown=videos[3].id,a=a.id,b=b.id,c=c.id,cat=cat.id)
    try:
        yield data
    finally:
        with SessionLocal.begin() as session:
            session.execute(delete(Project).where(Project.id.in_((data["pid"],data["qid"]))))


@pytest.fixture
def svc():
    return TrackEditService(SessionLocal)


@pytest.fixture
def tracks():
    return TrackService(SessionLocal)


def make(tracks,case,code="T1",start=0,end=10,*,vid=None):
    return tracks.create(case["pid"],case["vid"] if vid is None else vid,code,start,end)


def key(t):
    return t.project_id,t.video_id,t.track_id


def approve(**kw):
    return dict(confirmed=True,reviewer_id="R-01",reason="reviewed synthetic evidence")|kw


def assign(tracks,t,sid):
    return tracks.assign_subject(*key(t),subject_id=sid,expected_revision=t.revision,**approve())


def split(svc,t,**kw):
    return svc.split_track(*key(t),**(dict(expected_revision=t.revision,split_time=5,
            left_code="LEFT",right_code="RIGHT")|approve()|kw))


def merge(svc,a,b,**kw):
    return svc.merge_tracks(a.project_id,a.video_id,a.track_id,b.track_id,**(
        dict(first_expected_revision=a.revision,second_expected_revision=b.revision,
             merged_code="MERGED")|approve()|kw))


def ops(svc,t,**kw):
    return svc.list_operations(t.project_id,t.video_id,**kw)


def add_event(case,t,start,end,subject=None,status="pending"):
    with SessionLocal.begin() as session:
        ann=AnnotationService(session)
        row=ann.create_event(case["vid"],case["cat"],start,end,track_id=t.track_id,
                             subject_id=subject,confidence=.8,notes="observed")
        if status!="pending":
            ann.review_event(row.id,decision=status)
        return row.id


def evidence(eid):
    with SessionLocal.begin() as session:
        e=session.get(BehaviouralEvent,eid)
        return (e.id,e.track_id,e.subject_id,e.project_id,e.video_id,e.behaviour_category_id,
                e.start_time,e.end_time,e.confidence,e.validation_status,e.notes,e.created_at)


def unchanged_except_link(before,after,new_track_id):
    assert after==(before[0],new_track_id,*before[2:])


def assert_consumed(tracks,source,old):
    assert source.track_id==old.track_id and source.revision==old.revision+1
    assert not source.is_active and source.archived_at.tzinfo is not None
    assert (source.track_code,source.start_time,source.end_time,source.subject_id,
            source.tracker_name,source.is_manual,source.created_at)==(
        old.track_code,old.start_time,old.end_time,old.subject_id,
        old.tracker_name,old.is_manual,old.created_at)
    with pytest.raises(TrackStateError,match="consumed"):
        tracks.restore(*key(source),expected_revision=source.revision)


def test_split_nondestructive_lineage_and_event_boundary(svc,tracks,case):
    t=assign(tracks,make(tracks,case),case["a"])
    ids=[add_event(case,t,1,5,status="approved"),add_event(case,t,5,5,status="rejected"),
         add_event(case,t,5,9),add_event(case,t,0,0)]
    before={eid:evidence(eid) for eid in ids}
    result=split(svc,t,reviewer_id=" R-01 ",reason=" توضیح ")
    assert isinstance(result,TrackEditResult) and isinstance(result.decision,TrackEditSnapshot)
    left,right=result.results
    assert (left.start_time,left.end_time,right.start_time,right.end_time)==(0,5,5,10)
    assert left.subject_id==right.subject_id==case["a"]
    assert all(x.is_manual and x.tracker_name is None and x.is_active and x.revision==1 for x in result.results)
    assert len({t.track_id,left.track_id,right.track_id})==3
    assert_consumed(tracks,result.sources[0],t)
    assert tracks.list_tracks(t.project_id,t.video_id)==result.results
    d=result.decision
    assert d.operation=="split" and d.source_track_ids==(t.track_id,)
    assert d.source_archived_revisions==(t.revision+1,) and d.result_track_ids==(left.track_id,right.track_id)
    assert d.result_track_codes==("LEFT","RIGHT") and d.split_time==5
    assert d.merge_gap is d.max_gap_seconds is None and d.subject_id==case["a"]
    assert d.moved_event_count==4 and d.reason=="توضیح" and d.reviewer_id=="R-01" and d.created_at.tzinfo
    assert svc.get_operation(t.project_id,t.video_id,d.operation_id)==d
    moves=svc.list_event_moves(t.project_id,t.video_id,d.operation_id)
    assert len(moves)==4 and all(isinstance(m,TrackEditEventMoveSnapshot) for m in moves)
    targets=(left.track_id,right.track_id,right.track_id,left.track_id)
    for eid,target in zip(ids,targets):
        unchanged_except_link(before[eid],evidence(eid),target)
        assert (eid,t.track_id,target) in [(m.event_id,m.previous_track_id,m.new_track_id) for m in moves]
    assert svc.list_event_moves(t.project_id,t.video_id,d.operation_id,limit=1)==moves[:1]
    assert svc.list_event_moves(t.project_id,t.video_id,d.operation_id,after_event_id=moves[0].event_id)==moves[1:]
    assert len(tracks.list_assignment_history(*key(t)))==1
    assert tracks.list_assignment_history(*key(left))==()
    with pytest.raises(FrozenInstanceError):
        d.operation="merge"


def test_merge_touching_and_chain_history(svc,tracks,case):
    t=make(tracks,case)
    eid=add_event(case,t,2,4,case["a"],status="approved")
    sp=split(svc,t)
    left,right=sp.results
    # Reverse caller order; history must remain chronological.
    result=merge(svc,right,left)
    merged=result.results[0]
    assert (merged.start_time,merged.end_time,merged.subject_id)==(0,10,None)
    assert result.decision.source_track_ids==(left.track_id,right.track_id)
    assert result.decision.result_track_ids==(merged.track_id,)
    assert result.decision.merge_gap==0 and result.decision.max_gap_seconds==0
    assert result.decision.split_time is None
    assert result.decision.moved_event_count==1 and evidence(eid)[1:3]==(merged.track_id,case["a"])
    for source,old in zip(result.sources,(left,right)):
        assert_consumed(tracks,source,old)
    assert ops(svc,t)==(sp.decision,result.decision)
    assert ops(svc,t,track_id=left.track_id)==(sp.decision,result.decision)
    assert ops(svc,t,track_id=merged.track_id)==(result.decision,)
    assert ops(svc,t,limit=1)==(sp.decision,)
    assert ops(svc,t,after_id=sp.decision.operation_id)==(result.decision,)
    updated=tracks.update(*key(merged),expected_revision=merged.revision,track_code="RENAMED")
    assert updated.track_code=="RENAMED"
    assert svc.get_operation(t.project_id,t.video_id,result.decision.operation_id).result_track_codes==("MERGED",)
    first_moves=svc.list_event_moves(t.project_id,t.video_id,sp.decision.operation_id)
    second_moves=svc.list_event_moves(t.project_id,t.video_id,result.decision.operation_id)
    assert first_moves[0].new_track_id==left.track_id and second_moves[0].previous_track_id==left.track_id


def test_merge_gap_explicit_and_assigned(svc,tracks,case):
    a=assign(tracks,make(tracks,case,"A",1,4),case["a"])
    b=assign(tracks,make(tracks,case,"B",6,9),case["a"])
    e1=add_event(case,a,2,3,status="rejected")
    e2=add_event(case,b,6,8,status="approved")
    old=[evidence(e) for e in (e1,e2)]
    for limit in (0,1.99):
        with pytest.raises(TrackEditConflict,match="gap"):
            merge(svc,a,b,max_gap_seconds=limit)
    result=merge(svc,a,b,max_gap_seconds=2)
    merged=result.results[0]
    assert merged.subject_id==case["a"] and (merged.start_time,merged.end_time)==(1,9)
    assert result.decision.merge_gap==result.decision.max_gap_seconds==2
    assert result.decision.moved_event_count==2
    for before,eid in zip(old,(e1,e2)):
        unchanged_except_link(before,evidence(eid),merged.track_id)
    # No observation or behaviour is created for the temporal gap.
    with SessionLocal.begin() as session:
        assert len(list(session.scalars(select(BehaviouralEvent).where(BehaviouralEvent.track_id==merged.track_id))))==2


@pytest.mark.parametrize("value",[0,10,-1,11,float("nan"),float("inf"),float("-inf"),True,None,"5",10**400])
def test_invalid_split_time(svc,tracks,case,value):
    t=make(tracks,case)
    with pytest.raises(ValidationError):
        split(svc,t,split_time=value)
    assert tracks.get(*key(t))==t and ops(svc,t)==()


@pytest.mark.parametrize("value",[-1,float("inf"),float("nan"),float("-inf"),True,None,"2",10**400])
def test_invalid_merge_gap(svc,tracks,case,value):
    a=make(tracks,case,"A",0,5)
    b=make(tracks,case,"B",5,10)
    with pytest.raises(ValidationError):
        merge(svc,a,b,max_gap_seconds=value)
    assert tracks.get(*key(a))==a and tracks.get(*key(b))==b and ops(svc,a)==()


@pytest.mark.parametrize("field,value",[
    ("confirmed",False),("confirmed",1),("confirmed",None),("confirmed","yes"),
    ("reviewer_id",""),("reviewer_id","a"*81),("reviewer_id",None),("reviewer_id","has spaces"),
    ("reviewer_id","پژوهشگر"),("reason",""),("reason","  "),("reason","a"*501),
    ("reason",None),("reason","\x00"),("reason","\udfff"),
    ("expected_revision",0),("expected_revision",True),("expected_revision",2**63),
    ("left_code",""),("left_code","a"*51),("left_code",None),("right_code","x y"),
])
def test_invalid_split_fields(svc,tracks,case,field,value):
    t=make(tracks,case)
    with pytest.raises(ValidationError):
        split(svc,t,**{field:value})
    assert tracks.get(*key(t))==t and ops(svc,t)==()


@pytest.mark.parametrize("status",["pending","approved","rejected"])
def test_crossing_event_blocks_whole_split(svc,tracks,case,status):
    t=make(tracks,case)
    e1=add_event(case,t,1,2)
    e2=add_event(case,t,4,6,status=status)
    old=[evidence(e) for e in (e1,e2)]
    with pytest.raises(TrackEditConflict,match="crosses"):
        split(svc,t)
    assert tracks.get(*key(t))==t and ops(svc,t)==()
    assert tracks.list_tracks(t.project_id,t.video_id,status="all")== (t,)
    assert [evidence(e) for e in (e1,e2)]==old


def test_unassigned_split_separates_subject_label_conflicts(svc,tracks,case):
    t=make(tracks,case)
    e1=add_event(case,t,1,3,case["a"])
    e2=add_event(case,t,7,9,case["b"])
    res=split(svc,t)
    a,b=res.results
    assert a.subject_id is None and b.subject_id is None
    assert evidence(e1)[1:3]==(a.track_id,case["a"])
    assert evidence(e2)[1:3]==(b.track_id,case["b"])
    with pytest.raises(TrackEditConflict,match="contradictory"):
        merge(svc,a,b)
    assert ops(svc,t)==(res.decision,)


def test_unassigned_split_with_conflict_inside_one_result(svc,tracks,case):
    t=make(tracks,case)
    add_event(case,t,0,2,case["a"])
    add_event(case,t,2,4,case["b"])
    with pytest.raises(TrackEditConflict,match="contradictory"):
        split(svc,t)
    assert tracks.get(*key(t))==t


@pytest.mark.parametrize("which",["different","one_unassigned"])
def test_merge_subject_conflict(svc,tracks,case,which):
    a=assign(tracks,make(tracks,case,"A",0,5),case["a"])
    b=make(tracks,case,"B",5,10)
    if which=="different":
        b=assign(tracks,b,case["b"])
    with pytest.raises(TrackEditConflict,match="identical"):
        merge(svc,a,b)
    assert tracks.get(*key(a))==a and tracks.get(*key(b))==b and ops(svc,a)==()


def test_merge_overlapping_and_same_track(svc,tracks,case):
    a=make(tracks,case,"A",0,8)
    b=make(tracks,case,"B",5,10)
    with pytest.raises(TrackEditConflict,match="Overlapping"):
        merge(svc,a,b,max_gap_seconds=20)
    with pytest.raises(TrackEditConflict,match="itself"):
        merge(svc,a,a)
    assert ops(svc,a)==()


def test_legacy_source_metadata_preserved(svc,tracks,case):
    with SessionLocal.begin() as session:
        row=TrackRepository(session).create(case["vid"],"legacy track",0,10,
                                            tracker_name="legacy tracker",is_manual=False)
        tid=row.id
    t=tracks.get(case["pid"],case["vid"],tid)
    result=split(svc,t)
    assert_consumed(tracks,result.sources[0],t)
    assert result.sources[0].tracker_name=="legacy tracker" and not result.sources[0].is_manual
    assert all(r.is_manual and r.tracker_name is None for r in result.results)


@pytest.mark.parametrize("kind",["zero","unknown","over_duration","nan"])
def test_invalid_legacy_source_intervals(svc,tracks,case,kind):
    if kind=="zero":
        t=make(tracks,case,start=5,end=5)
    else:
        vid=case["unknown"] if kind=="unknown" else case["vid"]
        end={"unknown":10,"over_duration":31,"nan":float("nan")}[kind]
        with SessionLocal.begin() as session:
            row=TrackRepository(session).create(vid,"LEGACY",0,end)
            tid=row.id
        t=tracks.get(case["pid"],vid,tid)
    with pytest.raises(ValidationError):
        split(svc,t)
    assert ops(svc,t)==()


def test_duplicate_codes_rollback_and_archived_reservation(svc,tracks,case):
    t=make(tracks,case)
    b=make(tracks,case,"B",10,12)
    tracks.archive(*key(b),expected_revision=b.revision,reason="done")
    eid=add_event(case,t,1,2)
    old=evidence(eid)
    for kw in (dict(left_code="T1"),dict(right_code="B"),dict(left_code="same",right_code="same")):
        with pytest.raises((DuplicateTrackCodeError,TrackEditConflict)):
            split(svc,t,**kw)
        assert tracks.get(*key(t))==t and ops(svc,t)==() and evidence(eid)==old
    assert len(tracks.list_tracks(t.project_id,t.video_id,status="all"))==2


def test_merge_duplicate_code_rollback(svc,tracks,case):
    a=make(tracks,case,"A",0,5)
    b=make(tracks,case,"B",5,10)
    e=add_event(case,b,6,7)
    old=evidence(e)
    with pytest.raises(DuplicateTrackCodeError):
        merge(svc,a,b,merged_code="A")
    assert tracks.get(*key(a))==a and tracks.get(*key(b))==b
    assert ops(svc,a)==() and evidence(e)==old


def test_scope_and_stale_source_revisions(svc,tracks,case):
    a=make(tracks,case,"A",0,5)
    b=make(tracks,case,"B",5,10)
    c=make(tracks,case,"C",5,10,vid=case["other"])
    with pytest.raises(EntityNotFoundError):
        merge(svc,a,c)
    with pytest.raises(EntityNotFoundError):
        svc.split_track(case["qid"],case["vid"],a.track_id,expected_revision=a.revision,
                        split_time=2,left_code="X",right_code="Y",**approve())
    with pytest.raises(EntityNotFoundError):
        svc.split_track(case["pid"],case["other"],a.track_id,expected_revision=a.revision,
                        split_time=2,left_code="X",right_code="Y",**approve())
    a1=tracks.update(*key(a),expected_revision=a.revision,track_code="A1")
    with pytest.raises(TrackRevisionConflict):
        split(svc,a,split_time=2)
    for x,y in ((a,b),(b,a)):
        with pytest.raises(TrackRevisionConflict):
            merge(svc,x,y)
    assert tracks.get(*key(a))==a1 and ops(svc,a)==()


def test_archived_sources_and_inherited_subject_rejected(svc,tracks,case):
    a=assign(tracks,make(tracks,case,"A",0,5),case["a"])
    b=assign(tracks,make(tracks,case,"B",5,10),case["a"])
    sub=SubjectService(SessionLocal).get(case["pid"],case["a"])
    SubjectService(SessionLocal).archive(case["pid"],case["a"],expected_revision=sub.revision,reason="done")
    with pytest.raises(TrackEditConflict,match="active"):
        split(svc,a,split_time=2)
    with pytest.raises(TrackEditConflict,match="active"):
        merge(svc,a,b)
    b=tracks.archive(*key(b),expected_revision=b.revision,reason="done")
    with pytest.raises(TrackStateError):
        merge(svc,a,b)
    with pytest.raises(TrackStateError):
        split(svc,b,split_time=7)


def test_lineage_legacy_guard_and_active_result_restore(svc,tracks,case):
    t=make(tracks,case)
    res=split(svc,t)
    left,right=res.results
    with SessionLocal.begin() as session:
        repo=TrackRepository(session)
        for row in (*res.sources,*res.results):
            with pytest.raises(ValueError,match="archive"):
                repo.delete(row.track_id)
        with pytest.raises(ValueError,match="TrackService"):
            repo.assign_subject(left.track_id,case["a"])
    # Result can be normally assigned or archived/restored until consumed.
    left=assign(tracks,left,case["a"])
    archived=tracks.archive(*key(left),expected_revision=left.revision,reason="temporarily archived")
    assert tracks.restore(*key(archived),expected_revision=archived.revision).is_active
    assert ops(svc,t)==(res.decision,)


def test_event_repo_remains_compatible_after_move(svc,tracks,case):
    t=make(tracks,case)
    e=add_event(case,t,1,2,status="approved")
    res=split(svc,t)
    left,right=res.results
    with SessionLocal.begin() as session:
        repo=BehaviouralEventRepository(session)
        updated=repo.update(e,notes="historical metadata")
        assert updated.track_id==left.track_id and updated.validation_status=="approved"
        with pytest.raises(ValueError,match="interval"):
            repo.update(e,end_time=6)
        with pytest.raises(ValueError,match="Archived tracks"):
            repo.update(e,track_id=t.track_id)
        assert repo.delete(e)
    # Provenance is retained even after independent legacy deletion.
    assert svc.list_event_moves(t.project_id,t.video_id,res.decision.operation_id)[0].event_id==e


def test_event_budget_rollback(svc,tracks,case,monkeypatch):
    t=make(tracks,case)
    add_event(case,t,1,2)
    add_event(case,t,6,7)
    monkeypatch.setattr("src.services.track_edit_service.MAX_EVENT_MOVES",1)
    with pytest.raises(TrackEditConflict,match="limit"):
        split(svc,t)
    assert tracks.get(*key(t))==t and ops(svc,t)==()


def test_out_of_scope_legacy_event_rejected(svc,tracks,case):
    t=make(tracks,case)
    with SessionLocal.begin() as session:
        # Simulate pre-existing administrative corruption; not a normal supported API.
        session.add(BehaviouralEvent(project_id=case["pid"],video_id=case["other"],
                    track_id=t.track_id,behaviour_category_id=case["cat"],start_time=1,end_time=2))
    with pytest.raises(TrackEditConflict,match="scope"):
        split(svc,t)
    assert tracks.get(*key(t))==t and ops(svc,t)==()


def test_invalid_existing_event_times_rejected(svc,tracks,case):
    t=make(tracks,case)
    eid=add_event(case,t,1,2)
    with SessionLocal.begin() as session:
        session.execute(update(BehaviouralEvent).where(BehaviouralEvent.id==eid).values(end_time=15))
    with pytest.raises(TrackEditConflict,match="original"):
        split(svc,t)
    assert tracks.get(*key(t))==t


def test_legacy_conflicting_event_subject_rejected(svc,tracks,case):
    t=assign(tracks,make(tracks,case),case["a"])
    eid=add_event(case,t,1,2)
    with SessionLocal.begin() as session:
        session.execute(update(BehaviouralEvent).where(BehaviouralEvent.id==eid).values(subject_id=case["b"]))
    with pytest.raises(TrackEditConflict,match="conflicts"):
        split(svc,t)
    assert tracks.get(*key(t))==t


def test_history_scope_and_cascade(svc,tracks,case):
    t=make(tracks,case)
    add_event(case,t,1,2)
    d=split(svc,t).decision
    for p,v in ((case["pid"],case["other"]),(case["qid"],case["vid"]),(case["qid"],case["foreign"])):
        with pytest.raises(EntityNotFoundError):
            svc.get_operation(p,v,d.operation_id)
        with pytest.raises(EntityNotFoundError):
            svc.list_event_moves(p,v,d.operation_id)
        with pytest.raises(EntityNotFoundError):
            svc.list_operations(p,v,track_id=t.track_id)
    with SessionLocal.begin() as session:
        session.execute(delete(Project).where(Project.id==case["pid"]))
    with SessionLocal.begin() as session:
        assert session.get(TrackEditOperation,d.operation_id) is None
        assert not list(session.scalars(select(TrackEditEventMove).where(
            TrackEditEventMove.operation_id==d.operation_id)))


@pytest.mark.parametrize("kwargs",[
    dict(after_id=-1),dict(after_id=True),dict(after_id=2**63),dict(limit=0),
    dict(limit=1001),dict(limit=True),dict(track_id=0),
])
def test_invalid_history_pagination(svc,tracks,case,kwargs):
    t=make(tracks,case)
    with pytest.raises(ValidationError):
        ops(svc,t,**kwargs)


@pytest.mark.parametrize("kwargs",[
    dict(after_event_id=-1),dict(after_event_id=True),dict(after_event_id=2**31),
    dict(limit=0),dict(limit=1001),dict(limit=True),
])
def test_invalid_event_move_pagination(svc,tracks,case,kwargs):
    t=make(tracks,case)
    d=split(svc,t).decision
    with pytest.raises(ValidationError):
        svc.list_event_moves(t.project_id,t.video_id,d.operation_id,**kwargs)


def test_schema():
    i=inspect(engine)
    assert {"track_edit_operations","track_edit_event_moves"}<=set(i.get_table_names())
    assert {"ck_track_edit_shape","ck_track_edit_counters","ck_track_edit_distinct_tracks",
            "ck_track_edit_interval","ck_track_edit_text"}<={x["name"] for x in i.get_check_constraints("track_edit_operations")}
    assert len(i.get_foreign_keys("track_edit_operations"))==5
    assert "uq_track_edit_event_move" in {x["name"] for x in i.get_unique_constraints("track_edit_event_moves")}


@pytest.mark.parametrize("bad",[
    {"operation":"other"},{"source_first_revision":1},{"moved_event_count":-1},
    {"moved_event_count":10001},{"split_time":None},{"split_time":0},{"split_time":10},
    {"operation":"merge"},{"reviewer_id":" "},{"reason":" "},{"end_time":float("inf")},
    {"start_time":float("nan")},
])
def test_journal_database_constraints(svc,tracks,case,bad):
    t=make(tracks,case)
    d=split(svc,t).decision
    with pytest.raises(IntegrityError):
        with SessionLocal.begin() as session:
            session.execute(update(TrackEditOperation).where(TrackEditOperation.id==d.operation_id).values(**bad))
    assert svc.get_operation(t.project_id,t.video_id,d.operation_id)==d


def test_event_move_constraints_and_duplicate(svc,tracks,case):
    t=make(tracks,case)
    eid=add_event(case,t,1,2)
    d=split(svc,t).decision
    move=svc.list_event_moves(t.project_id,t.video_id,d.operation_id)[0]
    for kw in (dict(event_id=eid,previous_track_id=t.track_id,new_track_id=move.new_track_id),
               dict(event_id=eid+1,previous_track_id=t.track_id,new_track_id=t.track_id)):
        with pytest.raises(IntegrityError):
            with SessionLocal.begin() as session:
                session.add(TrackEditEventMove(operation_id=d.operation_id,**kw))


def test_atomic_rollback_on_journal_failure(svc,tracks,case,monkeypatch):
    t=make(tracks,case)
    eid=add_event(case,t,1,2)
    old=evidence(eid)
    from sqlalchemy import event
    def fail(mapper,connection,target):
        raise RuntimeError("simulated journal failure")
    event.listen(TrackEditEventMove,"before_insert",fail)
    try:
        with pytest.raises(RuntimeError,match="simulated"):
            split(svc,t)
    finally:
        event.remove(TrackEditEventMove,"before_insert",fail)
    assert tracks.get(*key(t))==t and ops(svc,t)==()
    assert tracks.list_tracks(t.project_id,t.video_id,status="all")==(t,)
    assert evidence(eid)==old


def test_revision_limit_rejected(svc,tracks,case):
    t=make(tracks,case)
    with SessionLocal.begin() as session:
        session.execute(update(Track).where(Track.id==t.track_id).values(revision=2**63-1))
    t=tracks.get(*key(t))
    with pytest.raises(TrackStateError,match="limit"):
        split(svc,t)
    assert ops(svc,t)==()


def test_concurrent_split_one_winner(svc,tracks,case):
    t=make(tracks,case)
    barrier=Barrier(2)
    def run(i):
        barrier.wait(timeout=10)
        try:
            return split(TrackEditService(SessionLocal),t,left_code=f"L{i}",right_code=f"R{i}")
        except TrackRevisionConflict:
            return None
    with ThreadPoolExecutor(max_workers=2) as pool:
        winners=[r for r in pool.map(run,(1,2)) if r is not None]
    assert len(winners)==1 and ops(svc,t)==(winners[0].decision,)


def test_concurrent_merge_reversed_input_no_deadlock(svc,tracks,case):
    a=make(tracks,case,"A",0,5)
    b=make(tracks,case,"B",5,10)
    barrier=Barrier(2)
    def run(i):
        barrier.wait(timeout=10)
        try:
            return merge(TrackEditService(SessionLocal),*( (a,b) if i==1 else (b,a)),merged_code=f"M{i}")
        except TrackRevisionConflict:
            return None
    with ThreadPoolExecutor(max_workers=2) as pool:
        winners=[r for r in pool.map(run,(1,2)) if r is not None]
    assert len(winners)==1 and ops(svc,a)==(winners[0].decision,)


def test_concurrent_split_and_crossing_annotation(svc,tracks,case):
    t=make(tracks,case)
    barrier=Barrier(2)
    def edit():
        barrier.wait(timeout=10)
        try:
            split(TrackEditService(SessionLocal),t)
            return "split"
        except TrackEditConflict:
            return "split_rejected"
    def annotate():
        barrier.wait(timeout=10)
        try:
            add_event(case,t,4,6)
            return "annotated"
        except InvalidAnnotationError:
            return "annotation_rejected"
    with ThreadPoolExecutor(max_workers=2) as pool:
        x,y=pool.submit(edit),pool.submit(annotate)
        outcomes={x.result(timeout=20),y.result(timeout=20)}
    assert outcomes in ({"split","annotation_rejected"},{"split_rejected","annotated"})


def test_concurrent_split_and_event_time_edit(svc,tracks,case):
    t=make(tracks,case)
    eid=add_event(case,t,1,2)
    barrier=Barrier(2)
    def edit():
        barrier.wait(timeout=10)
        try:
            split(TrackEditService(SessionLocal),t)
            return "split"
        except TrackEditConflict:
            return "split_rejected"
    def annotate():
        barrier.wait(timeout=10)
        try:
            with SessionLocal.begin() as session:
                BehaviouralEventRepository(session).update(eid,end_time=6)
            return "event_edited"
        except ValueError:
            return "event_rejected"
    with ThreadPoolExecutor(max_workers=2) as pool:
        x,y=pool.submit(edit),pool.submit(annotate)
        outcomes={x.result(timeout=20),y.result(timeout=20)}
    assert outcomes in ({"split","event_rejected"},{"split_rejected","event_edited"})
