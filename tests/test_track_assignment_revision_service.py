"""Phase 10.7 Part 3: assignment replay and real PostgreSQL compensation."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import FrozenInstanceError
from threading import Barrier
from types import SimpleNamespace as Row

import pytest
from sqlalchemy import update
from sqlalchemy.exc import IntegrityError

from src.database.connection import SessionLocal
from src.database.models import Track, TrackAssignmentRevision
from src.database.repositories import TrackRepository
from src.services import (
    AssignmentRevisionSnapshot, AssignmentStackSnapshot, EntityNotFoundError,
    SubjectService, TrackAssignmentConflict, TrackAssignmentRevisionService,
    TrackRevisionConflict, TrackStateError, ValidationError,
)
from src.services.track_assignment_revision_service import AssignmentStack, replay_assignments
from test_track_subject_assignment import (
    case, svc, make, key, approval, assign, detach, reassign, history, event, event_data,
)


def decision(i, rev, old, new, operation, track=1):
    return Row(id=i, track_revision=rev, previous_subject_id=old, new_subject_id=new,
               operation=operation, track_id=track)


def compensation(i, rev, target, old, new, operation, track=1):
    row = decision(i, rev, old, new, operation, track)
    row.target_id = target
    return row


def replay(decisions, compensations, subject, revision=20):
    return replay_assignments(decisions, compensations, track_id=1,
                              track_revision=revision, subject_id=subject)


D1 = decision(1, 2, None, 10, "assign")
D2 = decision(2, 4, 10, 20, "reassign")
D3 = decision(3, 5, 20, None, "detach")
U3 = compensation(1, 6, 3, None, 20, "undo")
U2 = compensation(2, 8, 2, 20, 10, "undo")
U1 = compensation(3, 9, 1, 10, None, "undo")
R1 = compensation(4, 10, 1, None, 10, "redo")
R2 = compensation(5, 11, 2, 10, 20, "redo")
R3 = compensation(6, 12, 3, 20, None, "redo")


@pytest.mark.parametrize("changes,subject,undo,redo", [
    ([], None, (1, 2, 3), ()),
    ([U3], 20, (1, 2), (3,)),
    ([U3, U2], 10, (1,), (3, 2)),
    ([U3, U2, U1], None, (), (3, 2, 1)),
    ([U3, U2, U1, R1], 10, (1,), (3, 2)),
    ([U3, U2, U1, R1, R2], 20, (1, 2), (3,)),
    ([U3, U2, U1, R1, R2, R3], None, (1, 2, 3), ()),
])
def test_replay_lifo(changes, subject, undo, redo):
    assert replay([D3, D1, D2], list(reversed(changes)), subject) == AssignmentStack(subject, undo, redo)


def test_branch_invalidation_and_legacy_baseline():
    assert replay([D1, D2, D3, decision(4, 9, 10, 30, "reassign")], [U3, U2], 30) == (
        AssignmentStack(30, (1, 4), ()))
    original = decision(1, 7, 42, 43, "reassign")
    assert replay([original], [compensation(1, 8, 1, 43, 42, "undo")], 42).redo == (1,)
    assert replay([], [], 42) == AssignmentStack(42, (), ())


@pytest.mark.parametrize("decisions,changes,subject,rev", [
    ([D1, D2, D3], [], 10, 20),  # live mismatch
    ([D1, D2], [], 20, 3),  # future history
    ([D1, decision(2, 2, 10, 20, "reassign")], [], 20, 20),
    ([D1, decision(1, 3, 10, 20, "reassign")], [], 20, 20),
    ([D1, decision(2, 3, 50, 20, "reassign")], [], 20, 20),
    ([D1, decision(2, 3, 10, 20, "assign")], [], 20, 20),
    ([D1, decision(2, 3, 10, 10, "reassign")], [], 10, 20),
    ([decision(1, 2, None, 10, "assign", track=2)], [], 10, 20),
    ([decision(1, 2, None, 0, "assign")], [], 0, 20),
    ([decision(1, 2, None, True, "assign")], [], 10, 20),
    ([D1], [compensation(1, 1, 1, 10, None, "undo")], None, 20),
    ([D1], [compensation(1, 3, 2, 10, None, "undo")], None, 20),
    ([D1], [compensation(1, 3, 1, 10, None, "redo")], None, 20),
    ([D1], [compensation(1, 3, 1, 10, 20, "undo")], 20, 20),
    ([D1], [compensation(1, 3, 1, 20, None, "undo")], None, 20),
    ([D1], [compensation(1, 3, 1, 10, None, "undo", track=2)], None, 20),
    ([D1], [compensation(1, 3, 1, 10, None, "oops")], None, 20),
    ([D1], [compensation(1, 3, 1, 10, None, "undo"),
            compensation(1, 4, 1, None, 10, "redo")], 10, 20),
    ([D1, D2], [compensation(1, 5, 1, 20, None, "undo")], None, 20),
    ([], [U3], 20, 20),
    ([D1, D2, D3, decision(4, 9, 10, 30, "reassign")],
     [U3, U2, compensation(3, 10, 2, 30, 20, "redo")], 20, 20),
])
def test_invalid_replay(decisions, changes, subject, rev):
    with pytest.raises(ValidationError):
        replay(decisions, changes, subject, rev)


@pytest.fixture
def revsvc():
    return TrackAssignmentRevisionService(SessionLocal)


def apply(revsvc, t, operation="undo", **kw):
    return revsvc.apply(*key(t), operation=operation, **approval(t, **kw))


def current(svc, t):
    return svc.get(*key(t))


def test_persistent_lifo_and_pagination(svc, revsvc, case):
    t = make(svc, case)
    a = assign(svc, t, case["a"])
    b = reassign(svc, a, case["b"])
    c = detach(svc, b)
    originals = history(svc, c)
    assert revsvc.stack_status(*key(c)) == AssignmentStackSnapshot(c.revision, None, originals[-1].decision_id, None, True)
    changes = []
    for operation, target, subject in [
        ("undo", 2, case["b"]), ("undo", 1, case["a"]), ("undo", 0, None),
        ("redo", 0, case["a"]), ("redo", 1, case["b"]), ("redo", 2, None),
    ]:
        before = current(svc, t)
        row = apply(revsvc, before, operation, reviewer_id=" R-02 ", reason=" دوباره بررسی شد ")
        assert isinstance(row, AssignmentRevisionSnapshot)
        assert row.target_id == originals[target].decision_id
        assert row.previous_subject_id == before.subject_id and row.new_subject_id == subject
        assert row.track_revision == before.revision + 1
        assert row.reviewer_id == "R-02" and row.reason == "دوباره بررسی شد" and row.created_at.tzinfo
        assert current(svc, t).subject_id == subject
        assert history(svc, t) == originals
        changes.append(row)
    assert revsvc.compensation_history(*key(t)) == tuple(changes)
    assert revsvc.compensation_history(*key(t), limit=2) == tuple(changes[:2])
    assert revsvc.compensation_history(*key(t), after_revision=changes[-2].track_revision) == (changes[-1],)
    with pytest.raises(FrozenInstanceError):
        changes[0].reason = "rewrite"
    with pytest.raises(TrackAssignmentConflict):
        apply(revsvc, current(svc, t), "redo")
    assert revsvc.compensation_history(*key(t)) == tuple(changes)


def test_new_assignment_invalidates_redo_and_metadata_does_not(svc, revsvc, case):
    t = assign(svc, make(svc, case), case["a"])
    apply(revsvc, t)
    u = current(svc, t)
    renamed = svc.update(*key(u), expected_revision=u.revision, track_code="rename")
    apply(revsvc, renamed, "redo")
    apply(revsvc, current(svc, t))
    b = assign(svc, current(svc, t), case["b"])
    assert revsvc.stack_status(*key(t)).redo_target_id is None
    with pytest.raises(TrackAssignmentConflict):
        apply(revsvc, b, "redo")
    apply(revsvc, b)
    assert current(svc, t).subject_id is None


def test_legacy_baseline_is_not_fictional_history(svc, revsvc, case):
    t = make(svc, case)
    with SessionLocal.begin() as s:
        TrackRepository(s).assign_subject(t.track_id, case["a"])
    legacy = current(svc, t)
    assert revsvc.stack_status(*key(t)).undo_target_id is None
    with pytest.raises(TrackAssignmentConflict):
        apply(revsvc, legacy)
    b = reassign(svc, legacy, case["b"])
    apply(revsvc, b)
    assert current(svc, t).subject_id == case["a"]
    assert len(history(svc, t)) == 1
    with pytest.raises(TrackAssignmentConflict):
        apply(revsvc, current(svc, t))


@pytest.mark.parametrize("field,value", [
    ("confirmed", False), ("confirmed", 1), ("reviewer_id", " "),
    ("reviewer_id", "bad reviewer"), ("reason", " "), ("reason", "x"*501),
    ("reason", "\x00"), ("expected_revision", True), ("expected_revision", 0),
    ("operation", "erase"), ("operation", None),
])
def test_invalid_request_atomic(svc, revsvc, case, field, value):
    t = assign(svc, make(svc, case), case["a"])
    args = dict(operation="undo", **approval(t))
    args[field] = value
    with pytest.raises(ValidationError):
        revsvc.apply(*key(t), **args)
    assert current(svc, t) == t
    assert revsvc.compensation_history(*key(t)) == ()


def test_scope_and_stale(svc, revsvc, case):
    a = assign(svc, make(svc, case), case["a"])
    for scope in [(case["qid"], a.video_id, a.track_id),
                  (case["pid"], case["other"], a.track_id),
                  (case["pid"], a.video_id, 2**31-1)]:
        with pytest.raises(EntityNotFoundError):
            revsvc.apply(*scope, operation="undo", **approval(a))
        with pytest.raises(EntityNotFoundError):
            revsvc.stack_status(*scope)
        with pytest.raises(EntityNotFoundError):
            revsvc.compensation_history(*scope)
    with pytest.raises(TrackRevisionConflict):
        apply(revsvc, a, expected_revision=a.revision-1)
    assert current(svc, a) == a


def test_archived_target_and_track(svc, revsvc, case):
    a = assign(svc, make(svc, case), case["a"])
    b = detach(svc, a)
    subsvc = SubjectService(SessionLocal)
    sub = subsvc.get(case["pid"], case["a"])
    subsvc.archive(case["pid"], sub.subject_id, expected_revision=sub.revision, reason="archive")
    with pytest.raises(TrackAssignmentConflict):
        apply(revsvc, b)
    archived = svc.archive(*key(b), expected_revision=b.revision, reason="finished")
    assert not revsvc.stack_status(*key(b)).editable
    with pytest.raises(TrackStateError):
        apply(revsvc, archived)
    assert revsvc.compensation_history(*key(b)) == ()


@pytest.mark.parametrize("status", ["pending", "approved", "rejected"])
def test_historical_event_is_never_relabelled(svc, revsvc, case, status):
    a = assign(svc, make(svc, case), case["a"])
    eid = event(case, a, case["a"], status)
    before = event_data(eid)
    apply(revsvc, a)  # detach never erases historical event subject
    assert event_data(eid) == before
    apply(revsvc, current(svc, a), "redo")
    assert event_data(eid) == before


def test_new_linked_evidence_blocks_undo(svc, revsvc, case):
    a = assign(svc, make(svc, case), case["a"])
    b = reassign(svc, a, case["b"])
    eid = event(case, b, case["b"])
    before = event_data(eid)
    with pytest.raises(TrackAssignmentConflict):
        apply(revsvc, b)
    assert current(svc, b) == b and event_data(eid) == before
    assert revsvc.compensation_history(*key(b)) == ()


def test_new_linked_evidence_blocks_redo(svc, revsvc, case):
    a = assign(svc, make(svc, case), case["a"])
    apply(revsvc, a)
    u = current(svc, a)
    eid = event(case, u, case["b"])
    before = event_data(eid)
    with pytest.raises(TrackAssignmentConflict):
        apply(revsvc, u, "redo")
    assert current(svc, a) == u and event_data(eid) == before
    assert len(revsvc.compensation_history(*key(a))) == 1


def test_corrupt_live_assignment_rejects_normal_and_compensating_edit(svc, revsvc, case):
    a = assign(svc, make(svc, case), case["a"])
    with SessionLocal.begin() as s:
        s.execute(update(Track).where(Track.id == a.track_id).values(subject_id=case["b"]))
    corrupt = current(svc, a)
    with pytest.raises(ValidationError, match="disagrees"):
        apply(revsvc, corrupt)
    with pytest.raises(ValidationError, match="disagrees"):
        detach(svc, corrupt)
    assert current(svc, a) == corrupt


def test_concurrent_compensation_has_one_winner(svc, revsvc, case):
    a = assign(svc, make(svc, case), case["a"])
    barrier = Barrier(2)
    def worker():
        barrier.wait(timeout=10)
        try:
            return apply(revsvc, a)
        except TrackRevisionConflict:
            return "stale"
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: worker(), range(2)))
    assert results.count("stale") == 1
    assert len(revsvc.compensation_history(*key(a))) == 1
    assert current(svc, a).revision == a.revision + 1


def test_database_constraints_and_rollback(svc, revsvc, case):
    a = assign(svc, make(svc, case), case["a"])
    b = assign(svc, make(svc, case, "T2"), case["b"])
    target = history(svc, a)[0].decision_id
    values = dict(track_id=a.track_id, track_revision=a.revision+1, target_id=target,
                  previous_subject_id=case["a"], new_subject_id=None, operation="undo",
                  reviewer_id="R", reason="review")
    for changes in (dict(track_id=b.track_id), dict(operation="bad"),
                    dict(new_subject_id=case["a"]), dict(previous_subject_id=0), dict(reason=" ")):
        with pytest.raises(IntegrityError):
            with SessionLocal.begin() as s:
                s.add(TrackAssignmentRevision(**(values | changes)))
                s.flush()
    # Occupy the next revision in the existing journal via a valid compensation,
    # then ensure the unique constraint is enforced independently of the service.
    u = apply(revsvc, a)
    with pytest.raises(IntegrityError):
        with SessionLocal.begin() as s:
            s.add(TrackAssignmentRevision(**values))
            s.flush()
    assert revsvc.compensation_history(*key(a)) == (u,)
    assert current(svc, a).subject_id is None


def test_flush_failure_reverts_live_link(svc, revsvc, case, monkeypatch):
    from sqlalchemy.orm import Session
    a = assign(svc, make(svc, case), case["a"])
    original_flush = Session.flush
    def fail_after_flush(session, *args, **kwargs):
        has_revision = any(isinstance(row, TrackAssignmentRevision) for row in session.new)
        original_flush(session, *args, **kwargs)
        if has_revision:
            raise RuntimeError("synthetic transaction failure")
    with monkeypatch.context() as m:
        m.setattr(Session, "flush", fail_after_flush)
        with pytest.raises(RuntimeError, match="synthetic"):
            apply(revsvc, a)
    assert current(svc, a) == a and revsvc.compensation_history(*key(a)) == ()


@pytest.mark.parametrize("kwargs", [
    {"limit": 0}, {"limit": 1001}, {"limit": True},
    {"after_revision": -1}, {"after_revision": 2**63},
])
def test_pagination_validation(svc, revsvc, case, kwargs):
    a = make(svc, case)
    with pytest.raises(ValidationError):
        revsvc.compensation_history(*key(a), **kwargs)


def test_consumed_source_and_inherited_result(svc, revsvc, case):
    from src.services import TrackEditService
    a = assign(svc, make(svc, case), case["a"])
    result = TrackEditService(SessionLocal).split_track(
        *key(a), split_time=5, left_code="LEFT", right_code="RIGHT", **approval(a))
    source = current(svc, a)
    assert not revsvc.stack_status(*key(source)).editable
    with pytest.raises(TrackStateError):
        apply(revsvc, source)
    left, right = result.results
    assert left.subject_id == right.subject_id == case["a"]
    assert revsvc.stack_status(*key(left)).undo_target_id is None
    b = reassign(svc, left, case["b"])
    apply(revsvc, b)
    assert current(svc, left).subject_id == case["a"]
    assert current(svc, right) == right and current(svc, a) == source


def test_archived_target_blocks_redo_but_not_undo_to_null(svc, revsvc, case):
    a = assign(svc, make(svc, case), case["a"])
    subsvc = SubjectService(SessionLocal)
    sub = subsvc.get(case["pid"], case["a"])
    subsvc.archive(case["pid"], sub.subject_id, expected_revision=sub.revision, reason="archive")
    apply(revsvc, a)
    u = current(svc, a)
    assert u.subject_id is None
    with pytest.raises(TrackAssignmentConflict):
        apply(revsvc, u, "redo")
    assert current(svc, a) == u


def test_independent_tracks_and_unassigned_event(svc, revsvc, case):
    a = make(svc, case)
    e = event(case, a)
    old = event_data(e)
    a = assign(svc, a, case["a"])
    b = assign(svc, make(svc, case, "T2"), case["b"])
    apply(revsvc, a)
    apply(revsvc, current(svc, a), "redo")
    assert event_data(e) == old and current(svc, b) == b
    assert revsvc.compensation_history(*key(b)) == ()


def test_archive_restore_does_not_invalidate_redo(svc, revsvc, case):
    a = assign(svc, make(svc, case), case["a"])
    apply(revsvc, a)
    u = current(svc, a)
    archived = svc.archive(*key(u), expected_revision=u.revision, reason="finished")
    assert len(revsvc.compensation_history(*key(archived))) == 1
    restored = svc.restore(*key(archived), expected_revision=archived.revision)
    apply(revsvc, restored, "redo")
    assert current(svc, a).subject_id == case["a"]


def test_rejects_historical_target_deleted_outside_service(svc, revsvc, case):
    a = assign(svc, make(svc, case), case["a"])
    detached = detach(svc, a)
    # Simulate administrative bypass of subject deletion guards.
    from sqlalchemy import delete
    from src.database.models import Subject
    with SessionLocal.begin() as s:
        s.execute(delete(Subject).where(Subject.id == case["a"]))
    with pytest.raises(EntityNotFoundError):
        apply(revsvc, detached)
    assert current(svc, a) == detached
