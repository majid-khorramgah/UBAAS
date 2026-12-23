"""Phase 12 end-to-end annotation contracts against real PostgreSQL.

Every scenario uses a fresh project and rolls back its outer transaction.
No video/model weights or GUI are needed; no production data is committed.
"""
from dataclasses import replace
from types import SimpleNamespace

import pytest
from sqlalchemy import select, text, func


from src.annotation import (BehaviourEventDraft as Draft, EthogramDefinition,
                            MultiSubjectEventDraft, ValidationStatus,
                            OperationalEvidence, OperationalProfile, EvidenceCue)
from src.database.connection import SessionLocal
from src.database.models import BehaviouralEvent, BehaviourEventRevision, EventSubject
from src.database.repositories import (ProjectRepository, VideoRepository, SubjectRepository,
                                       TrackRepository)
from src.services import (AnnotationService, BehaviourRevisionService, StaleBehaviourRevision,
                          EthogramService, MultiSubjectEventService, SegmentAssociationService,
                          InvalidAnnotationError, EntityNotFoundError)

META = dict(actor="phase12-researcher", reason="Synthetic observed evidence")


@pytest.fixture
def lab():
    with SessionLocal() as s:
        try:
            p = ProjectRepository(s).create("Phase 12 integration")
            v = VideoRepository(s).create(p.id, "synthetic.mp4", "synthetic.mp4", 60, 320, 240, 25)
            a, b, c = [SubjectRepository(s).create(p.id, code) for code in ("A", "B", "C")]
            track = TrackRepository(s).create(v.id, "TA", start_time=0, end_time=60, subject_id=a.id)
            eth = EthogramService(s)
            walk_spec = EthogramDefinition("WALK", "Walking", "Visible steps", "MOVEMENT", "LOCOMOTION", shortcut="W")
            walk = eth.create(p.id, walk_spec)
            run = eth.create(p.id, replace(walk_spec, code="RUN", name="Running", shortcut="R"))
            phone = eth.create(p.id, EthogramDefinition("PHONE", "Phone use", "Visible phone use", "ACTIVITY", shortcut="P"))
            social, group = eth.install_social_group(p.id)
            seg = SegmentAssociationService(s)
            west = seg.create_segment(p.id, v.id, "West square", 0, 30)
            east = seg.create_segment(p.id, v.id, "East square", 30, 60)
            yield SimpleNamespace(s=s,p=p,v=v,a=a,b=b,c=c,track=track,eth=eth,
                                  walk=walk,run=run,phone=phone,social=social,group=group,
                                  walk_spec=walk_spec,seg=seg,west=west,east=east,
                                  rev=BehaviourRevisionService(s),shared=MultiSubjectEventService(s))
        finally:
            s.rollback()


def draft(lab, category, start, end, **kwargs):
    return Draft(lab.p.id, lab.v.id, category.id, start, end, **kwargs)


def scope(lab, entry):
    return lab.p.id, lab.v.id, entry.event_id


def review(lab, entry, decision="approved"):
    return lab.rev.review(*scope(lab, entry), expected_revision=entry.revision,
                          decision=decision, **META)


def correct(lab, entry, content, **kwargs):
    return lab.rev.correct(*scope(lab, entry), content, expected_revision=entry.revision,
                           **META, **kwargs)


def restore(lab, entry, version):
    return lab.rev.restore(*scope(lab, entry), version, expected_revision=entry.revision, **META)


def assert_chain(lab, entry, actions):
    lab.s.flush()
    lab.s.execute(text("SET CONSTRAINTS ALL IMMEDIATE"))
    lab.s.execute(text("SET CONSTRAINTS ALL DEFERRED"))
    lab.s.expire_all()
    history = lab.rev.history(*scope(lab, entry))
    assert [r.revision for r in history] == list(range(1, len(actions)+1))
    assert [r.action for r in history] == actions
    assert all(r.actor == META["actor"] and r.reason == META["reason"] and r.recorded_at
               for r in history)
    assert all(next_.before == previous.after for previous, next_ in zip(history, history[1:]))
    assert history[-1].after == lab.rev.current(*scope(lab, entry)).after == entry.after


def evidence(profile):
    cue = (EvidenceCue.GESTURE_AND_RESPONSE if profile is OperationalProfile.SOCIAL_V1
           else EvidenceCue.COORDINATED_MOVEMENT)
    return OperationalEvidence(profile, (cue,), "Synthetic visible action and response")


def shared_draft(lab, category, start, end, members, profile):
    return MultiSubjectEventDraft(draft(lab, category, start, end),
                                  tuple(s.id for s in members), evidence(profile))


def test_sequential_concurrent_point_and_repeated_behaviour(lab):
    contents = [
        draft(lab,lab.walk,0,10,track_id=lab.track.id),
        draft(lab,lab.phone,5,8,subject_id=lab.a.id),
        draft(lab,lab.run,10,15,subject_id=lab.a.id),
        Draft.instantaneous(lab.p.id,lab.v.id,lab.phone.id,10,subject_id=lab.a.id),
        draft(lab,lab.walk,20,25,track_id=lab.track.id),
    ]
    entries = [lab.rev.submit(d,**META) for d in contents]
    assert len({r.event_id for r in entries}) == 5
    assert all(r.after["subject_id"] == lab.a.id and r.after["segment_id"] == lab.west.segment_id
               for r in entries)
    assert all(not lab.rev.is_training_eligible(*scope(lab,r)) for r in entries)
    approved = [review(lab,r) for r in entries]
    assert all(lab.rev.is_training_eligible(*scope(lab,r)) for r in approved)
    for r in approved:
        assert_chain(lab,r,["submit","approve"])


def test_social_group_membership_revision_and_read_models(lab):
    d = shared_draft(lab,lab.social,3,7,(lab.a,lab.b),OperationalProfile.SOCIAL_V1)
    social = review(lab,lab.rev.submit(d,**META))
    group = review(lab,lab.rev.submit(shared_draft(lab,lab.group,2,8,(lab.a,lab.b,lab.c),
                                                  OperationalProfile.GROUP_V1),**META))
    individual = review(lab,lab.rev.submit(draft(lab,lab.phone,3,7,subject_id=lab.a.id),**META))
    assert {r.event_id for r in lab.shared.list_for_video(lab.p.id,lab.v.id)} == {social.event_id,group.event_id}
    changed = correct(lab,social,shared_draft(lab,lab.social,4,6,(lab.b,lab.c),OperationalProfile.SOCIAL_V1))
    assert not lab.rev.is_training_eligible(*scope(lab,changed))
    assert lab.rev.is_training_eligible(*scope(lab,group))
    assert lab.rev.is_training_eligible(*scope(lab,individual))
    assert {r.event_id for r in lab.shared.list_for_subject(lab.p.id,lab.v.id,lab.a.id)} == {group.event_id}
    assert {r.event_id for r in lab.shared.list_for_subject(lab.p.id,lab.v.id,lab.c.id)} == {group.event_id,social.event_id}
    restored = restore(lab,changed,1)
    result = lab.shared.get(lab.p.id,lab.v.id,restored.event_id)
    assert result.participant_ids == tuple(sorted((lab.a.id,lab.b.id)))
    assert result.operational_evidence == d.operational_evidence
    assert result.event.status is ValidationStatus.PENDING
    assert_chain(lab,restored,["submit","approve","correct","restore"])


def test_exclusive_group_conflict_recovery_and_gate(lab):
    walk = lab.rev.submit(draft(lab,lab.walk,1,6,subject_id=lab.a.id),**META)
    run = lab.rev.submit(draft(lab,lab.run,2,4,subject_id=lab.a.id),**META)
    other = lab.rev.submit(draft(lab,lab.run,2,4,subject_id=lab.b.id),**META)
    assert lab.rev.validate(*scope(lab,run)).can_approve
    walk = review(lab,walk)
    report = lab.rev.validate(*scope(lab,run))
    assert not report.can_approve and any(f.related_event_id == walk.event_id for f in report.findings)
    with pytest.raises(InvalidAnnotationError,match="exclusive_overlap"):
        review(lab,run)
    assert_chain(lab,run,["submit"])
    review(lab,other)
    run = correct(lab,run,draft(lab,lab.run,6,9,subject_id=lab.a.id))
    run = review(lab,run)
    assert_chain(lab,run,["submit","correct","approve"])
    assert lab.rev.is_training_eligible(*scope(lab,run))


def test_catalogue_evolution_preserves_history(lab):
    d = draft(lab,lab.walk,4,8,subject_id=lab.a.id)
    first = lab.rev.submit(d,**META)
    approved = review(lab,first)
    lab.eth.edit(lab.p.id,lab.walk.id,replace(lab.walk_spec,definition="Revised visible steps",shortcut="K"),
                 expected_version=1)
    lab.seg.update_segment(lab.p.id,lab.v.id,lab.west.segment_id,location_name="Renamed west")
    assert lab.seg.get_link(*scope(lab,approved)).recorded_segment.location_name == "West square"
    changed = correct(lab,approved,replace(d,start_time=31,end_time=35),auto_associate_segment=True)
    assert changed.after["segment_id"] == lab.east.segment_id
    restored = restore(lab,changed,1)
    assert restored.after["segment_id"] == lab.west.segment_id
    assert restored.after["ethogram_snapshot"]["definition_version"] == 2
    assert restored.after["segment_snapshot"]["location_name"] == "Renamed west"
    assert first.after["ethogram_snapshot"]["definition_version"] == 1
    assert first.after["segment_snapshot"]["location_name"] == "West square"
    assert_chain(lab,restored,["submit","approve","correct","restore"])


def test_segment_boundaries_and_group_queries(lab):
    crossing = lab.rev.submit(shared_draft(lab,lab.group,29,31,(lab.a,lab.b),OperationalProfile.GROUP_V1),**META)
    point = lab.rev.submit(shared_draft(lab,lab.social,30,30,(lab.a,lab.b),OperationalProfile.SOCIAL_V1),**META)
    assert crossing.after["segment_id"] is None
    assert point.after["segment_id"] == lab.east.segment_id
    assert [r.event_id for r in lab.shared.list_for_segment(lab.p.id,lab.v.id,None)] == [crossing.event_id]
    assert [r.event_id for r in lab.shared.list_for_segment(lab.p.id,lab.v.id,lab.east.segment_id)] == [point.event_id]
    with pytest.raises(InvalidAnnotationError):
        correct(lab,crossing,MultiSubjectEventDraft(
            replace(draft(lab,lab.group,29,31),segment_id=lab.west.segment_id),
            (lab.a.id,lab.b.id),evidence(OperationalProfile.GROUP_V1)))
    assert_chain(lab,crossing,["submit"])


def test_scope_and_failed_writes_preserve_event_and_members(lab):
    foreign = ProjectRepository(lab.s).create("Unrelated research project")
    outsider = SubjectRepository(lab.s).create(foreign.id,"A")
    another_video = VideoRepository(lab.s).create(lab.p.id,"other.mp4","other.mp4",60,320,240,25)
    first = lab.rev.submit(shared_draft(lab,lab.social,2,5,(lab.a,lab.b),OperationalProfile.SOCIAL_V1),**META)
    approved = review(lab,first)
    before = approved.after
    for p,v in [(foreign.id,lab.v.id),(lab.p.id,another_video.id)]:
        with pytest.raises(EntityNotFoundError):
            lab.rev.current(p,v,approved.event_id)
    with pytest.raises(InvalidAnnotationError):
        correct(lab,approved,shared_draft(lab,lab.social,2,5,(lab.a,outsider),OperationalProfile.SOCIAL_V1))
    with pytest.raises(StaleBehaviourRevision):
        correct(lab,first,draft(lab,lab.phone,2,5,subject_id=lab.a.id))
    assert lab.rev.current(*scope(lab,approved)).after == before
    members = lab.s.scalars(select(EventSubject.subject_id).where(EventSubject.event_id==approved.event_id)).all()
    assert set(members) == {lab.a.id,lab.b.id}
    assert_chain(lab,approved,["submit","approve"])


def test_legacy_adoption_and_current_approval_not_historical(lab):
    old = AnnotationService(lab.s).create_event(lab.v.id,lab.walk.id,1,4,subject_id=lab.a.id)
    AnnotationService(lab.s).review_event(old.id,"approved")
    adopted = lab.rev.adopt(lab.p.id,lab.v.id,old.id,**META)
    assert adopted.before["revision"] == 0 and adopted.before["validation_status"] == "approved"
    assert not lab.rev.is_training_eligible(*scope(lab,adopted))
    approved = review(lab,adopted)
    pending = correct(lab,approved,draft(lab,lab.walk,2,4,subject_id=lab.a.id))
    rejected = review(lab,pending,"rejected")
    assert approved.eligible_for_training  # historical status only
    assert not lab.rev.is_training_eligible(*scope(lab,rejected))
    assert old.id not in {r.id for r in AnnotationService(lab.s).get_approved_events(lab.p.id)}
    assert_chain(lab,rejected,["adopt","approve","correct","reject"])


def test_outer_transaction_rollback_removes_event_members_and_history(lab):
    # Roll back a caller-owned savepoint, not the fixture's catalogue.
    transaction = lab.s.begin_nested()
    first = lab.rev.submit(shared_draft(lab,lab.group,2,5,(lab.a,lab.b),OperationalProfile.GROUP_V1),**META)
    approved = review(lab,first)
    assert_chain(lab,approved,["submit","approve"])
    transaction.rollback()
    for model, column in [(BehaviouralEvent,BehaviouralEvent.id),
                          (EventSubject,EventSubject.event_id),
                          (BehaviourEventRevision,BehaviourEventRevision.event_id)]:
        assert lab.s.scalar(select(func.count()).select_from(model).where(column==first.event_id)) == 0
    assert not lab.shared.list_for_video(lab.p.id,lab.v.id)
    # Caller can continue with a valid event after rolling back everything.
    assert review(lab,lab.rev.submit(draft(lab,lab.phone,1,2,subject_id=lab.a.id),**META)).eligible_for_training
