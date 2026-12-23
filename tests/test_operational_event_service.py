"""Real PostgreSQL integration; transactions are rolled back unless stated."""
from dataclasses import replace
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import pytest
from sqlalchemy import select, update, func
from sqlalchemy.exc import IntegrityError, DBAPIError
from alembic.migration import MigrationContext
from alembic.operations import Operations

from src.annotation import (BehaviourEventDraft, MultiSubjectEventDraft, OperationalEvidence,
                            OperationalProfile, EvidenceCue, social_group_definitions, overlaps)
from src.database.connection import SessionLocal
from src.database.models import BehaviouralEvent, BehaviourCategory
from src.database.repositories import BehaviouralEventRepository, BehaviourCategoryRepository, SubjectRepository, ProjectRepository
from src.services import AnnotationService, BehaviourDomainService, EthogramService, MultiSubjectEventService
from src.services.exceptions import InvalidAnnotationError
from test_annotation_service import create_test_data

SOCIAL = OperationalProfile.SOCIAL_V1
GROUP = OperationalProfile.GROUP_V1


def obs(profile=SOCIAL):
    cue = EvidenceCue.GESTURE_AND_RESPONSE if profile is SOCIAL else EvidenceCue.COORDINATED_MOVEMENT
    return OperationalEvidence(profile, (cue,),
        "A visibly gestures and B responds" if profile is SOCIAL else "A and B coordinate movement")


@pytest.fixture
def setup():
    with SessionLocal() as session:
        try:
            project, video, a, track, walk = create_test_data(session)
            b = SubjectRepository(session).create(project.id, "S002")
            yield session, project, video, a, b, track, walk
        finally:
            session.rollback()


def submit(data, category, start=1, end=3, evidence=None):
    session, project, video, a, b, *_ = data
    event = BehaviourEventDraft(project.id,video.id,category.id,start,end)
    return MultiSubjectEventService(session).submit(MultiSubjectEventDraft(event,(a.id,b.id),evidence))


def install(data):
    session,project,*_ = data
    return EthogramService(session).install_social_group(project.id)


def count_events(data):
    session,_,video,*_ = data
    return session.scalar(select(func.count()).select_from(BehaviouralEvent).where(BehaviouralEvent.video_id==video.id))


def test_install_idempotent_and_project_scoped(setup):
    session,project,*_ = setup
    social,group = install(setup)
    assert social.operational_profile == SOCIAL.value and group.operational_profile == GROUP.value
    assert social.id != group.id
    service = EthogramService(session)
    assert [r.id for r in service.install_social_group(project.id)] == [social.id,group.id]
    other = ProjectRepository(session).create("Second operational project")
    assert not set(r.id for r in service.install_social_group(other.id)).intersection((social.id,group.id))


def test_install_conflict_atomic_and_existing_preserved(setup):
    session,project,*_ = setup
    old = BehaviourCategoryRepository(session).create(project.id,"GROUP","Legacy group",definition="Previous study")
    with pytest.raises(ValueError,match="adopt explicitly"):
        install(setup)
    assert BehaviourCategoryRepository(session).get_by_code(project.id,"SOCIAL") is None
    assert old.definition=="Previous study" and old.operational_profile is None


def test_adopt_explicit_preserves_old_snapshot(setup):
    session,project,video,*_ = setup
    old = BehaviourCategoryRepository(session).create(project.id,"SOCIAL","Legacy social",definition="Prior protocol")
    legacy = submit(setup,old)
    service = EthogramService(session)
    spec = social_group_definitions()[0]
    with pytest.raises(ValueError,match="Stale"):
        service.edit(project.id,old.id,spec,expected_version=99)
    service.edit(project.id,old.id,spec,expected_version=old.definition_version)
    assert old.definition_version==2
    new = submit(setup,old,evidence=obs())
    old_record = session.get(BehaviouralEvent,legacy.event_id).ethogram_snapshot
    new_record = session.get(BehaviouralEvent,new.event_id).ethogram_snapshot
    assert old_record["definition"]=="Prior protocol"
    assert "operational_profile" not in old_record
    assert new_record["operational_profile"]==SOCIAL.value
    assert new_record["definition_version"]==2
    assert MultiSubjectEventService(session).get(project.id,video.id,legacy.event_id).operational_evidence is None
    with pytest.raises(ValueError,match="cannot be removed"):
        service.edit(project.id,old.id,replace(spec,operational_profile=None),expected_version=2)


def test_simultaneous_social_group_and_solo_behaviour(setup):
    session,project,video,a,b,track,walk=setup
    social,group=install(setup)
    interaction=submit(setup,social,2,4,obs())
    membership=submit(setup,group,1,6,obs(GROUP))
    solo=BehaviourDomainService(session).submit(BehaviourEventDraft.interval(project.id,video.id,walk.id,2,5,subject_id=a.id,track_id=track.id))
    assert overlaps(interaction.event.draft,membership.event.draft)
    assert overlaps(solo.draft,membership.event.draft)
    assert count_events(setup)==3
    assert interaction.participant_ids==membership.participant_ids
    assert interaction.operational_evidence.profile is SOCIAL
    assert membership.operational_evidence.profile is GROUP
    assert not interaction.eligible_for_training
    session.expire_all()
    service=MultiSubjectEventService(session)
    assert service.get(project.id,video.id,interaction.event_id)==interaction
    assert service.get(project.id,video.id,membership.event_id)==membership
    assert service.list_for_video(project.id,video.id)==(membership,interaction)
    assert service.list_for_subject(project.id,video.id,a.id)==(membership,interaction)


@pytest.mark.parametrize("which,profile", [(0,None),(1,None),(0,GROUP),(1,SOCIAL)])
def test_missing_or_mismatched_evidence_rolls_back(setup,which,profile):
    categories=install(setup)
    with pytest.raises(InvalidAnnotationError,match="evidence"):
        submit(setup,categories[which],evidence=None if profile is None else obs(profile))
    assert count_events(setup)==0


@pytest.mark.parametrize("which",[0,1])
@pytest.mark.parametrize("subject_link",[False,True])
def test_ordinary_submission_cannot_bypass_protocol(setup,which,subject_link):
    session,project,video,a,*_=setup
    cat=install(setup)[which]
    with pytest.raises(InvalidAnnotationError,match="multiple identified subjects"):
        AnnotationService(session).create_event(video.id,cat.id,1,3,subject_id=a.id if subject_link else None)
    assert count_events(setup)==0


def test_social_instant_group_positive_interval(setup):
    social,group=install(setup)
    instant=submit(setup,social,3,3,obs())
    assert instant.event.draft.duration==0
    with pytest.raises(InvalidAnnotationError,match="positive observed duration"):
        submit(setup,group,3,3,obs(GROUP))
    assert count_events(setup)==1


def test_group_cannot_be_inferred_from_legacy_code(setup):
    session,project,*_=setup
    legacy=BehaviourCategoryRepository(session).create(project.id,"GROUP","Legacy")
    with pytest.raises(InvalidAnnotationError,match="enabled operational profile"):
        submit(setup,legacy,evidence=obs(GROUP))
    assert count_events(setup)==0
    assert submit(setup,legacy).operational_evidence is None


def test_review_and_definition_edit_do_not_rewrite_evidence(setup):
    session,project,video,*_=setup
    social,_=install(setup)
    before=submit(setup,social,evidence=obs())
    EthogramService(session).edit(project.id,social.id,
        replace(social_group_definitions()[0],definition="Study-specific observable exchange instructions"),
        expected_version=1)
    AnnotationService(session).review_event(before.event_id,"approved","Researcher checked")
    record=session.get(BehaviouralEvent,before.event_id).ethogram_snapshot
    assert record["definition_version"]==1
    assert record["operational_evidence"]==obs().to_record()
    after=MultiSubjectEventService(session).get(project.id,video.id,before.event_id)
    assert after.eligible_for_training and after.operational_evidence==before.operational_evidence
    created=submit(setup,social,evidence=obs())
    assert session.get(BehaviouralEvent,created.event_id).ethogram_snapshot["definition_version"]==2


def test_existing_ordinary_event_cannot_reclassify_to_operational(setup):
    session,project,video,a,b,track,walk=setup
    social,_=install(setup)
    ordinary=AnnotationService(session).create_event(video.id,walk.id,1,2,subject_id=a.id)
    with pytest.raises(ValueError,match="multiple identified subjects"):
        BehaviouralEventRepository(session).update(ordinary.id,behaviour_category_id=social.id)
    assert ordinary.behaviour_category_id==walk.id


def test_archived_profile_not_reactivated(setup):
    session,project,*_=setup
    social,_=install(setup)
    EthogramService(session).edit(project.id,social.id,replace(social_group_definitions()[0],is_active=False),expected_version=1)
    assert install(setup)[0].is_active is False
    with pytest.raises(InvalidAnnotationError,match="Inactive"):
        submit(setup,social,evidence=obs())


@pytest.mark.parametrize("fields", [
    {"dimension":"WRONG"}, {"exclusive_group":"SHARED"}, {"code":"GROUP"}, {"operational_profile":"UNKNOWN"},
])
def test_database_rejects_invalid_category_profile(setup,fields):
    session,*_=setup
    social,_=install(setup)
    with pytest.raises(IntegrityError,match="ck_category_operational_profile"):
        with session.begin_nested():
            session.execute(update(BehaviourCategory).where(BehaviourCategory.id==social.id).values(**fields))


@pytest.mark.parametrize("mutation",["no_evidence","missing_cues","mismatch","no_observation","ordinary","zero_duration","unknown_profile"])
def test_database_rejects_invalid_event_snapshot_shape(setup,mutation):
    session,*_=setup
    _,group=install(setup)
    event=submit(setup,group,evidence=obs(GROUP))
    snapshot=dict(session.get(BehaviouralEvent,event.event_id).ethogram_snapshot)
    record=dict(snapshot["operational_evidence"])
    fields={}
    if mutation=="no_evidence": snapshot.pop("operational_evidence")
    elif mutation=="missing_cues": record["cues"]=[]; snapshot["operational_evidence"]=record
    elif mutation=="mismatch": record["profile"]=SOCIAL.value; snapshot["operational_evidence"]=record
    elif mutation=="no_observation": record["observation"]=""; snapshot["operational_evidence"]=record
    elif mutation=="ordinary": fields["is_multi_subject"]=False
    elif mutation=="zero_duration": fields["end_time"]=1
    else: snapshot["operational_profile"]="UNKNOWN"
    fields["ethogram_snapshot"]=snapshot
    with pytest.raises(IntegrityError,match="ck_event_operational_snapshot"):
        with session.begin_nested():
            session.execute(update(BehaviouralEvent).where(BehaviouralEvent.id==event.event_id).values(**fields))


def test_downgrade_refuses_activated_profiles(setup):
    session,*_=setup
    install(setup)
    path=Path(__file__).resolve().parents[1]/"alembic/versions/1250a1e00001_add_operational_profiles.py"
    spec=spec_from_file_location("ubaas125_migration",path)
    migration=module_from_spec(spec); spec.loader.exec_module(migration)
    with pytest.raises(DBAPIError,match="Operational profile history prevents downgrade"):
        with session.begin_nested():
            with Operations.context(MigrationContext.configure(session.connection())):
                migration.downgrade()


def test_database_rejects_missing_snapshot_for_activated_category(setup):
    from sqlalchemy import insert
    session,project,video,*_=setup
    social,_=install(setup)
    with pytest.raises(IntegrityError) as error:
        with session.begin_nested():
            session.execute(insert(BehaviouralEvent).values(
                project_id=project.id,video_id=video.id,behaviour_category_id=social.id,
                start_time=1,end_time=2,validation_status="pending",ethogram_snapshot=None))
    assert error.value.orig.diag.constraint_name == "ck_event_operational_binding"


def test_database_rejects_valid_shape_snapshot_replacement(setup):
    session,*_=setup
    social,_=install(setup)
    created=submit(setup,social,evidence=obs())
    snapshot=dict(session.get(BehaviouralEvent,created.event_id).ethogram_snapshot)
    snapshot["operational_evidence"]={**snapshot["operational_evidence"],"observation":"Rewritten evidence"}
    with pytest.raises(IntegrityError) as error:
        with session.begin_nested():
            session.execute(update(BehaviouralEvent).where(BehaviouralEvent.id==created.event_id).values(ethogram_snapshot=snapshot))
    assert error.value.orig.diag.constraint_name == "ck_event_operational_binding"


def test_legacy_event_can_still_be_reviewed_after_category_adoption(setup):
    session,project,video,*_=setup
    old=BehaviourCategoryRepository(session).create(project.id,"SOCIAL","Historical")
    legacy=submit(setup,old)
    EthogramService(session).edit(project.id,old.id,social_group_definitions()[0],expected_version=1)
    AnnotationService(session).review_event(legacy.event_id,"approved")
    restored=MultiSubjectEventService(session).get(project.id,video.id,legacy.event_id)
    assert restored.eligible_for_training and restored.operational_evidence is None


def test_install_command_preview_apply_and_conflict(capsys):
    import json
    from sqlalchemy import delete
    from src.database.models import Project
    from scripts.install_social_group_ethogram import main

    with SessionLocal() as session, session.begin():
        project_id=ProjectRepository(session).create("Phase 12.5 CLI test").id
        conflict_id=ProjectRepository(session).create("Phase 12.5 CLI conflict").id
        BehaviourCategoryRepository(session).create(conflict_id,"GROUP","Legacy group")
    try:
        args=["--project-id",str(project_id)]
        assert main(args)==0
        report=json.loads(capsys.readouterr().out)
        assert not report["applied"] and all(item["state"]=="missing" for item in report["categories"])
        assert main(args+["--apply"])==0
        report=json.loads(capsys.readouterr().out)
        assert report["applied"] and all(item["state"]=="enabled" for item in report["categories"])
        assert main(args)==0
        assert json.loads(capsys.readouterr().out)["categories"]==report["categories"]
        with pytest.raises(SystemExit) as exc:
            main(["--project-id",str(conflict_id),"--apply"])
        assert exc.value.code==2
        assert "adopt explicitly" in capsys.readouterr().err
        with SessionLocal() as session:
            assert BehaviourCategoryRepository(session).get_by_code(conflict_id,"SOCIAL") is None
    finally:
        with SessionLocal() as session, session.begin():
            session.execute(delete(Project).where(Project.id.in_([project_id,conflict_id])))
