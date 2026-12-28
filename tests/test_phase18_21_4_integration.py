"""Native dependency acceptance: isolated PostgreSQL and PySide6 required."""
import pytest
from src.database.connection import SessionLocal
from src.annotation import EthogramDefinition,EventKind,ManualEventRequest
from src.annotation.selection import SelectionContext
from src.services.subject_workspace_service import SubjectWorkspaceService
from src.services.subject_video_service import SubjectVideoService
from src.services.ethogram_exchange_service import EthogramExchangeService
from src.services.manual_event_service import ManualEventService
from src.services.timeline_service import TimelineService
from test_phase18_21_1_integration import scope

def test_bulk_attributes_atomic(scope):
    pid,vid=scope.project_id,scope.video_id
    membership=SubjectVideoService(SessionLocal)
    a=membership.create(pid,vid,"A","tester")
    b=membership.create(pid,vid,"B","tester")
    svc=SubjectWorkspaceService(SessionLocal)
    reason=dict(actor="tester",reason="Verified fields",confirmed=True)
    ar=svc.set_attributes(pid,a.subject_id,a.revision,{"keep":1,"remove":True},**reason)
    with pytest.raises(Exception):svc.bulk_attributes(pid,{a.subject_id:ar,b.subject_id:b.revision+1},{"group":"A"},**reason)
    assert svc.attributes(pid,a.subject_id)=={"keep":1,"remove":True}
    result=svc.bulk_attributes(pid,{a.subject_id:ar,b.subject_id:b.revision},{"group":"A"},["remove"],**reason)
    assert result[a.subject_id]>ar and result[b.subject_id]>b.revision
    assert svc.attributes(pid,a.subject_id)=={"keep":1,"group":"A"}
    assert svc.attributes(pid,b.subject_id)=={"group":"A"}
    assert len(svc.history(pid,a.subject_id))==2

def test_partition_pending_and_preserves_history(scope):
    pid,vid=scope.project_id,scope.video_id
    subject=SubjectVideoService(SessionLocal).create(pid,vid,"S","tester")
    with SessionLocal.begin() as s:
        EthogramExchangeService(s).save(pid,EthogramDefinition("WALK","Walk","Observed walk","ACTIVITY",event_kind="state"),None,None,"tester","Define")
        manual=ManualEventService(s);ctx=SelectionContext(pid,vid,1);cat=manual.categories(ctx)[0]
        token=manual.selection.catalog(ctx,video_only=True).select_subject(subject.subject_id)
        manual.save(ManualEventRequest(token,cat,EventKind.DURATION,1,5,"tester","Observed"))
    with SessionLocal.begin() as s:
        svc=TimelineService(s);snap=svc.snapshot(pid,vid);old=snap.events[0]
        with pytest.raises(Exception):svc.split(old.target,5,actor="tester",reason="invalid",confirmed=True)
        assert svc.snapshot(pid,vid)==snap
        with pytest.raises(Exception):svc.split(old.target,3,actor="tester",reason="unconfirmed",confirmed=False)
        svc.split(old.target,3,actor="tester",reason="Two episodes",confirmed=True)
        events=svc.snapshot(pid,vid).events
        assert [(e.start,e.end,e.status.value) for e in events]==[(1,3,"pending"),(3,5,"pending")]
        assert events[0].target.event_id==old.target.event_id and events[1].target.event_id!=old.target.event_id
        assert len(svc.manual.revisions.history(pid,vid,old.target.event_id))==2
        with pytest.raises(Exception):svc.split(old.target,2,actor="tester",reason="stale",confirmed=True)
        assert svc.snapshot(pid,vid).events==events

def test_same_scope_refresh_preserves_view_and_selection(qtbot):
    from src.gui.timeline_editor import TimelineEditorPanel
    from scripts.demo_timeline_editor import synthetic_timeline
    panel=TimelineEditorPanel();qtbot.addWidget(panel)
    snap=synthetic_timeline();panel.set_snapshot(snap)
    panel.zoom.setValue(3);panel.pan.setValue(350)
    event=snap.events[0];panel.select_event(event.target.event_id)
    panel.set_playhead(event.start+.1)
    prior=(panel.zoom.value(),panel.pan.value(),panel.canvas.playhead)
    with qtbot.assertNotEmitted(panel.seek_requested):
        panel.set_snapshot(snap,preserve_view=True)
    assert (panel.zoom.value(),panel.pan.value(),panel.canvas.playhead)==prior
    assert panel.selected.target.event_id==event.target.event_id
    panel.set_snapshot(None,preserve_view=True)
    assert panel.selected is None and panel.zoom.value()==1
