"""PostgreSQL tests for persisted research Tracks, not algorithm tracker IDs."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import FrozenInstanceError
from datetime import datetime, timezone
from threading import Barrier
from uuid import uuid4

import pytest
from sqlalchemy import delete, inspect, select, update
from sqlalchemy.exc import IntegrityError

from src.database.connection import SessionLocal, engine
from src.database.models import BehaviouralEvent, Project, Subject, Track, Video
from src.database.repositories import (
    BehaviourCategoryRepository, BehaviouralEventRepository, SubjectRepository,
    TrackRepository, VideoRepository,
)
from src.services import (
    AnnotationService, DuplicateTrackCodeError, EntityNotFoundError,
    InvalidAnnotationError, TrackIntervalConflict, TrackRevisionConflict,
    TrackService, TrackSnapshot, TrackStateError, ValidationError,
)


@pytest.fixture
def scope():
    with SessionLocal.begin() as session:
        p, q = (Project(name=f"research-track {uuid4()}") for _ in range(2))
        session.add_all((p, q))
        session.flush()
        def video(project, name, duration=20):
            row = Video(project_id=project.id, filename=name, file_path="synthetic",
                        duration=duration, fps=25, width=100, height=100)
            session.add(row)
            session.flush()
            return row.id
        data = dict(pid=p.id, other_pid=q.id, vid=video(p,"first.mp4"),
                    other_video=video(p,"second.mp4"), foreign_video=video(q,"third.mp4"),
                    unknown_duration=video(p,"unknown.mp4", None))
        cat = BehaviourCategoryRepository(session).create(
            project_id=p.id, code="WALK", name="Walking")
        data["cat"] = cat.id
    try:
        yield data
    finally:
        with SessionLocal.begin() as session:
            session.execute(delete(Project).where(Project.id.in_((data["pid"],data["other_pid"]))))


@pytest.fixture
def service():
    return TrackService(SessionLocal)


def create(service, scope, code="T001", start=1, end=10):
    return service.create(scope["pid"], scope["vid"], code, start, end)


def get(service, scope, obj):
    return service.get(scope["pid"], scope["vid"], obj.track_id)


def update_track(service, scope, obj, **kwargs):
    return service.update(scope["pid"], scope["vid"], obj.track_id,
                          expected_revision=obj.revision, **kwargs)


def archive(service, scope, obj, reason="finished review"):
    return service.archive(scope["pid"], scope["vid"], obj.track_id,
                           expected_revision=obj.revision, reason=reason)


def restore(service, scope, obj):
    return service.restore(scope["pid"], scope["vid"], obj.track_id,
                           expected_revision=obj.revision)


def test_schema_and_legacy_defaults(scope, service):
    inspector = inspect(engine)
    cols = {c["name"]:c for c in inspector.get_columns("tracks")}
    assert {"revision","is_active","archived_at","archive_reason"} <= cols.keys()
    assert not cols["revision"]["nullable"] and not cols["is_active"]["nullable"]
    assert {"ck_track_revision_positive","ck_track_archive_state"} <= {
        c["name"] for c in inspector.get_check_constraints("tracks")}
    assert "ix_behavioural_events_track_id" in {
        idx["name"] for idx in inspector.get_indexes("behavioural_events")}
    with SessionLocal.begin() as session:
        track = TrackRepository(session).create(scope["vid"], "legacy code", 1, 30,
                                               tracker_name="older-tracker", is_manual=False)
        assert track.is_active and track.revision == 1
        tid = track.id
    a = service.get(scope["pid"],scope["vid"],tid)
    assert a.track_code == "legacy code"
    assert a.end_time == 30 and a.tracker_name == "older-tracker" and not a.is_manual
    # Migration retains legacy out-of-duration data; explicit new interval
    # corrections must meet the new service rules.
    b = update_track(service, scope, a, track_code="corrected")
    assert b.end_time == 30
    c = update_track(service, scope, b, end_time=20)
    assert c.end_time == 20 and c.tracker_name == "older-tracker"
    assert not c.is_manual


def test_create_snapshot_no_auto_identity(service, scope):
    a = create(service, scope, code=" T-001 ", start=0, end=20)
    assert isinstance(a, TrackSnapshot)
    assert a.project_id == scope["pid"] and a.video_id == scope["vid"]
    assert a.subject_id is None and a.tracker_name is None and a.is_manual
    assert a.start_time == 0 and a.end_time == 20
    assert a.is_active and a.revision == 1 and a.archive_reason is a.archived_at is None
    assert a.track_code == "T-001" and a.created_at.tzinfo is not None
    assert TrackService(SessionLocal).get(a.project_id, a.video_id, a.track_id) == a
    with pytest.raises(FrozenInstanceError):
        a.track_code = "change"


def test_zero_length_track_is_valid(service, scope):
    a = create(service, scope, start=20, end=20)
    assert a.start_time == a.end_time == 20


def test_duplicate_reserved_in_video_and_not_global(service, scope):
    a = create(service, scope)
    with pytest.raises(DuplicateTrackCodeError):
        create(service, scope, " T001 ")
    b = service.create(scope["pid"], scope["other_video"], a.track_code, 1, 2)
    c = service.create(scope["other_pid"], scope["foreign_video"], a.track_code, 1, 2)
    assert len({a.track_id,b.track_id,c.track_id}) == 3
    assert len(service.list_tracks(scope["pid"], scope["vid"])) == 1
    archived = archive(service, scope, a)
    with pytest.raises(DuplicateTrackCodeError):
        create(service, scope)
    assert get(service, scope, archived) == archived


def test_case_sensitive_code_and_duplicate_rename_rollback(service, scope):
    a = create(service, scope, "T001")
    b = create(service, scope, "t001")
    with pytest.raises(DuplicateTrackCodeError):
        update_track(service, scope, a, track_code=b.track_code, start_time=2)
    assert get(service, scope, a) == a


def test_code_and_interval_update_noop(service, scope):
    a = create(service, scope)
    b = update_track(service, scope, a, track_code="T02", start_time=2, end_time=12)
    assert b.track_id == a.track_id and b.project_id == a.project_id
    assert b.revision == 2 and b.created_at == a.created_at
    assert (b.start_time,b.end_time,b.track_code) == (2,12,"T02")
    assert update_track(service, scope, b) == b
    assert update_track(service, scope, b, start_time=2, end_time=12, track_code=" T02 ") == b


def test_archive_restore_filters_and_revision(service, scope):
    a = create(service, scope)
    b = archive(service, scope, a, reason="  finished  ")
    assert not b.is_active and b.revision == 2 and b.archive_reason == "finished"
    assert b.archived_at.tzinfo is not None
    assert service.list_tracks(scope["pid"],scope["vid"]) == ()
    assert service.list_tracks(scope["pid"],scope["vid"],status="archived") == (b,)
    assert service.list_tracks(scope["pid"],scope["vid"],status="all") == (b,)
    c = restore(service, scope, b)
    assert c.is_active and c.revision == 3 and c.track_id == a.track_id
    assert c.archive_reason is c.archived_at is None
    assert service.list_tracks(scope["pid"],scope["vid"]) == (c,)


def test_invalid_transitions_rollback(service, scope):
    a = create(service, scope)
    with pytest.raises(TrackStateError):
        restore(service, scope, a)
    b = archive(service, scope, a)
    with pytest.raises(TrackStateError):
        archive(service, scope, b)
    with pytest.raises(TrackStateError):
        update_track(service, scope, b, track_code="blocked")
    assert get(service, scope, b) == b


@pytest.mark.parametrize("action", ["update","archive","restore"])
def test_stale_revision(service, scope, action):
    a = create(service, scope)
    b = update_track(service, scope, a, end_time=11)
    if action == "restore":
        b = archive(service, scope, b)
    args = dict(expected_revision=1)
    if action == "archive":
        args["reason"] = "stale"
    with pytest.raises(TrackRevisionConflict):
        getattr(service, action)(a.project_id,a.video_id,a.track_id,**args)
    assert get(service, scope, b) == b


@pytest.mark.parametrize("action", ["get","update","archive","restore"])
@pytest.mark.parametrize("destination", ["other_video","foreign_project"])
def test_scoped_reads_and_writes(service, scope, action, destination):
    a = create(service, scope)
    pid, vid = (scope["pid"],scope["other_video"]) if destination == "other_video" else (
        scope["other_pid"],scope["vid"])
    args = {} if action=="get" else {"expected_revision":1}
    if action == "archive":
        args["reason"] = "blocked"
    with pytest.raises(EntityNotFoundError):
        getattr(service, action)(pid,vid,a.track_id,**args)
    assert get(service, scope, a) == a


def test_unknown_video_and_duration(service, scope):
    with pytest.raises(EntityNotFoundError):
        service.create(scope["pid"],2**31-1,"missing",1,2)
    with pytest.raises(EntityNotFoundError):
        service.list_tracks(scope["pid"],scope["foreign_video"])
    with pytest.raises(ValidationError,match="duration"):
        service.create(scope["pid"],scope["unknown_duration"],"unknown",1,2)
    # The old repository can contain a Track when video duration is unknown.
    with SessionLocal.begin() as session:
        row = TrackRepository(session).create(scope["unknown_duration"],"legacy",1,2)
        tid = row.id
    with pytest.raises(ValidationError,match="duration"):
        service.update(scope["pid"],scope["unknown_duration"],tid,expected_revision=1,end_time=3)
    assert service.archive(scope["pid"],scope["unknown_duration"],tid,
                           expected_revision=1,reason="archive legacy").is_active is False


def test_keyset_pagination(service, scope):
    rows = [create(service,scope,f"T{i}") for i in range(5)]
    archived = archive(service,scope,rows[2])
    page1 = service.list_tracks(scope["pid"],scope["vid"],limit=2)
    page2 = service.list_tracks(scope["pid"],scope["vid"],limit=2,after_id=page1[-1].track_id)
    assert page1+page2 == tuple(rows[:2]+rows[3:])
    assert service.list_tracks(scope["pid"],scope["vid"],after_id=page2[-1].track_id)==()
    assert service.list_tracks(scope["pid"],scope["vid"],status="archived")==(archived,)
    assert len(service.list_tracks(scope["pid"],scope["vid"],status="all")) == 5


@pytest.mark.parametrize("bad", [""," ","a b","/foo",".hidden","فارسی","x"*51,True,42,None,"a\x00"])
def test_invalid_code(service,scope,bad):
    with pytest.raises(ValidationError):
        create(service,scope,bad)
    assert service.list_tracks(scope["pid"],scope["vid"]) == ()


@pytest.mark.parametrize("start,end", [
    (-1,1),(2,1),(0,21),(float("nan"),1),(0,float("nan")),
    (float("inf"),1),(0,float("inf")),(float("-inf"),1),
    (True,1),(0,False),("1",2),(None,1),(0,None),(10**400,1),
])
def test_invalid_interval(service,scope,start,end):
    with pytest.raises(ValidationError):
        create(service,scope,start=start,end=end)
    assert service.list_tracks(scope["pid"],scope["vid"]) == ()


@pytest.mark.parametrize("kwargs",[
    {"start_time":11},{"end_time":0},{"end_time":21},{"start_time":float("nan")},
    {"end_time":float("inf")},{"end_time":True},
])
def test_invalid_interval_update(service,scope,kwargs):
    a = create(service,scope)
    with pytest.raises(ValidationError):
        update_track(service,scope,a,**kwargs)
    assert get(service,scope,a)==a


@pytest.mark.parametrize("bad",[True,0,-1,None,"1",2**31])
def test_invalid_video_id(service,scope,bad):
    with pytest.raises(ValidationError):
        service.create(scope["pid"],bad,"T",0,1)


@pytest.mark.parametrize("bad",[True,0,-1,None,"1",2**63])
def test_invalid_revision(service,scope,bad):
    a=create(service,scope)
    with pytest.raises(ValidationError):
        service.update(a.project_id,a.video_id,a.track_id,expected_revision=bad,track_code="bad")


@pytest.mark.parametrize("bad",["","  ","a"*501,None,1,"a\x00","\udfff"])
def test_invalid_archive_reason(service,scope,bad):
    a=create(service,scope)
    with pytest.raises(ValidationError):
        archive(service,scope,a,reason=bad)
    assert get(service,scope,a)==a


@pytest.mark.parametrize("kwargs",[{"limit":0},{"limit":1001},{"limit":True},{"after_id":-1},
                                  {"after_id":False},{"status":None},{"status":"invalid"}])
def test_invalid_pagination(service,scope,kwargs):
    with pytest.raises(ValidationError):
        service.list_tracks(scope["pid"],scope["vid"],**kwargs)


@pytest.mark.parametrize("values",[
    dict(revision=0),dict(is_active=False),dict(archive_reason="reason"),
    dict(archived_at=datetime.now(timezone.utc)),
    dict(is_active=False,archived_at=datetime.now(timezone.utc),archive_reason="  "),
])
def test_database_constraints(service,scope,values):
    a=create(service,scope)
    with pytest.raises(IntegrityError):
        with SessionLocal.begin() as session:
            session.execute(update(Track).where(Track.id==a.track_id).values(**values))
    assert get(service,scope,a)==a


def add_event(scope, track, start=3, end=7, status="pending"):
    with SessionLocal.begin() as session:
        ann=AnnotationService(session)
        row=ann.create_event(scope["vid"],scope["cat"],start,end,track_id=track.track_id)
        if status != "pending":
            ann.review_event(row.id,decision=status)
        return row.id


@pytest.mark.parametrize("status",["pending","approved","rejected"])
def test_interval_cannot_exclude_any_historical_event(service,scope,status):
    a=create(service,scope)
    eid=add_event(scope,a,status=status)
    for kwargs in (dict(start_time=4),dict(end_time=6),dict(start_time=4,track_code="rollback")):
        with pytest.raises(TrackIntervalConflict):
            update_track(service,scope,a,**kwargs)
        assert get(service,scope,a)==a
    b=update_track(service,scope,a,start_time=3,end_time=7)
    assert b.revision==2 and (b.start_time,b.end_time)==(3,7)
    with SessionLocal.begin() as session:
        event=session.get(BehaviouralEvent,eid)
        assert event.track_id==a.track_id and event.validation_status==status
        assert (event.start_time,event.end_time)==(3,7)


def test_archived_track_keeps_event_and_subject_and_review(service,scope):
    a=create(service,scope)
    with SessionLocal.begin() as session:
        subject=SubjectRepository(session).create(scope["pid"],"S1")
        sid=subject.id
        TrackRepository(session).assign_subject(a.track_id,sid)
    linked=get(service,scope,a)
    assert linked.subject_id==sid and linked.revision==2
    eid=add_event(scope,linked)
    b=archive(service,scope,linked)
    with SessionLocal.begin() as session:
        event=session.get(BehaviouralEvent,eid)
        assert event.track_id==a.track_id and event.subject_id==sid
        assert session.get(Track,a.track_id).subject_id==sid
        with pytest.raises(InvalidAnnotationError,match="Archived tracks"):
            AnnotationService(session).create_event(scope["vid"],scope["cat"],2,3,
                                                    track_id=a.track_id,subject_id=sid)
        # Pending historical event remains reviewable after archive.
        assert AnnotationService(session).review_event(eid,decision="approved").validation_status=="approved"
        with pytest.raises(ValueError,match="archived track"):
            TrackRepository(session).assign_subject(a.track_id,None)
        assert TrackRepository(session).assign_subject(a.track_id,sid).revision==b.revision
    c=restore(service,scope,b)
    assert c.subject_id==sid and c.revision==4
    assert add_event(scope,c)>0


def test_legacy_assignment_advances_revision(service,scope):
    a=create(service,scope)
    with SessionLocal.begin() as session:
        subject=SubjectRepository(session).create(scope["pid"],"S1")
        row=TrackRepository(session).assign_subject(a.track_id,subject.id)
        assert row.revision==2
        assert TrackRepository(session).assign_subject(a.track_id,subject.id).revision==2
    with pytest.raises(TrackRevisionConflict):
        update_track(service,scope,a,end_time=11)
    assert get(service,scope,a).revision==2


def test_direct_event_repository_archive_and_interval_guards(service,scope):
    a=create(service,scope)
    eid=add_event(scope,a)
    with SessionLocal.begin() as session:
        repo=BehaviouralEventRepository(session)
        with pytest.raises(ValueError,match="track interval"):
            repo.create(scope["pid"],scope["vid"],scope["cat"],0,2,track_id=a.track_id)
        with pytest.raises(ValueError,match="track interval"):
            repo.update(eid,end_time=11)
        with pytest.raises(ValueError,match="track interval"):
            repo.update(eid,end_time=float("nan"))
        assert repo.get_by_id(eid).end_time==7
    b=archive(service,scope,a)
    with SessionLocal.begin() as session:
        repo=BehaviouralEventRepository(session)
        with pytest.raises(ValueError,match="Archived tracks"):
            repo.create(scope["pid"],scope["vid"],scope["cat"],3,4,track_id=a.track_id)
        with pytest.raises(ValueError,match="Archived tracks"):
            repo.update(eid,end_time=6)
        assert repo.update(eid,notes="reviewed historical metadata").notes=="reviewed historical metadata"
    assert restore(service,scope,b).is_active


def test_legacy_hard_delete_blocks_linked_and_referenced_tracks(service,scope):
    a=create(service,scope,"A")
    b=create(service,scope,"B")
    eid=add_event(scope,b)
    with SessionLocal.begin() as session:
        repo=TrackRepository(session)
        subject=SubjectRepository(session).create(scope["pid"],"S1")
        repo.assign_subject(a.track_id,subject.id)
        for target in (a,b):
            with pytest.raises(ValueError,match="archive"):
                repo.delete(target.track_id)
        assert session.get(BehaviouralEvent,eid).track_id==b.track_id


def test_legacy_unreferenced_delete_compatibility(service,scope):
    with SessionLocal.begin() as session:
        repo=TrackRepository(session)
        a=repo.create(scope["vid"], "LEGACY", 0, 1)
        assert repo.delete(a.id)
        assert repo.delete(a.id) is False
    assert service.list_tracks(scope["pid"],scope["vid"])==()


def test_concurrent_duplicate_create(service,scope):
    barrier=Barrier(2)
    def run(_):
        barrier.wait(timeout=10)
        try:
            return create(TrackService(SessionLocal),scope,"same")
        except DuplicateTrackCodeError:
            return None
    with ThreadPoolExecutor(max_workers=2) as ex:
        rows=list(ex.map(run,range(2)))
    assert sum(row is not None for row in rows)==1
    assert len(service.list_tracks(scope["pid"],scope["vid"]))==1


def test_concurrent_revision_conflict(service,scope):
    a=create(service,scope)
    barrier=Barrier(2)
    def run(i):
        barrier.wait(timeout=10)
        try:
            return update_track(TrackService(SessionLocal),scope,a,track_code=f"edit-{i}")
        except TrackRevisionConflict:
            return None
    with ThreadPoolExecutor(max_workers=2) as ex:
        rows=[r for r in ex.map(run,range(2)) if r is not None]
    assert len(rows)==1 and rows[0].revision==2
    assert get(service,scope,a)==rows[0]


def test_concurrent_shrink_and_annotation_serialize(service,scope):
    a=create(service,scope)
    barrier=Barrier(2)
    def shrink():
        barrier.wait(timeout=10)
        try:
            update_track(TrackService(SessionLocal),scope,a,end_time=5)
            return "shrunk"
        except TrackIntervalConflict:
            return "shrink_rejected"
    def annotate():
        barrier.wait(timeout=10)
        try:
            add_event(scope,a,start=6,end=8)
            return "annotated"
        except InvalidAnnotationError:
            return "annotation_rejected"
    with ThreadPoolExecutor(max_workers=2) as ex:
        x=ex.submit(shrink)
        y=ex.submit(annotate)
        outcomes={x.result(timeout=20),y.result(timeout=20)}
    assert outcomes in ({"shrunk","annotation_rejected"},{"shrink_rejected","annotated"})
    latest=get(service,scope,a)
    with SessionLocal.begin() as session:
        events=session.scalars(select(BehaviouralEvent).where(BehaviouralEvent.track_id==a.track_id)).all()
        assert all(latest.start_time<=e.start_time<=e.end_time<=latest.end_time for e in events)
