"""Phase 10.3: real PostgreSQL research assignment and approval journal."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import FrozenInstanceError
from threading import Barrier
from uuid import uuid4

import pytest
from sqlalchemy import delete, inspect, select, update
from sqlalchemy.exc import IntegrityError

from src.database.connection import SessionLocal, engine
from src.database.models import BehaviouralEvent, Project, Subject, Track, TrackAssignmentDecision, Video
from src.database.repositories import BehaviourCategoryRepository, BehaviouralEventRepository, SubjectRepository, TrackRepository
from src.services import (
    AnnotationService, EntityNotFoundError, InvalidAnnotationError, SubjectService,
    TrackAssignmentConflict, TrackAssignmentSnapshot, TrackRevisionConflict,
    TrackService, TrackStateError, ValidationError,
)


@pytest.fixture
def case():
    with SessionLocal.begin() as session:
        p, q = (Project(name=f"phase103-{uuid4()}") for _ in range(2))
        session.add_all((p, q))
        session.flush()
        vids = [Video(project_id=x.id, filename=f"{i}.mp4", file_path="synthetic", duration=30)
                for i, x in enumerate((p, p, q))]
        session.add_all(vids)
        session.flush()
        repo = SubjectRepository(session)
        a, b, c = (repo.create(project.id, code) for project, code in ((p, "S1"), (p, "S2"), (q, "S3")))
        cat = BehaviourCategoryRepository(session).create(project_id=p.id, code="WALK", name="Walking")
        c = dict(pid=p.id, qid=q.id, vid=vids[0].id, other=vids[1].id, foreign=vids[2].id,
                 a=a.id, b=b.id, c=c.id, cat=cat.id)
    try:
        yield c
    finally:
        with SessionLocal.begin() as session:
            session.execute(delete(Project).where(Project.id.in_((c["pid"], c["qid"]))))


@pytest.fixture
def svc():
    return TrackService(SessionLocal)


def make(svc, case, code="T1", *, vid=None):
    return svc.create(case["pid"], case["vid"] if vid is None else vid, code, 0, 10)


def key(t):
    return t.project_id, t.video_id, t.track_id


def approval(t, **overrides):
    return dict(expected_revision=t.revision, confirmed=True, reviewer_id="R-01",
                reason="reviewed synthetic evidence") | overrides


def assign(svc, t, subject, **kwargs):
    return svc.assign_subject(*key(t), subject_id=subject, **approval(t, **kwargs))


def reassign(svc, t, subject, **kwargs):
    old = kwargs.pop("expected_subject_id", t.subject_id)
    return svc.reassign_subject(*key(t), expected_subject_id=old, subject_id=subject,
                                **approval(t, **kwargs))


def detach(svc, t, **kwargs):
    old = kwargs.pop("expected_subject_id", t.subject_id)
    return svc.detach_subject(*key(t), expected_subject_id=old, **approval(t, **kwargs))


def history(svc, t, **kw):
    return svc.list_assignment_history(*key(t), **kw)


def event(case, t, subject=None, status="pending"):
    with SessionLocal.begin() as session:
        ann = AnnotationService(session)
        row = ann.create_event(case["vid"], case["cat"], 2, 4,
                               track_id=t.track_id, subject_id=subject)
        if status != "pending":
            ann.review_event(row.id, decision=status)
        return row.id


def event_data(eid):
    with SessionLocal.begin() as session:
        row = session.get(BehaviouralEvent, eid)
        return (row.id, row.project_id, row.video_id, row.track_id, row.subject_id,
                row.start_time, row.end_time, row.validation_status, row.updated_at)


def test_full_assignment_workflow(svc, case):
    t = make(svc, case)
    assert history(svc, t) == ()
    a = assign(svc, t, case["a"], reviewer_id=" R-01 ", reason=" توضیح ")
    assert a.subject_id == case["a"] and a.revision == 2
    b = reassign(svc, a, case["b"])
    c = detach(svc, b)
    assert c.subject_id is None and c.revision == 4
    assert (c.track_id,c.track_code,c.start_time,c.end_time,c.created_at,c.is_manual) == (
        t.track_id,t.track_code,t.start_time,t.end_time,t.created_at,t.is_manual)
    rows = history(svc, c)
    assert [r.track_revision for r in rows] == [2,3,4]
    assert [(r.operation,r.previous_subject_id,r.new_subject_id) for r in rows] == [
        ("assign",None,case["a"]),("reassign",case["a"],case["b"]),("detach",case["b"],None)]
    assert rows[0].reason == "توضیح" and rows[0].reviewer_id == "R-01"
    assert all(isinstance(r,TrackAssignmentSnapshot) and
               (r.project_id,r.video_id,r.track_id)==key(t) and r.created_at.tzinfo is not None for r in rows)
    with pytest.raises(FrozenInstanceError):
        rows[0].operation="detach"
    assert svc.get(*key(t)) == c


def test_history_pagination_and_nonassignment_revisions(svc, case):
    t = make(svc,case)
    a = assign(svc,t,case["a"])
    b = svc.update(*key(a),expected_revision=a.revision,track_code="rename")
    c = detach(svc,b)
    d = svc.archive(*key(c),expected_revision=c.revision,reason="finished")
    rows=history(svc,d)
    assert [r.track_revision for r in rows] == [2,4]
    assert history(svc,d,limit=1)==rows[:1]
    assert history(svc,d,after_revision=2,limit=1)==rows[1:]
    assert history(svc,d,after_revision=4)==()


@pytest.mark.parametrize("field,value", [
    ("confirmed",False),("confirmed",1),("confirmed",None),("confirmed","true"),
    ("reviewer_id",""),("reviewer_id","   "),("reviewer_id","a"*81),
    ("reviewer_id",None),("reviewer_id",True),("reviewer_id","has spaces"),
    ("reviewer_id","\x00"),("reviewer_id","پژوهشگر"),("reviewer_id","_initial"),
    ("reason",""),("reason","  "),("reason","x"*501),("reason",1),("reason",None),
    ("reason","\x00"),("reason","\udfff"),
    ("expected_revision",0),("expected_revision",True),("expected_revision",2**63),
])
def test_invalid_approval_rollback(svc,case,field,value):
    t=make(svc,case)
    with pytest.raises(ValidationError):
        assign(svc,t,case["a"],**{field:value})
    assert svc.get(*key(t))==t and history(svc,t)==()


@pytest.mark.parametrize("bad",[0,-1,None,True,"1",1.0,2**31])
def test_invalid_target_id(svc,case,bad):
    t=make(svc,case)
    with pytest.raises(ValidationError):
        assign(svc,t,bad)
    assert svc.get(*key(t))==t


@pytest.mark.parametrize("bad",[0,-1,None,True,"1",1.0,2**31])
def test_invalid_expected_subject_id(svc,case,bad):
    t=assign(svc,make(svc,case),case["a"])
    for call in (lambda:detach(svc,t,expected_subject_id=bad),
                 lambda:reassign(svc,t,case["b"],expected_subject_id=bad)):
        with pytest.raises(ValidationError):
            call()
    assert svc.get(*key(t))==t and len(history(svc,t))==1


@pytest.mark.parametrize("field,value", [
    ("after_revision",-1),("after_revision",True),("after_revision",2**63),
    ("limit",0),("limit",1001),("limit",None),("limit",True),
])
def test_invalid_history_pagination(svc,case,field,value):
    t=make(svc,case)
    with pytest.raises(ValidationError):
        history(svc,t,**{field:value})


def test_scope(svc,case):
    t=make(svc,case)
    for wrong in [(case["qid"],case["vid"],t.track_id),(case["pid"],case["other"],t.track_id),
                  (case["qid"],case["foreign"],t.track_id),(case["pid"],case["vid"],2**31-1)]:
        with pytest.raises(EntityNotFoundError):
            svc.assign_subject(*wrong,subject_id=case["a"],**approval(t))
        with pytest.raises(EntityNotFoundError):
            svc.list_assignment_history(*wrong)
    for sid in (case["c"],2**31-1):
        with pytest.raises(EntityNotFoundError):
            assign(svc,t,sid)
    assert svc.get(*key(t))==t and history(svc,t)==()


def test_transition_conflicts_and_stale_revision(svc,case):
    t=make(svc,case)
    with pytest.raises(TrackAssignmentConflict):
        detach(svc,t,expected_subject_id=case["a"])
    with pytest.raises(TrackAssignmentConflict):
        reassign(svc,t,case["b"],expected_subject_id=case["a"])
    a=assign(svc,t,case["a"])
    for sid in (case["a"],case["b"]):
        with pytest.raises(TrackAssignmentConflict):
            assign(svc,a,sid)
    with pytest.raises(TrackAssignmentConflict):
        reassign(svc,a,case["a"])
    with pytest.raises(TrackAssignmentConflict):
        detach(svc,a,expected_subject_id=case["b"])
    with pytest.raises(TrackAssignmentConflict):
        reassign(svc,a,case["a"],expected_subject_id=case["b"])
    with pytest.raises(TrackRevisionConflict):
        assign(svc,t,case["b"])
    with pytest.raises(TrackRevisionConflict):
        detach(svc,a,expected_revision=1)
    with pytest.raises(TrackRevisionConflict):
        reassign(svc,a,case["b"],expected_revision=1)
    assert svc.get(*key(t))==a and len(history(svc,a))==1


def test_archived_subject_and_track_rules(svc,case):
    subject_svc=SubjectService(SessionLocal)
    t=make(svc,case)
    a=assign(svc,t,case["a"])
    b=make(svc,case,"T2")
    sub=subject_svc.get(case["pid"],case["a"])
    subject_svc.archive(case["pid"],case["a"],expected_revision=sub.revision,reason="archived")
    with pytest.raises(TrackAssignmentConflict):
        assign(svc,b,case["a"])
    # An archived previous subject may be explicitly detached or replaced.
    c=reassign(svc,a,case["b"])
    d=svc.archive(*key(c),expected_revision=c.revision,reason="archived")
    with pytest.raises(TrackStateError):
        detach(svc,d)
    with pytest.raises(TrackStateError):
        reassign(svc,d,case["a"])
    e=svc.restore(*key(d),expected_revision=d.revision)
    assert detach(svc,e).subject_id is None
    assert len(history(svc,d))==3
    f=svc.archive(*key(b),expected_revision=b.revision,reason="archived")
    with pytest.raises(TrackStateError):
        assign(svc,f,case["b"])


def test_detach_archived_old_subject(svc,case):
    t=assign(svc,make(svc,case),case["a"])
    sub=SubjectService(SessionLocal).get(case["pid"],case["a"])
    SubjectService(SessionLocal).archive(case["pid"],case["a"],expected_revision=sub.revision,reason="done")
    assert detach(svc,t).subject_id is None


def test_same_subject_multiple_tracks_and_videos(svc,case):
    # No new unvalidated assumption of disjoint Track times.
    a=assign(svc,make(svc,case),case["a"])
    b=assign(svc,make(svc,case,"T2"),case["a"])
    c=assign(svc,make(svc,case,vid=case["other"]),case["a"])
    assert len({a.track_id,b.track_id,c.track_id})==3
    assert a.subject_id==b.subject_id==c.subject_id==case["a"]


@pytest.mark.parametrize("status",["pending","approved","rejected"])
def test_event_conflict_and_detachment_preserve_all_evidence(svc,case,status):
    t=make(svc,case)
    eid=event(case,t,case["a"],status)
    old=event_data(eid)
    with pytest.raises(TrackAssignmentConflict):
        assign(svc,t,case["b"])
    assert svc.get(*key(t))==t and history(svc,t)==()
    a=assign(svc,t,case["a"])
    with pytest.raises(TrackAssignmentConflict):
        reassign(svc,a,case["b"])
    b=detach(svc,a)
    assert event_data(eid)==old and b.subject_id is None
    with pytest.raises(TrackAssignmentConflict):
        assign(svc,b,case["b"])
    assert len(history(svc,b))==2 and event_data(eid)==old


def test_null_event_subject_is_not_rewritten_and_new_annotation_infers(svc,case):
    t=make(svc,case)
    eid=event(case,t)
    prior=event_data(eid)
    a=assign(svc,t,case["a"])
    assert event_data(eid)==prior and prior[4] is None
    e2=event(case,a)
    assert event_data(e2)[4]==case["a"]
    with pytest.raises(InvalidAnnotationError):
        event(case,a,case["b"])
    b=detach(svc,a)
    assert event_data(eid)==prior and event_data(e2)[4]==case["a"]
    e3=event(case,b)
    assert event_data(e3)[4] is None


def test_legacy_repository_guards_and_no_fabricated_history(svc,case):
    t=make(svc,case)
    with SessionLocal.begin() as session:
        repo=TrackRepository(session)
        with pytest.raises(ValueError,match="same project"):
            repo.assign_subject(t.track_id,case["c"])
        with pytest.raises(ValueError,match="same project"):
            repo.create(case["vid"],"invalid",0,10,subject_id=case["c"])
        repo.assign_subject(t.track_id,case["a"])
    a=svc.get(*key(t))
    assert a.revision==2 and history(svc,a)==()
    b=detach(svc,a)
    with SessionLocal.begin() as session:
        repo=TrackRepository(session)
        with pytest.raises(ValueError,match="TrackService"):
            repo.assign_subject(t.track_id,case["b"])
        with pytest.raises(ValueError,match="archive"):
            repo.delete(t.track_id)
        with pytest.raises(ValueError,match="history"):
            SubjectRepository(session).delete(case["a"])
    assert history(svc,b)[0].previous_subject_id==case["a"]


def test_legacy_conflict_and_annotation_repository_guards(svc,case):
    t=make(svc,case)
    eid=event(case,t,case["a"])
    with SessionLocal.begin() as session:
        with pytest.raises(ValueError,match="linked event"):
            TrackRepository(session).assign_subject(t.track_id,case["b"])
    a=assign(svc,t,case["a"])
    with SessionLocal.begin() as session:
        repo=BehaviouralEventRepository(session)
        with pytest.raises(ValueError,match="conflicts"):
            repo.update(eid,subject_id=case["b"])
        with pytest.raises(ValueError,match="conflicts"):
            repo.create(case["pid"],case["vid"],case["cat"],1,2,
                        subject_id=case["b"],track_id=t.track_id)
        with pytest.raises(ValueError,match="same project"):
            repo.create(case["qid"],case["vid"],case["cat"],1,2,track_id=t.track_id)
        assert repo.update(eid,notes="metadata").subject_id==case["a"]
    assert svc.get(*key(t))==a


def test_event_subject_project_guard_on_unassigned_track(svc,case):
    t=make(svc,case)
    with SessionLocal.begin() as session:
        repo=BehaviouralEventRepository(session)
        with pytest.raises(ValueError,match="same project"):
            repo.create(case["pid"],case["vid"],case["cat"],1,2,
                        subject_id=case["c"],track_id=t.track_id)


def test_archive_history_preserved_and_project_cascade(svc,case):
    a=assign(svc,make(svc,case),case["a"])
    b=svc.archive(*key(a),expected_revision=a.revision,reason="done")
    assert len(history(svc,b))==1
    did=history(svc,b)[0].decision_id
    with SessionLocal.begin() as session:
        session.execute(delete(Project).where(Project.id==case["pid"]))
    with SessionLocal.begin() as session:
        assert session.get(TrackAssignmentDecision,did) is None


def test_schema():
    i=inspect(engine)
    assert "track_assignment_decisions" in i.get_table_names()
    assert {"ck_track_assignment_transition","ck_track_assignment_revision",
            "ck_track_assignment_subject_ids","ck_track_assignment_approval_text"} <= {
        x["name"] for x in i.get_check_constraints("track_assignment_decisions")}
    assert "uq_track_assignment_revision" in {
        x["name"] for x in i.get_unique_constraints("track_assignment_decisions")}
    assert {"ix_track_assignment_previous_subject","ix_track_assignment_new_subject"} <= {
        x["name"] for x in i.get_indexes("track_assignment_decisions")}


@pytest.mark.parametrize("values",[
    {"track_revision":1},{"operation":"unknown"},{"operation":"detach"},{"operation":"reassign"},
    {"new_subject_id":None},{"new_subject_id":0},{"previous_subject_id":-1},
    {"reviewer_id":"   "},{"reason":"  "},
    {"operation":"reassign","previous_subject_id":1,"new_subject_id":1},
])
def test_journal_db_constraints(svc,case,values):
    t=make(svc,case)
    record=dict(track_id=t.track_id,track_revision=2,previous_subject_id=None,
                new_subject_id=case["a"],operation="assign",reviewer_id="R",reason="evidence") | values
    with pytest.raises(IntegrityError):
        with SessionLocal.begin() as session:
            session.add(TrackAssignmentDecision(**record))
    assert svc.get(*key(t))==t and history(svc,t)==()


def test_atomic_rollback_if_journal_insert_conflicts(svc,case):
    t=make(svc,case)
    # Phase 10.7 Part 3 detects a future journal row before any live write.
    with SessionLocal.begin() as session:
        session.add(TrackAssignmentDecision(track_id=t.track_id,track_revision=2,
            previous_subject_id=None,new_subject_id=case["a"],operation="assign",reviewer_id="test",reason="fixture"))
    with pytest.raises(ValidationError, match="assignment history revision"):
        assign(svc,t,case["a"])
    assert svc.get(*key(t))==t and len(history(svc,t))==1


def test_revision_limit_no_partial_history(svc,case):
    t=make(svc,case)
    with SessionLocal.begin() as session:
        session.execute(update(Track).where(Track.id==t.track_id).values(revision=2**63-1))
    t=svc.get(*key(t))
    with pytest.raises(TrackStateError):
        assign(svc,t,case["a"])
    assert svc.get(*key(t))==t and history(svc,t)==()


def test_concurrent_assignments_one_winner(svc,case):
    t=make(svc,case)
    barrier=Barrier(2)
    def run(sid):
        barrier.wait(timeout=10)
        try:
            return assign(TrackService(SessionLocal),t,sid)
        except TrackRevisionConflict:
            return None
    with ThreadPoolExecutor(max_workers=2) as pool:
        rows=list(pool.map(run,(case["a"],case["b"])))
    winners=[r for r in rows if r is not None]
    assert len(winners)==1 and svc.get(*key(t))==winners[0]
    assert len(history(svc,t))==1


def test_concurrent_assignment_and_annotation(svc,case):
    t=make(svc,case)
    barrier=Barrier(2)
    def link():
        barrier.wait(timeout=10)
        try:
            assign(TrackService(SessionLocal),t,case["a"])
            return "assigned"
        except TrackAssignmentConflict:
            return "assignment_rejected"
    def annotate():
        barrier.wait(timeout=10)
        try:
            event(case,t,case["b"])
            return "annotated"
        except InvalidAnnotationError:
            return "annotation_rejected"
    with ThreadPoolExecutor(max_workers=2) as pool:
        x,y=pool.submit(link),pool.submit(annotate)
        outcome={x.result(timeout=20),y.result(timeout=20)}
    assert outcome in ({"assigned","annotation_rejected"},{"assignment_rejected","annotated"})


def test_concurrent_assignment_and_direct_event_subject_edit(svc,case):
    t=make(svc,case)
    eid=event(case,t)
    barrier=Barrier(2)
    def link():
        barrier.wait(timeout=10)
        try:
            assign(TrackService(SessionLocal),t,case["a"])
            return "assigned"
        except TrackAssignmentConflict:
            return "assignment_rejected"
    def edit():
        barrier.wait(timeout=10)
        try:
            with SessionLocal.begin() as session:
                BehaviouralEventRepository(session).update(eid,subject_id=case["b"])
            return "edited"
        except ValueError:
            return "edit_rejected"
    with ThreadPoolExecutor(max_workers=2) as pool:
        x,y=pool.submit(link),pool.submit(edit)
        outcome={x.result(timeout=20),y.result(timeout=20)}
    assert outcome in ({"assigned","edit_rejected"},{"assignment_rejected","edited"})
