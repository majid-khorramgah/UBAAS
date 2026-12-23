"""Real PostgreSQL: fixtures roll back all changes."""
from types import SimpleNamespace
from dataclasses import replace
from datetime import datetime,timezone
import pytest
from sqlalchemy import select,func
from src.annotation import SelectionContext, BehaviourEventDraft, MultiSubjectEventDraft
from src.database.connection import SessionLocal
from src.database.models import BehaviouralEvent,Track,Subject
from src.database.repositories import ProjectRepository,VideoRepository,SubjectRepository,TrackRepository,BehaviourCategoryRepository
from src.services import AnnotationSelectionService,StaleAnnotationSelection,BehaviourRevisionService,InvalidAnnotationError,EntityNotFoundError

@pytest.fixture
def lab():
    with SessionLocal() as s:
        try:
            p=ProjectRepository(s).create("Selection test")
            v=VideoRepository(s).create(p.id,"one.mp4","one.mp4",30,320,240,25)
            v2=VideoRepository(s).create(p.id,"two.mp4","two.mp4",30,320,240,25)
            other=ProjectRepository(s).create("Other project")
            foreign=VideoRepository(s).create(other.id,"other.mp4","other.mp4",30,320,240,25)
            a,b,c=[SubjectRepository(s).create(p.id,x) for x in ("A","B","C")]
            outsider=SubjectRepository(s).create(other.id,"A")
            repo=TrackRepository(s)
            t=repo.create(v.id,"TA",0,10,subject_id=a.id)
            u=repo.create(v.id,"TU",5,15)
            later=repo.create(v.id,"TL",12,20,subject_id=b.id)
            other_track=repo.create(v2.id,"TA",0,10,subject_id=a.id)
            archived=repo.create(v.id,"TX",0,10,subject_id=c.id)
            archived.is_active=False; archived.archived_at=datetime.now(timezone.utc);archived.archive_reason="Archived"
            c.is_active=False;c.archived_at=datetime.now(timezone.utc);c.archive_reason="Archived"
            s.flush()
            category=BehaviourCategoryRepository(s).create(p.id,"WALK","Walking")
            yield SimpleNamespace(s=s,p=p,v=v,v2=v2,other=other,foreign=foreign,a=a,b=b,c=c,outsider=outsider,
                                  t=t,u=u,later=later,other_track=other_track,category=category,
                                  service=AnnotationSelectionService(s))
        finally:
            s.rollback()

def cat(lab,time=5):
    return lab.service.catalog(SelectionContext(lab.p.id,lab.v.id,time))

def test_scope_and_current_interval(lab):
    c=cat(lab)
    assert [s.subject_id for s in c.subjects]==[lab.a.id,lab.b.id]
    assert [t.track_id for t in c.tracks]==[lab.t.id,lab.u.id]
    assert [t.track_id for t in cat(lab,10).tracks]==[lab.t.id,lab.u.id]
    assert {t.track_id for t in cat(lab,12).tracks}=={lab.u.id,lab.later.id}
    with pytest.raises(EntityNotFoundError):
        lab.service.catalog(SelectionContext(lab.p.id,lab.foreign.id,5))

def test_active_track_with_archived_link_excluded(lab):
    lab.a.is_active=False;lab.a.archived_at=datetime.now(timezone.utc);lab.a.archive_reason="Archived";lab.s.flush()
    c=cat(lab)
    assert lab.t.id not in {t.track_id for t in c.tracks}
    assert lab.a.id not in {s.subject_id for s in c.subjects}

def test_selection_read_only(lab):
    c=cat(lab); token=c.select_track(lab.u.id)
    assert lab.service.resolve(token)==token
    assert lab.s.get(Track,lab.u.id).subject_id is None
    assert lab.s.scalar(select(func.count()).select_from(BehaviouralEvent).where(BehaviouralEvent.video_id==lab.v.id))==0

def test_stale_subject_revision(lab):
    token=cat(lab).select_track(lab.t.id)
    lab.a.subject_code="Renamed";lab.a.revision+=1;lab.s.flush()
    with pytest.raises(StaleAnnotationSelection): lab.service.resolve(token)

def test_stale_track_assignment(lab):
    token=cat(lab).select_track(lab.u.id)
    TrackRepository(lab.s).assign_subject(lab.u.id,lab.b.id)
    with pytest.raises(StaleAnnotationSelection): lab.service.resolve(token)

def test_stale_track_revision(lab):
    token=cat(lab).select_track(lab.t.id)
    lab.t.revision+=1;lab.s.flush()
    with pytest.raises(StaleAnnotationSelection): lab.service.resolve(token)

def test_forged_scope_and_interval_rejected(lab):
    token=cat(lab).select_track(lab.t.id)
    forged=replace(token,context=SelectionContext(lab.p.id,lab.v2.id,5))
    with pytest.raises(StaleAnnotationSelection): lab.service.resolve(forged)
    with pytest.raises(InvalidAnnotationError,match="outside selected track"):
        lab.service.resolve(token,start_time=4,end_time=11)
    with pytest.raises(InvalidAnnotationError):
        lab.service.resolve(token,start_time=4)
    with pytest.raises(InvalidAnnotationError):
        cat(lab,31)

def test_participants_staleness(lab):
    token=cat(lab).select_participants([lab.a.id,lab.b.id])
    lab.b.is_active=False;lab.b.archived_at=datetime.now(timezone.utc);lab.b.archive_reason="Archived";lab.s.flush()
    with pytest.raises(StaleAnnotationSelection): lab.service.resolve(token)

def test_selection_handoff_to_managed_event(lab):
    token=lab.service.resolve(cat(lab).select_track(lab.t.id),start_time=2,end_time=8,for_write=True)
    d=BehaviourEventDraft(lab.p.id,lab.v.id,lab.category.id,2,8,subject_id=token.subject_id,track_id=token.track_id)
    rev=BehaviourRevisionService(lab.s)
    entry=rev.submit(d,actor="R",reason="Observed")
    assert entry.after["subject_id"]==lab.a.id and entry.after["track_id"]==lab.t.id
    assert entry.after["validation_status"]=="pending"
    assert not rev.is_training_eligible(lab.p.id,lab.v.id,entry.event_id)

def test_multi_subject_handoff(lab):
    token=lab.service.resolve(cat(lab).select_participants([lab.b.id,lab.a.id]),for_write=True)
    d=MultiSubjectEventDraft(BehaviourEventDraft(lab.p.id,lab.v.id,lab.category.id,5,5),token.participant_ids)
    entry=BehaviourRevisionService(lab.s).submit(d,actor="R",reason="Observed")
    assert entry.after["participant_ids"]==sorted([lab.a.id,lab.b.id])
    assert entry.after["subject_id"] is None and entry.after["track_id"] is None
