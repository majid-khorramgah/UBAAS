from dataclasses import replace
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import pytest
from sqlalchemy import text, update, delete, select
from sqlalchemy.exc import DBAPIError
from alembic.migration import MigrationContext
from alembic.operations import Operations
from src.annotation import BehaviourEventDraft, MultiSubjectEventDraft, EthogramDefinition
from src.database.connection import SessionLocal
from src.database.models import BehaviouralEvent, BehaviourEventRevision, EventSubject
from src.database.repositories import SubjectRepository
from src.services import (BehaviourRevisionService, StaleBehaviourRevision, AnnotationService,
                          EthogramService, SegmentAssociationService)
from src.services.exceptions import InvalidAnnotationError, EntityNotFoundError
from test_annotation_service import create_test_data
from test_operational_event_service import obs, GROUP

META=dict(actor="researcher-01",reason="Observed in source video")

@pytest.fixture
def setup():
    with SessionLocal() as s:
        try:
            p,v,a,t,_=create_test_data(s)
            b=SubjectRepository(s).create(p.id,"S002")
            c=SubjectRepository(s).create(p.id,"S003")
            eth=EthogramService(s)
            spec=EthogramDefinition("WALKING","Walking","Visible steps","MOVEMENT","LOCOMOTION")
            walk=eth.create(p.id,spec)
            run=eth.create(p.id,replace(spec,code="RUN",name="Running"))
            phone=eth.create(p.id,replace(spec,code="PHONE",dimension="ACTIVITY",exclusive_group=None))
            yield s,p,v,a,b,c,t,walk,run,phone
        finally:
            s.rollback()

def draft(data,cat=None,**kw):
    _,p,v,a,b,c,t,walk,*_=data
    return BehaviourEventDraft(p.id,v.id,(cat or walk).id,kw.pop("start_time",1),kw.pop("end_time",3),
                               subject_id=kw.pop("subject_id",a.id),**kw)

def service(data): return BehaviourRevisionService(data[0])
def scope(data,entry): return (data[1].id,data[2].id,entry.event_id)
def submit(data,cat=None,**kw): return service(data).submit(draft(data,cat,**kw),**META)
def review(data,entry,decision="approved"):
    return service(data).review(*scope(data,entry),expected_revision=entry.revision,decision=decision,**META)
def correct(data,entry,d):
    return service(data).correct(*scope(data,entry),d,expected_revision=entry.revision,**META)
def history(data,entry): return service(data).history(*scope(data,entry))
def check_constraints(s): s.execute(text("SET CONSTRAINTS ALL IMMEDIATE")); s.execute(text("SET CONSTRAINTS ALL DEFERRED"))

def test_submit_review_correct_restore(setup):
    s=setup[0]; a=submit(setup); b=review(setup,a)
    c=correct(setup,b,replace(draft(setup),end_time=4,notes="corrected"))
    assert [a.revision,b.revision,c.revision]==[1,2,3]
    assert b.after["validation_status"]=="approved" and c.after["validation_status"]=="pending"
    assert c.before==b.after and c.after["end_time"]==4
    d=service(setup).restore(*scope(setup,c),1,expected_revision=3,**META)
    assert d.source_revision==1 and d.after["end_time"]==3 and d.after["validation_status"]=="pending"
    assert [r.action for r in history(setup,a)]==["submit","approve","correct","restore"]
    check_constraints(s)

def test_reject_then_correct(setup):
    a=submit(setup); b=review(setup,a,"rejected")
    assert b.after["validation_status"]=="rejected"
    c=correct(setup,b,draft(setup))
    assert c.after["validation_status"]=="pending"
    assert review(setup,c).after["validation_status"]=="approved"

def test_conflicts_and_independent_behaviour(setup):
    a=submit(setup); b=submit(setup,setup[-2]); phone=submit(setup,setup[-1])
    assert service(setup).validate(*scope(setup,b)).can_approve
    review(setup,a)
    with pytest.raises(InvalidAnnotationError,match="exclusive_overlap"):
        review(setup,b)
    assert len(history(setup,b))==1
    assert review(setup,phone).eligible_for_training
    check_constraints(setup[0])

def test_boundary_sequential(setup):
    review(setup,submit(setup))
    assert review(setup,submit(setup,setup[-2],start_time=3,end_time=5)).eligible_for_training

def test_stale_and_wrong_scope(setup):
    a=submit(setup); review(setup,a)
    with pytest.raises(StaleBehaviourRevision): correct(setup,a,draft(setup))
    with pytest.raises(EntityNotFoundError): service(setup).history(999999,setup[2].id,a.event_id)

@pytest.mark.parametrize("actor,reason", [("", "r"),("a"," "), (True,"r"),("a"*201,"r"),("a","\x00")])
def test_metadata(setup,actor,reason):
    with pytest.raises(InvalidAnnotationError): service(setup).submit(draft(setup),actor=actor,reason=reason)

def test_adopt_records_original_status(setup):
    s,p,v,a,*_=setup
    old=AnnotationService(s).create_event(v.id,setup[-3].id,1,3,subject_id=a.id)
    AnnotationService(s).review_event(old.id,"approved")
    entry=service(setup).adopt(p.id,v.id,old.id,**META)
    assert entry.before["validation_status"]=="approved" and entry.after["validation_status"]=="pending"
    assert entry.before["revision"]==0 and entry.revision==1
    check_constraints(s)

def test_shared_profile_and_membership_correction(setup):
    s,p,v,a,b,c,*_=setup
    social,group=EthogramService(s).install_social_group(p.id)
    d=draft(setup,social,subject_id=None)
    first=service(setup).submit(MultiSubjectEventDraft(d,(a.id,b.id),obs()),**META)
    approved=review(setup,first)
    changed=correct(setup,approved,MultiSubjectEventDraft(replace(d,behaviour_category_id=group.id),
                      (b.id,c.id),obs(GROUP)))
    assert changed.after["participant_ids"]==sorted([b.id,c.id])
    assert changed.before["participant_ids"]==sorted([a.id,b.id])
    assert changed.after["ethogram_snapshot"]["operational_profile"]=="GROUP_V1"
    assert changed.before["ethogram_snapshot"]["operational_profile"]=="SOCIAL_V1"
    restored=service(setup).restore(*scope(setup,changed),1,expected_revision=3,**META)
    assert restored.after["participant_ids"]==sorted([a.id,b.id])
    assert restored.after["ethogram_snapshot"]["operational_profile"]=="SOCIAL_V1"
    check_constraints(s)

def test_convert_shared_to_ordinary_and_back(setup):
    s,p,v,a,b,*_=setup
    first=service(setup).submit(MultiSubjectEventDraft(draft(setup,subject_id=None),(a.id,b.id)),**META)
    second=correct(setup,first,draft(setup))
    assert second.after["participant_ids"]==[] and not second.after["is_multi_subject"]
    third=service(setup).restore(*scope(setup,second),1,expected_revision=2,**META)
    assert third.after["is_multi_subject"] and len(third.after["participant_ids"])==2
    check_constraints(s)

def test_reviewed_segment_retiming(setup):
    s,p,v,*_=setup
    seg=SegmentAssociationService(s).create_segment(p.id,v.id,"Square",0,10)
    first=review(setup,submit(setup,segment_id=seg.segment_id))
    second=correct(setup,first,draft(setup,start_time=12,end_time=15,segment_id=None))
    assert second.before["segment_snapshot"]["location_name"]=="Square"
    assert second.after["segment_snapshot"] is None
    check_constraints(s)

def test_failed_correction_atomic(setup):
    a=review(setup,submit(setup))
    with pytest.raises(InvalidAnnotationError):
        correct(setup,a,draft(setup,end_time=121))
    assert len(history(setup,a))==2
    assert history(setup,a)[-1].after==a.after

@pytest.mark.parametrize("operation",["event_update","event_delete","journal_update","journal_delete","membership"])
def test_direct_mutation_blocked(setup,operation):
    s,p,v,a,b,c,*_=setup
    first=service(setup).submit(MultiSubjectEventDraft(draft(setup,subject_id=None),(a.id,b.id)),**META)
    eid=first.event_id
    statements={
        "event_update":update(BehaviouralEvent).where(BehaviouralEvent.id==eid).values(notes="bypass"),
        "event_delete":delete(BehaviouralEvent).where(BehaviouralEvent.id==eid),
        "journal_update":update(BehaviourEventRevision).where(BehaviourEventRevision.event_id==eid).values(actor="bypass"),
        "journal_delete":delete(BehaviourEventRevision).where(BehaviourEventRevision.event_id==eid),
        "membership":delete(EventSubject).where(EventSubject.event_id==eid,EventSubject.subject_id==a.id)}
    with pytest.raises(DBAPIError):
        with s.begin_nested(): s.execute(statements[operation])
    check_constraints(s)

def test_deferred_integrity_rejects_missing_journal(setup):
    s=setup[0]; first=submit(setup)
    with pytest.raises(DBAPIError,match="no matching journal"):
        with s.begin_nested():
            s.execute(text("SELECT set_config('ubaas.annotation_revision_event', :v, true)"),{"v":str(first.event_id)})
            s.execute(update(BehaviouralEvent).where(BehaviouralEvent.id==first.event_id).values(notes="bad"))
            check_constraints(s)
    assert history(setup,first)[0].after==first.after

def test_legacy_api_cannot_edit_managed(setup):
    s=setup[0]; first=submit(setup)
    with pytest.raises(DBAPIError,match="audited revision"):
        with s.begin_nested(): AnnotationService(s).review_event(first.event_id,"approved")
    assert len(history(setup,first))==1

def test_history_return_is_detached(setup):
    first=submit(setup)
    first.after["notes"]="not saved"
    assert history(setup,first)[0].after["notes"] is None

def test_downgrade_refuses_history(setup):
    s=setup[0]; submit(setup)
    path=next(Path("alembic/versions").glob("1270*.py"))
    spec=spec_from_file_location("migration127_test",path)
    mod=module_from_spec(spec); spec.loader.exec_module(mod)
    with pytest.raises(DBAPIError,match="Annotation revision history prevents downgrade"):
        with s.begin_nested():
            with Operations.context(MigrationContext.configure(s.connection())): mod.downgrade()

def test_current_approval_gate(setup):
    a=submit(setup)
    assert not service(setup).is_training_eligible(*scope(setup,a))
    b=review(setup,a)
    assert service(setup).is_training_eligible(*scope(setup,a))
    c=correct(setup,b,replace(draft(setup),notes="recheck"))
    assert not service(setup).is_training_eligible(*scope(setup,a))
    assert service(setup).current(*scope(setup,a)).revision==c.revision

def test_invalid_restore_version(setup):
    a=submit(setup)
    with pytest.raises(InvalidAnnotationError):
        service(setup).restore(*scope(setup,a),1,expected_revision="2",**META)

def test_invalid_segment_correction_returns_service_error(setup):
    s,p,v,*_=setup
    seg=SegmentAssociationService(s).create_segment(p.id,v.id,"Square",0,10)
    a=submit(setup)
    with pytest.raises(InvalidAnnotationError,match="segment"):
        correct(setup,a,draft(setup,start_time=12,end_time=15,segment_id=seg.segment_id))
    assert len(history(setup,a))==1
