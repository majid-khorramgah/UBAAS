"""PostgreSQL integration for ordinary/shared annotation and segment history."""
from dataclasses import replace
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import pytest
from sqlalchemy import select, update, delete, insert, text
from sqlalchemy.exc import IntegrityError, DBAPIError
from alembic.migration import MigrationContext
from alembic.operations import Operations

from src.annotation import BehaviourEventDraft, MultiSubjectEventDraft, SegmentResolutionStatus
from src.database.connection import SessionLocal
from src.database.models import BehaviouralEvent, SpatialSegment, Video, Project
from src.database.repositories import BehaviouralEventRepository, SubjectRepository, VideoRepository, ProjectRepository
from src.services import AnnotationService, BehaviourDomainService, MultiSubjectEventService, SegmentAssociationService
from src.services.exceptions import InvalidAnnotationError, EntityNotFoundError
from test_annotation_service import create_test_data


@pytest.fixture
def setup():
    with SessionLocal() as session:
        try:
            project,video,a,track,walk=create_test_data(session)
            b=SubjectRepository(session).create(project.id,"S002")
            yield session,project,video,a,b,track,walk
        finally:
            session.rollback()


def segment(data,start=0,end=10,name="Market street",**kwargs):
    session,p,v,*_=data
    return SegmentAssociationService(session).create_segment(p.id,v.id,name,start,end,**kwargs)


def ordinary(data,start=1,end=3,**fields):
    session,p,v,a,b,track,walk=data
    return AnnotationService(session).create_event(v.id,walk.id,start,end,subject_id=a.id,track_id=track.id,**fields)


def shared(data,start=1,end=3,segment_id=None,**kwargs):
    session,p,v,a,b,track,walk=data
    draft=BehaviourEventDraft(p.id,v.id,walk.id,start,end,segment_id=segment_id)
    return MultiSubjectEventService(session).submit(MultiSubjectEventDraft(draft,(a.id,b.id)),**kwargs)


def link(data,event_id):
    session,p,v,*_=data
    return SegmentAssociationService(session).get_link(p.id,v.id,event_id)


def test_unique_automatic_ordinary_and_shared(setup):
    session,p,v,*_=setup
    s=segment(setup,city="Example city")
    event=ordinary(setup)
    group=shared(setup)
    assert event.segment_id==group.event.draft.segment_id==s.segment_id
    assert link(setup,event.id).recorded_segment==s
    assert link(setup,group.event_id).recorded_segment==s
    assert group.event_id!=event.id
    links=SegmentAssociationService(session).list_event_links(p.id,v.id,s.segment_id)
    assert [item.event_id for item in links]==[event.id,group.event_id]


@pytest.mark.parametrize("start,end,second,status", [
    (5,8,(3,12),"ambiguous"),
    (8,12,(10,20),"crosses_boundary"),
    (25,30,(10,20),"no_match"),
])
def test_unresolved_remains_unassigned(setup,start,end,second,status):
    session,p,v,*_=setup
    segment(setup)
    segment(setup,*second)
    result=SegmentAssociationService(session).resolve(p.id,v.id,start,end)
    assert result.status.value==status and result.selected_segment_id is None
    ordinary_event=ordinary(setup,start,end)
    group=shared(setup,start,end)
    assert ordinary_event.segment_id is None and group.event.draft.segment_id is None
    assert link(setup,ordinary_event.id).recorded_segment is None


def test_opt_out_and_explicit_choice(setup):
    first=segment(setup,0,10)
    another=segment(setup,2,9)
    assert ordinary(setup,3,4,segment_id=another.segment_id).segment_id==another.segment_id
    assert ordinary(setup,0,1,auto_associate_segment=False).segment_id is None
    assert shared(setup,0,1,auto_associate_segment=False).event.draft.segment_id is None
    assert shared(setup,3,4,segment_id=first.segment_id).event.draft.segment_id==first.segment_id


def test_boundary_automatic_and_explicit(setup):
    first=segment(setup,0,10)
    second=segment(setup,10,20)
    assert ordinary(setup,10,10).segment_id==second.segment_id
    assert ordinary(setup,0,10).segment_id==first.segment_id
    assert ordinary(setup,10,10,segment_id=first.segment_id).segment_id==first.segment_id
    assert ordinary(setup,20,20).segment_id is None


def test_domain_opt_out(setup):
    session,p,v,a,b,track,walk=setup
    segment(setup)
    draft=BehaviourEventDraft(p.id,v.id,walk.id,1,2,subject_id=a.id)
    assert BehaviourDomainService(session).submit(draft,auto_associate_segment=False).draft.segment_id is None


def test_other_video_and_project_never_match(setup):
    session,p,v,*_=setup
    second=VideoRepository(session).create(p.id,"other.mp4","other.mp4",120,20,20,10)
    other=ProjectRepository(session).create("Another project")
    foreign=VideoRepository(session).create(other.id,"foreign.mp4","foreign.mp4",120,20,20,10)
    service=SegmentAssociationService(session)
    a=service.create_segment(p.id,second.id,"Other",0,10)
    b=service.create_segment(other.id,foreign.id,"Foreign",0,10)
    assert ordinary(setup).segment_id is None
    for s in (a,b):
        with pytest.raises(InvalidAnnotationError,match="project/video"):
            ordinary(setup,segment_id=s.segment_id)
    with pytest.raises(EntityNotFoundError):
        service.resolve(other.id,v.id,0,2)


def test_missing_segment_and_outside_interval(setup):
    s=segment(setup)
    with pytest.raises(EntityNotFoundError):
        ordinary(setup,segment_id=2**31-1)
    with pytest.raises(InvalidAnnotationError,match="within"):
        ordinary(setup,8,12,segment_id=s.segment_id)
    with pytest.raises(InvalidAnnotationError):
        shared(setup,8,12,segment_id=s.segment_id)


@pytest.mark.parametrize("start,end", [(-1,9),(3,2),(3,3),(1,121),(0,float("nan"))])
def test_catalogue_interval_validation(setup,start,end):
    with pytest.raises(InvalidAnnotationError):
        segment(setup,start,end)


def test_invalid_bool_flag(setup):
    with pytest.raises(InvalidAnnotationError,match="boolean"):
        ordinary(setup,auto_associate_segment=1)


def test_pending_reassociation_shared_and_ordinary(setup):
    session,p,v,*_=setup
    first=segment(setup,0,10)
    second=segment(setup,0,10,"Second")
    service=SegmentAssociationService(session)
    event=ordinary(setup,segment_id=first.segment_id)
    group=shared(setup,segment_id=first.segment_id)
    for eid in (event.id,group.event_id):
        updated=service.associate(p.id,v.id,eid,second.segment_id)
        assert updated.recorded_segment==second
        assert service.associate(p.id,v.id,eid,second.segment_id)==updated
        cleared=service.associate(p.id,v.id,eid,None)
        assert cleared.segment_id is None and cleared.recorded_segment is None
    stored=MultiSubjectEventService(session).get(p.id,v.id,group.event_id)
    assert stored.participant_ids==group.participant_ids
    assert stored.event.draft.start_time==group.event.draft.start_time
    assert stored.event.draft.end_time==group.event.draft.end_time


@pytest.mark.parametrize("status",["approved","rejected"])
def test_reviewed_link_frozen(setup,status):
    session,p,v,*_=setup
    first=segment(setup)
    event=ordinary(setup)
    AnnotationService(session).review_event(event.id,status)
    with pytest.raises(InvalidAnnotationError,match="revision"):
        SegmentAssociationService(session).associate(p.id,v.id,event.id,None)
    with pytest.raises(ValueError,match="revision"):
        BehaviouralEventRepository(session).update(event.id,start_time=2)
    assert link(setup,event.id).segment_id==first.segment_id


def test_catalogue_edits_preserve_historical_snapshot(setup):
    session,p,v,*_=setup
    first=segment(setup,0,10,city="City before")
    event=ordinary(setup,2,8)
    service=SegmentAssociationService(session)
    updated=service.update_segment(p.id,v.id,first.segment_id,location_name="New name",city="City after",end_time=12)
    assert updated.location_name=="New name"
    assert link(setup,event.id).recorded_segment==first
    next_event=ordinary(setup)
    assert link(setup,next_event.id).recorded_segment==updated
    with pytest.raises(InvalidAnnotationError,match="exclude"):
        service.update_segment(p.id,v.id,first.segment_id,end_time=7)
    assert service.list_segments(p.id,v.id)==(updated,)


def test_delete_guard_and_unlinked_delete(setup):
    session,p,v,*_=setup
    first=segment(setup)
    second=segment(setup,20,30)
    ordinary(setup)
    service=SegmentAssociationService(session)
    with pytest.raises(InvalidAnnotationError,match="linked"):
        service.delete_segment(p.id,v.id,first.segment_id)
    service.delete_segment(p.id,v.id,second.segment_id)
    assert service.list_segments(p.id,v.id)==(first,)


def test_repository_create_and_update_validation(setup):
    session,p,v,a,b,track,walk=setup
    first=segment(setup)
    repo=BehaviouralEventRepository(session)
    with pytest.raises(ValueError,match="within"):
        repo.create(p.id,v.id,walk.id,9,11,segment_id=first.segment_id)
    event=repo.create(p.id,v.id,walk.id,2,6,segment_id=first.segment_id)
    assert link(setup,event.id).recorded_segment==first
    with pytest.raises(ValueError,match="within"):
        repo.update(event.id,end_time=12)
    assert event.end_time==6
    repo.update(event.id,segment_id=None)
    assert link(setup,event.id).recorded_segment is None


def test_db_rejects_bad_event_interval(setup):
    session,p,v,*_=setup
    segment(setup)
    event=ordinary(setup)
    with pytest.raises(IntegrityError) as error:
        with session.begin_nested():
            session.execute(update(BehaviouralEvent).where(BehaviouralEvent.id==event.id).values(end_time=12))
    assert error.value.orig.diag.constraint_name=="ck_event_segment_binding"


def test_db_blocks_snapshot_tampering(setup):
    session,p,v,*_=setup
    segment(setup)
    event=ordinary(setup)
    with pytest.raises(IntegrityError) as error:
        with session.begin_nested():
            session.execute(update(BehaviouralEvent).where(BehaviouralEvent.id==event.id).values(segment_snapshot=None))
    assert error.value.orig.diag.constraint_name=="ck_event_segment_binding"


def test_db_invalid_segment_and_video_edit(setup):
    session,p,v,*_=setup
    s=segment(setup,0,10)
    ordinary(setup,2,8)
    with pytest.raises(IntegrityError) as error:
        with session.begin_nested():
            session.execute(update(SpatialSegment).where(SpatialSegment.id==s.segment_id).values(end_time=7))
    assert error.value.orig.diag.constraint_name=="ck_segment_catalogue"
    with pytest.raises(IntegrityError) as error:
        with session.begin_nested():
            session.execute(update(Video).where(Video.id==v.id).values(duration=7))
    assert error.value.orig.diag.constraint_name=="ck_video_segment_scope"


def test_db_rejects_cross_video_link(setup):
    session,p,v,a,b,track,walk=setup
    other=VideoRepository(session).create(p.id,"other.mp4","other.mp4",120,20,20,10)
    s=SegmentAssociationService(session).create_segment(p.id,other.id,"Other",0,10)
    event=ordinary(setup)
    with pytest.raises(IntegrityError) as error:
        with session.begin_nested():
            session.execute(update(BehaviouralEvent).where(BehaviouralEvent.id==event.id).values(segment_id=s.segment_id))
    assert error.value.orig.diag.constraint_name=="ck_event_segment_binding"


def test_db_rejects_linked_segment_delete_but_video_delete_cascades(setup):
    session,p,v,*_=setup
    s=segment(setup)
    event=ordinary(setup)
    group=shared(setup)
    with pytest.raises(IntegrityError) as error:
        with session.begin_nested():
            session.execute(delete(SpatialSegment).where(SpatialSegment.id==s.segment_id))
            session.execute(text("SET CONSTRAINTS ALL IMMEDIATE"))
    assert error.value.orig.diag.constraint_name=="fk_event_segment_video"
    session.execute(delete(Video).where(Video.id==v.id))
    session.execute(text("SET CONSTRAINTS ALL IMMEDIATE"))
    assert session.scalar(select(BehaviouralEvent.id).where(BehaviouralEvent.id==event.id)) is None
    assert session.scalar(select(SpatialSegment.id).where(SpatialSegment.id==s.segment_id)) is None


def test_project_delete_cascades(setup):
    session,p,v,*_=setup
    s=segment(setup)
    event=ordinary(setup)
    session.execute(delete(Project).where(Project.id==p.id))
    session.execute(text("SET CONSTRAINTS ALL IMMEDIATE"))
    assert session.scalar(select(BehaviouralEvent.id).where(BehaviouralEvent.id==event.id)) is None


def test_downgrade_refuses_captured_history(setup):
    session,*_=setup
    segment(setup)
    ordinary(setup)
    path=Path(__file__).resolve().parents[1]/"alembic/versions/1260a1e00001_segment_association.py"
    spec=spec_from_file_location("ubaas126_migration",path)
    migration=module_from_spec(spec); spec.loader.exec_module(migration)
    with pytest.raises(DBAPIError,match="Captured segment history prevents downgrade"):
        with session.begin_nested():
            with Operations.context(MigrationContext.configure(session.connection())):
                migration.downgrade()


def test_committed_link_roundtrip():
    with SessionLocal() as session, session.begin():
        p,v,a,track,walk=create_test_data(session)
        ids=(p.id,v.id,walk.id)
        s=SegmentAssociationService(session).create_segment(p.id,v.id,"Persisted site",0,12)
        event_id=AnnotationService(session).create_event(v.id,walk.id,1,3).id
    try:
        with SessionLocal() as session:
            stored=SegmentAssociationService(session).get_link(ids[0],ids[1],event_id)
            assert stored.recorded_segment==s
    finally:
        with SessionLocal() as session, session.begin():
            session.execute(delete(Project).where(Project.id==ids[0]))


def test_segment_event_queries_preserve_membership_and_scope(setup):
    session,p,v,a,b,*_=setup
    first=segment(setup,0,10)
    second=segment(setup,10,20)
    individual=ordinary(setup,2,4)
    group=shared(setup,1,3)
    elsewhere=shared(setup,12,15)
    unassigned=shared(setup,22,25)
    repo=BehaviouralEventRepository(session)
    assert [row.id for row in repo.get_by_segment(p.id,v.id,first.segment_id)]==[group.event_id,individual.id]
    service=MultiSubjectEventService(session)
    assert service.list_for_segment(p.id,v.id,first.segment_id)==(group,)
    assert service.list_for_segment(p.id,v.id,second.segment_id)==(elsewhere,)
    assert service.list_for_segment(p.id,v.id,None)==(unassigned,)
    assert service.list_for_segment(p.id+1,v.id,first.segment_id)==()
    assert service.list_for_segment(p.id,v.id+1,first.segment_id)==()
    assert group.participant_ids==tuple(sorted((a.id,b.id)))


def test_database_catalogue_rejects_bad_location_and_duration(setup):
    session,p,v,*_=setup
    for name,start,end in (("  \t ",0,2),("Garden",0,121),("Garden",0,float("inf"))):
        with pytest.raises(IntegrityError) as error:
            with session.begin_nested():
                session.add(SpatialSegment(video_id=v.id,location_name=name,start_time=start,end_time=end))
                session.flush()
        assert error.value.orig.diag.constraint_name=="ck_segment_catalogue"


def test_reassociation_preserves_operational_evidence(setup):
    from src.annotation import OperationalEvidence, OperationalProfile, EvidenceCue
    from src.services import EthogramService
    session,p,v,a,b,*_=setup
    first=segment(setup,0,10)
    second=segment(setup,0,10,"Second")
    social,_=EthogramService(session).install_social_group(p.id)
    observation=OperationalEvidence(OperationalProfile.SOCIAL_V1,
        (EvidenceCue.GESTURE_AND_RESPONSE,), "A gestures; B responds")
    draft=BehaviourEventDraft(p.id,v.id,social.id,1,4,segment_id=first.segment_id)
    created=MultiSubjectEventService(session).submit(MultiSubjectEventDraft(draft,(a.id,b.id),observation))
    SegmentAssociationService(session).associate(p.id,v.id,created.event_id,second.segment_id)
    reread=MultiSubjectEventService(session).get(p.id,v.id,created.event_id)
    assert reread.operational_evidence==observation
    assert reread.participant_ids==created.participant_ids
    assert reread.event.draft.segment_id==second.segment_id
