"""Domain, real PostgreSQL and offscreen Qt metadata-only edit tests."""
from dataclasses import replace
import pytest
from src.annotation import (NotesPatch,ConfidencePatch,MetadataEdit,FieldOperation as Op,
    ConfidenceFilter as Filter,EventEditTarget,BehaviourDomainError,MAX_NOTE_LENGTH,
    changed_values,filter_confidence,OperationalProfile)
from src.services import EventMetadataService,StaleBehaviourRevision,EntityNotFoundError
from scripts.demo_event_metadata import synthetic_metadata
from src.gui.event_metadata_editor import EventMetadataEditorPanel
from test_behaviour_annotation_integration import lab,draft,shared_draft,review,scope,META


@pytest.mark.parametrize("value",[None,""," ","bad\x00","\ud800","x"*(MAX_NOTE_LENGTH+1),123])
def test_bad_notes(value):
    with pytest.raises(BehaviourDomainError):NotesPatch(Op.SET,value)


@pytest.mark.parametrize("value",[None,True,False,-.1,1.1,float("nan"),float("inf"),"0.5",10**1000])
def test_bad_confidence(value):
    with pytest.raises(BehaviourDomainError):ConfidencePatch(Op.SET,value)


def test_patches_keep_set_clear():
    assert NotesPatch().apply("note")=="note"
    assert NotesPatch(Op.CLEAR).apply("note") is None
    assert NotesPatch(Op.SET,"  فارسی\n第二行  ").apply(None)=="  فارسی\n第二行  "
    assert ConfidencePatch(Op.SET,0).apply(None)==0
    assert ConfidencePatch(Op.SET,1).apply(None)==1
    assert ConfidencePatch(Op.CLEAR).apply(0) is None


@pytest.mark.parametrize("op",[Op.KEEP,Op.CLEAR])
def test_no_value_on_keep_clear(op):
    with pytest.raises(BehaviourDomainError):NotesPatch(op,"note")
    with pytest.raises(BehaviourDomainError):ConfidencePatch(op,0)


def test_explicit_and_noop():
    t=EventEditTarget(1,1,1,1)
    with pytest.raises(BehaviourDomainError):MetadataEdit(t,"R","Reason")
    edit=MetadataEdit(t,"R","Reason",NotesPatch(Op.SET,"note"))
    with pytest.raises(BehaviourDomainError):changed_values(edit,"note",.5)
    assert changed_values(edit,None,.5)==("note",.5)


@pytest.mark.parametrize("actor,reason",[("","R"),("R"," "),("R","x\x00"),("R","\ud800")])
def test_actor_reason(actor,reason):
    with pytest.raises(BehaviourDomainError):MetadataEdit(EventEditTarget(1,1,1,1),actor,reason,NotesPatch(Op.CLEAR))


def test_filter_zero_and_missing():
    entries=synthetic_metadata()
    assert [e.target.event_id for e in filter_confidence(entries,Filter.UNRATED)]==[3]
    assert [e.target.event_id for e in filter_confidence(entries,Filter.BELOW,.5)]==[2,4]
    assert [e.target.event_id for e in filter_confidence(entries,Filter.AT_OR_ABOVE,.35)]==[1,2]
    assert len(filter_confidence(entries))==4
    with pytest.raises(BehaviourDomainError):filter_confidence(entries,Filter.BELOW,None)
    with pytest.raises(BehaviourDomainError):filter_confidence(entries,Filter.BELOW,2)


def request(lab,e,notes=NotesPatch(),confidence=ConfidencePatch()):
    return MetadataEdit(EventEditTarget(lab.p.id,lab.v.id,e.event_id,e.revision),"R","Checked observation",notes,confidence)


def test_metadata_only_reopens_and_preserves_everything(lab):
    e=review(lab,lab.rev.submit(draft(lab,lab.walk,2,8,track_id=lab.track.id,notes="old",confidence=.6),**META))
    svc=EventMetadataService(lab.s)
    changed=svc.save(request(lab,e,NotesPatch(Op.SET,"یادداشت\nnew"),ConfidencePatch(Op.SET,0)))
    assert changed.before==e.after and changed.revision==e.revision+1
    assert changed.after["notes"]=="یادداشت\nnew" and changed.after["confidence"]==0
    assert changed.after["validation_status"]=="pending" and changed.action=="correct"
    for key in e.after:
        if key not in {"notes","confidence","revision","validation_status"}:assert changed.after[key]==e.after[key]
    assert not lab.rev.is_training_eligible(*scope(lab,changed))
    assert svc.current(*scope(lab,changed)).confidence==0
    assert len(svc.history(*scope(lab,changed)))==3


def test_clear_independently(lab):
    svc=EventMetadataService(lab.s)
    e=lab.rev.submit(draft(lab,lab.phone,2,2,subject_id=lab.a.id,notes="x",confidence=0),**META)
    a=svc.save(request(lab,e,NotesPatch(Op.CLEAR)))
    assert a.after["notes"] is None and a.after["confidence"]==0
    b=svc.save(request(lab,a,confidence=ConfidencePatch(Op.CLEAR)))
    assert b.after["notes"] is None and b.after["confidence"] is None
    assert svc.list(lab.p.id,lab.v.id,mode=Filter.UNRATED)[0].target.event_id==e.event_id


def test_stale_and_noop(lab):
    svc=EventMetadataService(lab.s)
    e=lab.rev.submit(draft(lab,lab.phone,2,2,subject_id=lab.a.id,notes="x"),**META)
    with pytest.raises(BehaviourDomainError):svc.save(request(lab,e,NotesPatch(Op.SET,"x")))
    req=request(lab,e,NotesPatch(Op.SET,"y"))
    saved=svc.save(req)
    with pytest.raises(StaleBehaviourRevision):svc.save(req)
    assert svc.current(*scope(lab,saved)).target.expected_revision==2


def test_historical_definition_preserved_after_archive(lab):
    svc=EventMetadataService(lab.s)
    e=review(lab,lab.rev.submit(draft(lab,lab.walk,2,8,subject_id=lab.a.id),**META))
    lab.eth.edit(lab.p.id,lab.walk.id,replace(lab.walk_spec,name="Updated",is_active=False),expected_version=1)
    updated=svc.save(request(lab,e,NotesPatch(Op.SET,"Historical note")))
    assert updated.after["ethogram_snapshot"]==e.after["ethogram_snapshot"]
    assert updated.after["validation_status"]=="pending"


def test_operational_shared_preserved(lab):
    svc=EventMetadataService(lab.s)
    e=lab.rev.submit(shared_draft(lab,lab.group,2,8,(lab.a,lab.b),OperationalProfile.GROUP_V1),**META)
    updated=svc.save(request(lab,e,confidence=ConfidencePatch(Op.SET,.45)))
    assert updated.after["participant_ids"]==e.after["participant_ids"]
    assert updated.after["ethogram_snapshot"]==e.after["ethogram_snapshot"]
    assert updated.after["segment_snapshot"]==e.after["segment_snapshot"]


def test_wrong_scope_and_legacy(lab):
    from src.services import AnnotationService
    from src.database.repositories import ProjectRepository
    svc=EventMetadataService(lab.s)
    legacy=AnnotationService(lab.s).create_event(lab.v.id,lab.phone.id,2,3,subject_id=lab.a.id)
    assert not svc.list(lab.p.id,lab.v.id)
    e=lab.rev.submit(draft(lab,lab.phone,2,3,subject_id=lab.a.id),**META)
    p=ProjectRepository(lab.s).create("Another project")
    with pytest.raises(EntityNotFoundError):
        svc.save(replace(request(lab,e,NotesPatch(Op.SET,"x")),target=EventEditTarget(p.id,lab.v.id,e.event_id,e.revision)))


def test_rejected_reopens(lab):
    svc=EventMetadataService(lab.s)
    e=review(lab,lab.rev.submit(draft(lab,lab.phone,2,3,subject_id=lab.a.id),**META),"rejected")
    assert svc.save(request(lab,e,confidence=ConfidencePatch(Op.SET,1))).after["validation_status"]=="pending"


def test_transaction_rollback(lab):
    svc=EventMetadataService(lab.s)
    e=lab.rev.submit(draft(lab,lab.phone,2,3,subject_id=lab.a.id),**META)
    with pytest.raises(RuntimeError):
        with lab.s.begin_nested():
            svc.save(request(lab,e,NotesPatch(Op.SET,"Temporary")))
            raise RuntimeError("Rollback")
    assert svc.current(*scope(lab,e)).notes is None
    assert len(svc.history(*scope(lab,e)))==1


@pytest.fixture
def panel(qtbot):
    p=EventMetadataEditorPanel();qtbot.addWidget(p);p.set_snapshots((1,1),synthetic_metadata());p.show()
    p.picker.setCurrentIndex(1);p.actor.setText("R");p.reason.setText("Observed")
    return p


def test_qt_keep_is_readonly(panel):
    assert panel.notes.isReadOnly() and panel.confidence.isReadOnly() and not panel.save_button.isEnabled()


def test_qt_confidence_zero_vs_clear(panel):
    panel.confidence_op.setCurrentIndex(1);panel.confidence.setText("0")
    assert panel.request().confidence.value==0
    panel.confidence_op.setCurrentIndex(2)
    assert panel.request().confidence.operation is Op.CLEAR and panel.request().confidence.value is None


def test_qt_unicode_notes_save(panel,qtbot):
    panel.notes_op.setCurrentIndex(1);panel.notes.setPlainText("فارسی\nnew")
    with qtbot.waitSignal(panel.save_requested,timeout=1000) as signal:panel.save_button.click()
    assert signal.args[0].notes.value=="فارسی\nnew"
    assert panel.busy and not panel.save_button.isEnabled() and not panel.picker.isEnabled()
    panel.save_failed("Conflict");assert panel.save_button.isEnabled()


def test_qt_validation_and_filter(panel):
    panel.confidence_op.setCurrentIndex(1);panel.confidence.setText("nan")
    assert not panel.save_button.isEnabled()
    panel.filter.setCurrentIndex(1)
    assert panel.picker.count()==2 and panel.selected is None
    panel.picker.setCurrentIndex(1);assert panel.selected.confidence is None


def test_qt_refresh_resets_and_scope(panel):
    panel.saved(synthetic_metadata());assert panel.selected is None and not panel.save_button.isEnabled()
    with pytest.raises(ValueError):panel.set_snapshots((2,2),synthetic_metadata())


def test_max_note_length():
    n="ی"*MAX_NOTE_LENGTH
    assert NotesPatch(Op.SET,n).apply(None)==n


def test_new_managed_notes_validation(lab):
    with pytest.raises(BehaviourDomainError):
        lab.rev.submit(draft(lab,lab.walk,2,8,track_id=lab.track.id,notes=" "),**META)
    assert not EventMetadataService(lab.s).list(lab.p.id,lab.v.id)


def test_legacy_long_note_keep_on_timeline_and_metadata(lab):
    from src.services import AnnotationService,TimelineService
    from src.annotation import TimelineEdit,TimelineOperation
    original="x"*(MAX_NOTE_LENGTH+1)
    legacy=AnnotationService(lab.s).create_event(lab.v.id,lab.walk.id,2,8,
        track_id=lab.track.id,subject_id=lab.a.id,notes=original)
    e=lab.rev.adopt(lab.p.id,lab.v.id,legacy.id,**META)
    moved=TimelineService(lab.s).apply(TimelineEdit(EventEditTarget(lab.p.id,lab.v.id,e.event_id,e.revision),
        TimelineOperation.MOVE,3,"R","Move only"))
    assert moved.after["notes"]==original
    svc=EventMetadataService(lab.s)
    rated=svc.save(request(lab,moved,confidence=ConfidencePatch(Op.SET,.5)))
    assert rated.after["notes"]==original
    cleared=svc.save(request(lab,rated,NotesPatch(Op.CLEAR)))
    assert cleared.after["notes"] is None


def test_changed_notes_in_full_correction_rejected(lab):
    e=lab.rev.submit(draft(lab,lab.phone,2,3,subject_id=lab.a.id,notes="valid"),**META)
    with pytest.raises(BehaviourDomainError):
        lab.rev.correct(*scope(lab,e),draft(lab,lab.phone,2,3,subject_id=lab.a.id,
            notes="x"*(MAX_NOTE_LENGTH+1)),expected_revision=e.revision,**META)
    assert lab.rev.current(*scope(lab,e)).after==e.after
