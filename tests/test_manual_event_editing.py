"""Domain, real PostgreSQL and offscreen Qt manual-event integration tests."""
from dataclasses import replace
from types import SimpleNamespace
import pytest
from src.annotation import (ManualEventRequest,EventCategoryChoice,EventKind,EventEditTarget,
                            BehaviourDomainError,OperationalEvidence,EvidenceCue)
from src.services import ManualEventService,BehaviourRevisionService,StaleBehaviourRevision,StaleEventCategory,StaleAnnotationSelection,InvalidAnnotationError
from scripts.demo_annotation_selection import synthetic_catalog
from src.gui.event_editor import EventEditorPanel
from test_annotation_selection_service import lab,cat


@pytest.fixture
def request0():
    return ManualEventRequest(synthetic_catalog(5).select_subject(1),EventCategoryChoice(1,1,"WALK","Walking"),
                              EventKind.DURATION,2,6,"R","Observation")


@pytest.mark.parametrize("changes",[
    dict(kind=EventKind.INSTANTANEOUS),dict(end_time=2),dict(start_time=-1),
    dict(end_time=float("nan")),dict(actor=" "),dict(reason=""),dict(confidence=1.1),
    dict(segment_id=1),dict(notes="bad\x00"),dict(target=EventEditTarget(2,1,1,1)),
    dict(selection=None),dict(category=None),dict(kind="duration")])
def test_invalid_requests(request0,changes):
    with pytest.raises(BehaviourDomainError):replace(request0,**changes)


def test_draft_conversion(request0):
    assert request0.to_draft().subject_id==1
    token=synthetic_catalog(5).select_track(103)
    assert replace(request0,selection=token).to_draft().track_id==103
    multi=replace(request0,selection=synthetic_catalog(5).select_participants([2,1])).to_draft()
    assert multi.participant_ids==(1,2)


def test_operational_semantics(request0):
    group=EventCategoryChoice(2,1,"GROUP","Group",None,"GROUP_V1")
    evidence=OperationalEvidence("GROUP_V1",(EvidenceCue.COORDINATED_MOVEMENT,),"Coordinated movement")
    with pytest.raises(BehaviourDomainError):replace(request0,category=group,evidence=evidence)
    shared=replace(request0,selection=synthetic_catalog(5).select_participants([1,2]),category=group,evidence=evidence)
    assert shared.to_draft().operational_evidence==evidence
    with pytest.raises(BehaviourDomainError):replace(shared,kind=EventKind.INSTANTANEOUS,end_time=2)


def db_request(lab,token=None,**changes):
    service=ManualEventService(lab.s)
    token=token or cat(lab).select_track(lab.t.id)
    data=dict(selection=token,category=service.categories(token.context)[0],kind=EventKind.DURATION,
              start_time=2,end_time=8,actor="R",reason="Observed")
    data.update(changes)
    return ManualEventRequest(**data)


def target(lab,entry):
    return EventEditTarget(lab.p.id,lab.v.id,entry.event_id,entry.revision)


def test_submit_edit_reopen(lab):
    svc=ManualEventService(lab.s); req=db_request(lab)
    e=svc.save(req)
    assert e.revision==1 and e.after["validation_status"]=="pending"
    assert e.after["track_id"]==lab.t.id and e.after["subject_id"]==lab.a.id
    rev=BehaviourRevisionService(lab.s)
    approved=rev.review(lab.p.id,lab.v.id,e.event_id,expected_revision=1,decision="approved",actor="R",reason="Checked")
    edited=svc.save(replace(req,target=target(lab,approved),end_time=7,notes="corrected"))
    assert edited.revision==3 and edited.before["validation_status"]=="approved"
    assert edited.after["validation_status"]=="pending" and edited.after["notes"]=="corrected"
    assert not rev.is_training_eligible(lab.p.id,lab.v.id,e.event_id)
    assert [r.action for r in rev.history(lab.p.id,lab.v.id,e.event_id)]==["submit","approve","correct"]


def test_repeated_and_concurrent_events(lab):
    svc=ManualEventService(lab.s);r=db_request(lab)
    a=svc.save(r);b=svc.save(replace(r,start_time=4,end_time=9))
    c=svc.save(replace(r,kind=EventKind.INSTANTANEOUS,start_time=5,end_time=5))
    assert len({a.event_id,b.event_id,c.event_id})==3
    assert len(svc.events(lab.p.id,lab.v.id))==3
    assert not svc.events(lab.p.id,lab.v2.id)


def test_edit_identity_switch(lab):
    svc=ManualEventService(lab.s)
    e=svc.save(db_request(lab))
    req=db_request(lab,cat(lab).select_track(lab.u.id),start_time=5,end_time=10,target=target(lab,e))
    changed=svc.save(req)
    assert changed.after["track_id"]==lab.u.id and changed.after["subject_id"] is None
    multi=svc.save(db_request(lab,cat(lab).select_participants([lab.a.id,lab.b.id]),target=target(lab,changed)))
    assert multi.after["participant_ids"]==sorted([lab.a.id,lab.b.id])
    assert multi.after["track_id"] is None


def test_stale_edit(lab):
    svc=ManualEventService(lab.s);req=db_request(lab);e=svc.save(req)
    edit=replace(req,target=target(lab,e))
    svc.save(edit)
    with pytest.raises(StaleBehaviourRevision):svc.save(edit)
    assert svc.events(lab.p.id,lab.v.id)[0].revision==2


def test_stale_definition(lab):
    svc=ManualEventService(lab.s);req=db_request(lab)
    lab.category.name="Changed";lab.category.definition_version+=1;lab.s.flush()
    with pytest.raises(StaleEventCategory):svc.save(req)
    assert not svc.events(lab.p.id,lab.v.id)


def test_stale_identity(lab):
    svc=ManualEventService(lab.s);req=db_request(lab)
    lab.t.revision+=1;lab.s.flush()
    with pytest.raises(StaleAnnotationSelection):svc.save(req)
    assert not svc.events(lab.p.id,lab.v.id)


def test_outside_track_and_failed_edit_atomic(lab):
    svc=ManualEventService(lab.s);req=db_request(lab);e=svc.save(req)
    with pytest.raises(InvalidAnnotationError):
        svc.save(replace(req,target=target(lab,e),end_time=11))
    assert svc.events(lab.p.id,lab.v.id)[0].revision==1


def test_unassigned_segment(lab):
    svc=ManualEventService(lab.s)
    entry=svc.save(db_request(lab,auto_associate_segment=False))
    assert entry.after["segment_id"] is None


def test_legacy_not_adopted(lab):
    from src.services import AnnotationService
    svc=ManualEventService(lab.s)
    # Legacy creation is separate from the managed editor.
    e=AnnotationService(lab.s).create_event(lab.v.id,lab.category.id,2,3,subject_id=lab.a.id)
    assert not svc.events(lab.p.id,lab.v.id)


@pytest.fixture
def editor(qtbot):
    panel=EventEditorPanel();qtbot.addWidget(panel)
    catalog=synthetic_catalog(5)
    panel.set_context(catalog.context,(EventCategoryChoice(1,1,"WALK","Walking"),),((1,"Location"),))
    panel.set_selection(catalog.select_subject(1));panel.category.setCurrentIndex(1)
    panel.actor.setText("R");panel.reason.setText("Observed")
    return panel


def test_qt_submit_and_busy(editor,qtbot):
    with qtbot.waitSignal(editor.save_requested,timeout=1000) as signal:editor.save_button.click()
    req=signal.args[0]
    assert req.kind is EventKind.INSTANTANEOUS and req.start_time==5
    assert not editor.save_button.isEnabled()
    editor.save_failed("Conflict");assert editor.save_button.isEnabled()


def test_qt_duration(editor):
    editor.kind.setCurrentIndex(1);editor.end.setText("9")
    assert editor.request().end_time==9
    editor.end.setText("5")
    with pytest.raises(BehaviourDomainError):editor.request()


def test_qt_scope_reset(editor):
    editor.set_context(synthetic_catalog(8).context,(),())
    assert editor.selection is None and not editor.save_button.isEnabled()


def test_qt_edit_loaded(editor):
    entry=SimpleNamespace(event_id=1,revision=2,after=dict(project_id=1,video_id=1,
        validation_status="approved",start_time=2.125,end_time=3.5,notes="a\nb",confidence=.6,
        segment_id=1,ethogram_snapshot={"definition_version":1},behaviour_category_id=1,
        subject_id=1,track_id=None,participant_ids=[]))
    editor.load_event(entry)
    assert editor.selection is None and not editor.save_button.isEnabled()
    editor.set_selection(synthetic_catalog(5).select_subject(1));editor.reason.setText("Correct")
    r=editor.request()
    assert r.target.expected_revision==2 and r.start_time==2.125 and r.notes=="a\nb"
    assert r.segment_id==1 and not r.auto_associate_segment


def test_qt_changed_definition_requires_choice(editor):
    entry=SimpleNamespace(event_id=1,revision=2,after=dict(project_id=1,video_id=1,
        validation_status="pending",start_time=2,end_time=3,notes=None,confidence=None,
        segment_id=None,ethogram_snapshot={"definition_version":99},behaviour_category_id=1,
        subject_id=1,track_id=None,participant_ids=[]))
    editor.load_event(entry)
    assert editor.category.currentIndex()==0
