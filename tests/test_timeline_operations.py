"""Pure, real PostgreSQL and offscreen Qt timeline contracts."""
from dataclasses import replace
import pytest
from PySide6.QtCore import QPoint,Qt
from src.annotation import (TimelineEdit,TimelineOperation as Op,TimelineSegmentPolicy as Policy,
    TimelineSnapshot,TimelineEvent,EventEditTarget,ValidationStatus,BehaviourDomainError,
    OperationalProfile)
from src.annotation.timeline import edited_interval,layout_rows
from src.services import TimelineService,StaleBehaviourRevision,StaleEventCategory,InvalidAnnotationError
from scripts.demo_timeline_editor import synthetic_timeline
from src.gui.timeline_editor import TimelineEditorPanel
from test_behaviour_annotation_integration import lab,draft,shared_draft,review,META,scope


@pytest.fixture
def snap():return synthetic_timeline()


@pytest.mark.parametrize("op,time,expected",[
    (Op.MOVE,4,(4,20)),(Op.MOVE,0,(0,16)),(Op.RESIZE_START,1,(1,18)),
    (Op.RESIZE_END,22,(2,22)),(Op.RESIZE_END,60,(2,60))])
def test_interval(snap,op,time,expected):
    assert edited_interval(snap.event(1),op,time,snap.duration)==expected


@pytest.mark.parametrize("op,time",[(Op.MOVE,-1),(Op.MOVE,45),(Op.MOVE,2),(Op.MOVE,float("nan")),
                                   (Op.RESIZE_START,18),(Op.RESIZE_END,1),(Op.RESIZE_END,float("inf"))])
def test_invalid_interval(snap,op,time):
    with pytest.raises(BehaviourDomainError):edited_interval(snap.event(1),op,time,snap.duration)


def test_point_move_and_no_resize(snap):
    e=snap.event(3)
    assert edited_interval(e,Op.MOVE,60,60)==(60,60)
    with pytest.raises(BehaviourDomainError):edited_interval(e,Op.RESIZE_START,10,60)


def test_overlap_and_shared_rows(snap):
    rows=layout_rows(snap)
    subject1=[r for r in rows if r.lane==("subject",1)]
    assert len(subject1)>=2
    assert sum(e.target.event_id==4 for r in rows for e in r.events)==2
    for r in rows:
        assert all(a.end<b.start for a,b in zip(r.events,r.events[1:]))
    assert all(r.lane==("subject",2) for r in layout_rows(snap,subject_id=2))
    assert {e.target.event_id for r in layout_rows(snap,code="SOCIAL") for e in r.events}=={4}
    assert {e.target.event_id for r in layout_rows(snap,status=ValidationStatus.APPROVED) for e in r.events}=={1}


def test_point_touching_endpoints_separate(snap):
    a=replace(snap.event(1),end=14)
    b=snap.event(3)
    s=replace(snap,events=(a,b))
    assert len(layout_rows(s))==2


@pytest.mark.parametrize("change",[dict(duration=1),dict(video_id=2),dict(duration=float("inf"))])
def test_snapshot_validation(snap,change):
    with pytest.raises(BehaviourDomainError):replace(snap,**change)


def test_duplicate_snapshot(snap):
    with pytest.raises(BehaviourDomainError):replace(snap,events=(snap.event(1),snap.event(1)))


@pytest.mark.parametrize("change",[dict(actor=" "),dict(reason=""),dict(timestamp=-1),
    dict(operation="move"),dict(segment_policy="keep"),dict(evidence_reconfirmed=1)])
def test_bad_request(snap,change):
    r=TimelineEdit(snap.event(1).target,Op.MOVE,4,"R","Observed")
    with pytest.raises(BehaviourDomainError):replace(r,**change)


def command(lab,entry,op,time,**kwargs):
    return TimelineEdit(EventEditTarget(lab.p.id,lab.v.id,entry.event_id,entry.revision),op,time,
                        "R","Verified interval",**kwargs)


def test_move_approved_reopens_and_preserves_fields(lab):
    e=review(lab,lab.rev.submit(draft(lab,lab.walk,2,8,track_id=lab.track.id,notes="n",confidence=.7),**META))
    svc=TimelineService(lab.s)
    snapshot=svc.snapshot(lab.p.id,lab.v.id)
    assert snapshot.event(e.event_id).status is ValidationStatus.APPROVED
    changed=svc.apply(command(lab,e,Op.MOVE,4))
    assert changed.revision==e.revision+1
    assert (changed.after["start_time"],changed.after["end_time"])==(4,10)
    assert changed.action=="correct" and changed.after["validation_status"]=="pending"
    for field in ("subject_id","track_id","participant_ids","behaviour_category_id","ethogram_snapshot","notes","confidence","segment_id"):
        assert changed.after[field]==e.after[field]
    assert not lab.rev.is_training_eligible(*scope(lab,changed))


def test_resize_stale_and_noop(lab):
    e=lab.rev.submit(draft(lab,lab.walk,2,8,subject_id=lab.a.id),**META)
    svc=TimelineService(lab.s)
    req=command(lab,e,Op.RESIZE_END,10)
    changed=svc.apply(req)
    with pytest.raises(StaleBehaviourRevision):svc.apply(req)
    with pytest.raises(BehaviourDomainError):svc.apply(command(lab,changed,Op.RESIZE_END,10))
    assert svc.snapshot(lab.p.id,lab.v.id).event(e.event_id).target.expected_revision==2


def test_segment_keep_rejects_crossing_and_auto_reassigns(lab):
    e=lab.rev.submit(draft(lab,lab.walk,2,8,subject_id=lab.a.id),**META)
    svc=TimelineService(lab.s)
    assert e.after["segment_id"]==lab.west.segment_id
    with pytest.raises((BehaviourDomainError,InvalidAnnotationError)):
        svc.apply(command(lab,e,Op.MOVE,35))
    changed=svc.apply(command(lab,e,Op.MOVE,35,segment_policy=Policy.AUTOMATIC))
    assert changed.after["segment_id"]==lab.east.segment_id
    unassigned=svc.apply(command(lab,changed,Op.MOVE,36,segment_policy=Policy.UNASSIGNED))
    assert unassigned.after["segment_id"] is None


def test_cross_boundary_auto_unassigned(lab):
    e=lab.rev.submit(draft(lab,lab.walk,2,8,subject_id=lab.a.id),**META)
    changed=TimelineService(lab.s).apply(command(lab,e,Op.MOVE,28,segment_policy=Policy.AUTOMATIC))
    assert changed.after["segment_id"] is None


def test_operational_shared_requires_attestation(lab):
    e=lab.rev.submit(shared_draft(lab,lab.group,2,8,(lab.a,lab.b),OperationalProfile.GROUP_V1),**META)
    svc=TimelineService(lab.s)
    assert sum(x.target.event_id==e.event_id for r in layout_rows(svc.snapshot(lab.p.id,lab.v.id)) for x in r.events)==2
    with pytest.raises(InvalidAnnotationError):svc.apply(command(lab,e,Op.RESIZE_START,3))
    changed=svc.apply(command(lab,e,Op.RESIZE_START,3,evidence_reconfirmed=True))
    assert changed.after["participant_ids"]==e.after["participant_ids"]
    assert changed.after["ethogram_snapshot"]==e.after["ethogram_snapshot"]
    assert "reconfirmed" in changed.reason


def test_changed_definition_not_silently_refreshed(lab):
    e=lab.rev.submit(draft(lab,lab.walk,2,8,subject_id=lab.a.id),**META)
    lab.walk.definition_version+=1;lab.walk.name="Updated";lab.s.flush()
    with pytest.raises(StaleEventCategory):TimelineService(lab.s).apply(command(lab,e,Op.MOVE,4))
    assert lab.rev.current(*scope(lab,e)).revision==1


def test_point_storage(lab):
    e=lab.rev.submit(draft(lab,lab.phone,2,2,subject_id=lab.a.id),**META)
    changed=TimelineService(lab.s).apply(command(lab,e,Op.MOVE,3))
    assert changed.after["start_time"]==changed.after["end_time"]==3


def test_track_interval_rejects(lab):
    # Use a valid shorter track to avoid modifying the original linked track.
    from src.database.repositories import TrackRepository
    t=TrackRepository(lab.s).create(lab.v.id,"SHORT",0,10,subject_id=lab.a.id)
    e=lab.rev.submit(draft(lab,lab.walk,2,8,track_id=t.id),**META)
    with pytest.raises((BehaviourDomainError,InvalidAnnotationError)):
        TimelineService(lab.s).apply(command(lab,e,Op.MOVE,6))
    assert lab.rev.current(*scope(lab,e)).revision==1


def test_scope_and_unmanaged_exclusion(lab):
    from src.services import AnnotationService,EntityNotFoundError
    from src.database.repositories import ProjectRepository,VideoRepository
    legacy=AnnotationService(lab.s).create_event(lab.v.id,lab.phone.id,2,3,subject_id=lab.a.id)
    svc=TimelineService(lab.s)
    assert not svc.snapshot(lab.p.id,lab.v.id).events
    p=ProjectRepository(lab.s).create("Other")
    with pytest.raises(EntityNotFoundError):svc.snapshot(p.id,lab.v.id)
    e=lab.rev.submit(draft(lab,lab.walk,2,8,subject_id=lab.a.id),**META)
    with pytest.raises(EntityNotFoundError):svc.apply(replace(command(lab,e,Op.MOVE,4),target=EventEditTarget(p.id,lab.v.id,e.event_id,e.revision)))


@pytest.fixture
def panel(qtbot,snap):
    w=TimelineEditorPanel();qtbot.addWidget(w);w.resize(950,700);w.set_snapshot(snap);w.show()
    qtbot.wait(30)
    return w


def test_qt_select_seek_preview_and_save(panel,qtbot):
    with qtbot.waitSignal(panel.seek_requested,timeout=1000) as signal:panel.select_event(1)
    assert signal.args==[2]
    panel.timestamp.setText("4");panel.actor.setText("R");panel.reason.setText("Observed")
    with qtbot.waitSignal(panel.save_requested,timeout=1000) as signal:panel.apply.click()
    assert signal.args[0].target.event_id==1
    assert panel.busy and not panel.apply.isEnabled() and not panel.canvas.isEnabled()
    panel.save_failed("Conflict");assert panel.apply.isEnabled()


def test_qt_shared_filter_and_reconfirm(panel):
    assert panel.event_picker.count()==8  # shared event is listed just once
    panel.event_picker.setCurrentIndex(panel.event_picker.findData(4));panel.timestamp.setText("18")
    assert not panel.apply.isEnabled()
    panel.confirm.setChecked(True);assert panel.apply.isEnabled()
    panel.subject.setCurrentIndex(panel.subject.findData(2))
    assert panel.selected is None and not panel.apply.isEnabled()


def test_qt_drag_proposes_not_save(panel,qtbot):
    c=panel.canvas;c.repaint()
    rect,e=next((r,e) for r,e in c.hits if e.target.event_id==1)
    x=round(rect.center().x());y=round(rect.center().y())
    qtbot.mousePress(c,Qt.MouseButton.LeftButton,pos=QPoint(x,y))
    qtbot.mouseMove(c,QPoint(x+40,y))
    qtbot.mouseRelease(c,Qt.MouseButton.LeftButton,pos=QPoint(x+40,y))
    assert panel.selected.target.event_id==1
    assert panel.operation.currentData()==Op.MOVE.value
    assert float(panel.timestamp.text())>2
    assert not panel.busy


def test_qt_resize_handle(panel,qtbot):
    c=panel.canvas;c.repaint()
    rect,e=next((r,e) for r,e in c.hits if e.target.event_id==1)
    x=round(c.x_at(e.end)-2);y=round(rect.center().y())
    qtbot.mousePress(c,Qt.MouseButton.LeftButton,pos=QPoint(x,y))
    qtbot.mouseRelease(c,Qt.MouseButton.LeftButton,pos=QPoint(x+30,y))
    assert panel.operation.currentData()==Op.RESIZE_END.value
    assert float(panel.timestamp.text())>18


def test_qt_zoom_and_reset(panel,snap):
    panel.set_playhead(9);assert panel.canvas.playhead==9
    panel.zoom.setValue(2);panel.pan.setValue(500)
    assert panel.canvas.lo==15 and panel.canvas.hi==45
    panel.select_event(1);panel.saved(snap)
    assert panel.selected is None and panel.zoom.value()==1 and not panel.apply.isEnabled()
