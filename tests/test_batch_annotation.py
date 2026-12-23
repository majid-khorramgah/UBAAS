"""Domain, actual PostgreSQL and offscreen Qt batch and shortcut tests."""
from dataclasses import replace
import pytest
from PySide6.QtCore import Qt
from src.annotation import (BatchDraft,ShortcutBinding,ShortcutMap,EventCategoryChoice,
    EthogramDefinition,EthogramChange,BehaviourDomainError,EventKind,EventEditTarget,
    MAX_BATCH_SIZE,SelectionContext,OperationalEvidence,EvidenceCue)
from src.services import BatchAnnotationService,BatchAnnotationError,EditableEthogramService,ManualEventService,InvalidAnnotationError
from scripts.demo_annotation_selection import synthetic_catalog
from scripts.demo_batch_annotation import synthetic_rows
from src.gui.batch_editor import BatchEditorPanel
from src.gui.ethogram_editor import EthogramEditorPanel
from test_annotation_selection_service import lab,cat
from test_manual_event_editing import db_request,request0


def test_add_change_remove_clear(request0):
    b=BatchDraft(1,1)
    x=b.add(request0)
    y=x.change(0,replace(request0,end_time=7))
    assert not b.items and x.items==(request0,) and y.items[0].end_time==7
    assert not y.remove(0).items and not y.clear().items


def test_duplicate_rejected_but_overlap_allowed(request0):
    b=BatchDraft(1,1).add(request0)
    with pytest.raises(BehaviourDomainError):b.add(replace(request0,notes="different"))
    assert len(b.add(replace(request0,start_time=3)).items)==2


@pytest.mark.parametrize("index",[-1,1,True,"0"])
def test_bad_index(request0,index):
    b=BatchDraft(1,1).add(request0)
    with pytest.raises(BehaviourDomainError):b.remove(index)
    with pytest.raises(BehaviourDomainError):b.change(index,request0)


def test_scope_and_existing_edit_rejected(request0):
    with pytest.raises(BehaviourDomainError):BatchDraft(1,2).add(request0)
    with pytest.raises(BehaviourDomainError):BatchDraft(1,1).add(replace(request0,target=EventEditTarget(1,1,4,1)))


def test_limit(request0):
    reqs=tuple(replace(request0,start_time=i,end_time=i+1) for i in range(MAX_BATCH_SIZE))
    b=BatchDraft(1,1,reqs)
    with pytest.raises(BehaviourDomainError):b.add(replace(request0,start_time=200,end_time=201))


@pytest.mark.parametrize("key",["", "Ctrl+A","é","AA"," ",None])
def test_bad_keys(request0,key):
    with pytest.raises(BehaviourDomainError):ShortcutBinding(request0.category,key)


def test_key_normalization_and_collisions(request0):
    a=ShortcutBinding(request0.category,"w")
    b=ShortcutBinding(EventCategoryChoice(2,1,"RUN","Running"),"r")
    m=ShortcutMap(1,(a,b))
    assert m.lookup("W")==m.lookup("w")==request0.category
    assert m.lookup("Ctrl+W") is None
    with pytest.raises(BehaviourDomainError):ShortcutMap(1,(a,replace(b,key="W")))
    with pytest.raises(BehaviourDomainError):ShortcutMap(1,(a,replace(a,key="X")))


def test_ethogram_command_version(request0):
    spec=EthogramDefinition("WALK","Walking","Visible movement","ACTIVITY")
    with pytest.raises(BehaviourDomainError):EthogramChange(1,spec,1)
    with pytest.raises(BehaviourDomainError):EthogramChange(1,spec,None,1)


def db_batch(lab,*requests):return BatchDraft(lab.p.id,lab.v.id,requests)


def test_batch_pending_and_overlap(lab):
    a=db_request(lab);b=db_request(lab,cat(lab).select_participants([lab.a.id,lab.b.id]))
    c=replace(a,start_time=4,end_time=9)
    entries=BatchAnnotationService(lab.s).save(db_batch(lab,a,b,c))
    assert len({e.event_id for e in entries})==3
    assert all(e.revision==1 and e.after["validation_status"]=="pending" for e in entries)
    assert entries[1].after["participant_ids"]==sorted([lab.a.id,lab.b.id])


def test_batch_failure_rolls_back_first(lab):
    a=db_request(lab);b=replace(a,end_time=11)
    with pytest.raises(BatchAnnotationError) as err:BatchAnnotationService(lab.s).save(db_batch(lab,a,b))
    assert err.value.index==1
    assert not ManualEventService(lab.s).events(lab.p.id,lab.v.id)
    assert len(BatchAnnotationService(lab.s).save(db_batch(lab,a)))==1


def test_batch_stale_definition(lab):
    a=db_request(lab)
    lab.category.definition_version+=1;lab.s.flush()
    with pytest.raises(BatchAnnotationError) as err:BatchAnnotationService(lab.s).save(db_batch(lab,a))
    assert err.value.index==0
    assert not ManualEventService(lab.s).events(lab.p.id,lab.v.id)


def test_batch_stale_track(lab):
    a=db_request(lab);lab.t.revision+=1;lab.s.flush()
    with pytest.raises(BatchAnnotationError):BatchAnnotationService(lab.s).save(db_batch(lab,a))


def test_empty_batch(lab):
    with pytest.raises(InvalidAnnotationError):BatchAnnotationService(lab.s).save(db_batch(lab))


def test_ethogram_create_edit_archive_reactivate(lab):
    svc=EditableEthogramService(lab.s)
    spec=EthogramDefinition("READ","Reading","Visible reading","ACTIVITY",shortcut="r")
    r=svc.save(EthogramChange(lab.p.id,spec))
    assert svc.shortcuts(lab.p.id).lookup("R")==r.category
    updated=svc.save(EthogramChange(lab.p.id,replace(spec,name="Reading text",shortcut="T"),r.category.category_id,r.category.definition_version))
    assert updated.category.definition_version==2 and svc.shortcuts(lab.p.id).lookup("R") is None
    archived=svc.save(EthogramChange(lab.p.id,replace(spec,name="Reading text",shortcut="T",is_active=False),r.category.category_id,2))
    assert not archived.is_active and svc.shortcuts(lab.p.id).lookup("T") is None
    active=svc.save(EthogramChange(lab.p.id,replace(spec,name="Reading text",shortcut="T"),r.category.category_id,3))
    assert active.is_active and svc.shortcuts(lab.p.id).lookup("T")==active.category


def test_ethogram_duplicate_stale_and_scope(lab):
    svc=EditableEthogramService(lab.s)
    spec=EthogramDefinition("READ","Reading","Visible reading","ACTIVITY",shortcut="r")
    row=svc.save(EthogramChange(lab.p.id,spec))
    with pytest.raises(ValueError):svc.save(EthogramChange(lab.p.id,replace(spec,code="RUN")))
    with pytest.raises(ValueError):svc.save(EthogramChange(lab.p.id,spec,row.category.category_id,99))
    with pytest.raises(ValueError):svc.save(EthogramChange(lab.other.id,spec,row.category.category_id,1))
    assert svc.shortcuts(lab.p.id).lookup("R")==row.category


def test_archived_category_retains_old_event(lab):
    svc=EditableEthogramService(lab.s)
    spec=EthogramDefinition("READ","Reading","Visible reading","ACTIVITY",shortcut="r")
    row=svc.save(EthogramChange(lab.p.id,spec))
    req=db_request(lab,category=row.category)
    saved=BatchAnnotationService(lab.s).save(db_batch(lab,req))[0]
    svc.save(EthogramChange(lab.p.id,replace(spec,is_active=False),row.category.category_id,1))
    assert ManualEventService(lab.s).events(lab.p.id,lab.v.id)[0].after==saved.after
    with pytest.raises(BatchAnnotationError):BatchAnnotationService(lab.s).save(db_batch(lab,req))


@pytest.fixture
def panel(qtbot):
    p=BatchEditorPanel();qtbot.addWidget(p);p.resize(900,650)
    c=synthetic_catalog(5);rows=synthetic_rows()
    # Separate but equal detached choices, as with live catalogue reads.
    keys=ShortcutMap(1,tuple(ShortcutBinding(replace(r.category),r.shortcut) for r in rows if r.shortcut))
    p.set_context(c.context,tuple(r.category for r in rows),(),keys)
    p.set_selection(c.select_subject(1));p.editor.actor.setText("R");p.editor.reason.setText("Observed")
    p.show();return p


def test_qt_shortcut_and_queue(panel,qtbot):
    qtbot.keyClick(panel.pad,Qt.Key.Key_W)
    assert panel.editor.category.currentData().code=="WALK"
    qtbot.keyClick(panel.pad,Qt.Key.Key_Return)
    assert len(panel.batch.items)==1 and panel.editor.selection is None
    assert panel.editor.reason.text()=="" and panel.editor.observation.toPlainText()==""
    assert panel.save_button.isEnabled()


def test_qt_text_input_not_shortcut(panel,qtbot):
    panel.editor.actor.setFocus();qtbot.keyClicks(panel.editor.actor,"wp")
    assert panel.editor.category.currentData() is None


def test_qt_edit_remove(panel,qtbot):
    qtbot.keyClick(panel.pad,Qt.Key.Key_W);qtbot.keyClick(panel.pad,Qt.Key.Key_Return)
    panel.queue.setCurrentRow(0);panel.edit_button.click()
    assert panel.edit_index==0 and not panel.save_button.isEnabled()
    panel.set_selection(synthetic_catalog(5).select_subject(2));panel.editor.start.setText("6")
    panel.editor.save_button.click()
    assert panel.batch.items[0].selection.subject_id==2 and panel.batch.items[0].start_time==6
    panel.queue.setCurrentRow(0);panel.remove_button.click()
    assert not panel.batch.items


def test_qt_commit_handoff_preserves_failed_batch(panel,qtbot):
    qtbot.keyClick(panel.pad,Qt.Key.Key_W);qtbot.keyClick(panel.pad,Qt.Key.Key_Return)
    with qtbot.waitSignal(panel.save_requested,timeout=1000) as signal:panel.save_button.click()
    assert len(signal.args[0].items)==1 and panel.busy
    panel.save_failed("Conflict");assert len(panel.batch.items)==1 and panel.save_button.isEnabled()
    panel.saved((object(),));assert not panel.batch.items


def test_qt_scope_switch_blocks_unsaved_batch(panel,qtbot):
    qtbot.keyClick(panel.pad,Qt.Key.Key_W);qtbot.keyClick(panel.pad,Qt.Key.Key_Return)
    with pytest.raises(ValueError):panel.set_context(SelectionContext(2,2,0))
    panel.set_context(None)
    assert len(panel.batch.items)==1 and not panel.save_button.isEnabled()


def test_qt_ethogram_edit_and_archive(qtbot):
    p=EthogramEditorPanel();qtbot.addWidget(p);p.set_rows(1,synthetic_rows())
    p.picker.setCurrentIndex(1);assert p.code.isReadOnly()
    p.shortcut.setText("A");p.active.setChecked(False)
    with qtbot.waitSignal(p.save_requested,timeout=1000) as signal:p.save_button.click()
    req=signal.args[0];assert req.category_id==1 and req.expected_version==1
    assert req.spec.shortcut=="A" and not req.spec.is_active
    p.save_failed("conflict");assert p.save_button.isEnabled()


def test_qt_ethogram_create(qtbot):
    p=EthogramEditorPanel();qtbot.addWidget(p);p.set_rows(1,())
    p.code.setText("READ");p.name.setText("Reading");p.definition.setPlainText("Visible reading")
    assert p.request().category_id is None
