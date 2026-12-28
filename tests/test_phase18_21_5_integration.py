"""Integration acceptance (isolated PostgreSQL + Qt); never use production."""
import json
from dataclasses import replace
import pytest
from PySide6.QtCore import QSettings
from src.annotation import (EthogramDefinition,EventKind,SelectionContext,ManualEventRequest)
from src.annotation.duration_draft import DurationDraft
from src.annotation.creation_lanes import LaneSpec,encode_lanes
from src.database.connection import SessionLocal
from src.services.desktop_track_capture import TrackCaptureService
from src.services.duration_draft_service import DurationDraftService
from src.services.ethogram_exchange_service import EthogramExchangeService
from src.services.manual_event_service import ManualEventService
from src.services.timeline_service import TimelineService
from src.services.subject_video_service import SubjectVideoService
from test_phase18_21_1_integration import scope

def spec(code,**kwargs):return EthogramDefinition(code,code,"Observed "+code,"ACTIVITY",**kwargs)

def test_catalogue_preview_stale_unselected_definition(scope):
    pid=scope.project_id
    with SessionLocal.begin() as s:
        svc=EthogramExchangeService(s);a,b=spec("A"),spec("B")
        svc.import_selected(pid,[a,b],{},policy="reject",actor="tester",reason="Define")
        versions=svc.versions(pid)
        svc.save(pid,replace(b,name="Changed"),*versions["B"],"tester","Correct")
        with pytest.raises(ValueError,match="Catalogue changed"):
            svc.import_selected(pid,[replace(a,color="#112233")],versions,policy="update",actor="tester",reason="Stale preview")
        assert svc.versions(pid)["A"]==versions["A"]

def test_merge_lineage_and_stale(scope):
    pid,vid=scope.project_id,scope.video_id
    subject=SubjectVideoService(SessionLocal).create(pid,vid,"S","tester")
    with SessionLocal.begin() as s:
        EthogramExchangeService(s).save(pid,spec("WALK"),None,None,"tester","Define")
        svc=ManualEventService(s);ctx=SelectionContext(pid,vid,1);token=svc.selection.catalog(ctx,video_only=True).select_subject(subject.subject_id)
        cat=svc.categories(ctx)[0]
        svc.save(ManualEventRequest(token,cat,EventKind.DURATION,1,3,"tester","First"))
        svc.save(ManualEventRequest(token,cat,EventKind.DURATION,3,5,"tester","Second"))
    with SessionLocal.begin() as s:
        svc=TimelineService(s);before=svc.snapshot(pid,vid);a,b=before.events
        with pytest.raises(Exception):svc.merge(a.target,b.target,actor="tester",reason="Unconfirmed",confirmed=False)
        assert svc.snapshot(pid,vid)==before
        svc.merge(a.target,b.target,actor="tester",reason="Same observation",confirmed=True)
        after=svc.snapshot(pid,vid)
        by_id={e.target.event_id:e for e in after.events}
        assert (by_id[a.target.event_id].start,by_id[a.target.event_id].end,by_id[a.target.event_id].status.value)==(1,5,"pending")
        assert by_id[b.target.event_id].status.value=="rejected"
        with pytest.raises(Exception):svc.merge(a.target,b.target,actor="tester",reason="Stale",confirmed=True)
        assert svc.snapshot(pid,vid)==after

def test_close_drafts_at_confirmed_capture_boundary(scope):
    pid,vid=scope.project_id,scope.video_id
    capture=TrackCaptureService(SessionLocal)
    t=capture.start(scope,0,(1,1,20,20),"T","tester")
    with SessionLocal.begin() as s:
        EthogramExchangeService(s).save(pid,spec("WALK",event_kind="state"),None,None,"tester","Define")
        svc=ManualEventService(s);ctx=SelectionContext(pid,vid,0)
        draft=DurationDraft(svc.selection.catalog(ctx,video_only=True).select_track(t.track_id),svc.categories(ctx)[0],0,"tester")
        DurationDraftService(s).start(draft)
    capture.keyframe(scope,capture.list(scope)[0],10,(2,2,21,21),"tester",finish_reason="exited")
    rec=capture.list(scope)[0]
    with SessionLocal.begin() as s:
        svc=DurationDraftService(s)
        with pytest.raises(ValueError,match="changed"):svc.close_at_capture_end(pid,vid,t.track_id,[draft],expected_capture_revision=rec.capture_revision+1,actor="tester",reason="Confirmed",confirmed=True)
        assert svc.list(pid,vid,"tester")== (draft,)
        entries=svc.close_at_capture_end(pid,vid,t.track_id,[draft],expected_capture_revision=rec.capture_revision,actor="tester",reason="Observed throughout",confirmed=True)
        assert len(entries)==1 and entries[0].after["end_time"]==1
        assert entries[0].after["validation_status"]=="pending" and not svc.list(pid,vid,"tester")

def test_qt_chords_and_prefix(qtbot):
    from src.gui.features.shortcuts import validated,command_conflicts
    profile={"one":["Ctrl+K, Ctrl+R"],"two":["Ctrl+K, Ctrl+T"]}
    assert validated(profile,profile)==profile
    assert command_conflicts("Ctrl+K",profile["one"])
    assert not command_conflicts("Ctrl+R",profile["one"])
    with pytest.raises(ValueError):validated({"one":["Ctrl+K"],"two":["Ctrl+K, Ctrl+R"]},profile)

def test_restore_creation_lanes_from_video_preferences(scope,qtbot,tmp_path):
    from src.gui.desktop import MainWindow
    pid,vid=scope.project_id,scope.video_id
    t=TrackCaptureService(SessionLocal).start(scope,0,(1,1,20,20),"T","tester")
    with SessionLocal.begin() as s:
        category=EthogramExchangeService(s).save(pid,spec("WALK"),None,None,"tester","Define")
        cid,version=category.id,category.definition_version
    w=MainWindow(session_factory=SessionLocal,settings=QSettings(str(tmp_path/"prefs"),QSettings.IniFormat));qtbot.addWidget(w)
    w.workspace.select_project(pid);w.workspace.complete_video(w.workspace.request_video(vid),scope)
    prefs=[LaneSpec(t.track_id,None,None,cid,version,EventKind.DURATION.value)]
    w.settings.setValue(w.timeline._creation_key(scope),json.dumps(encode_lanes(prefs)))
    w.timeline.reload()
    assert len(w.timeline.panel.lanes)==1 and w.timeline.panel.lanes[0].track_id==t.track_id
    with SessionLocal.begin() as s:assert not TimelineService(s).snapshot(pid,vid).events
    w.timeline.panel.clear_lanes();w.timeline.reload()
    assert not w.timeline.panel.lanes

def test_restore_explicit_selection(qtbot):
    from src.gui.annotation_selection import AnnotationSelectionPanel
    from src.annotation.selection import SelectionCatalog,SubjectChoice
    panel=AnnotationSelectionPanel();qtbot.addWidget(panel)
    subject=SubjectChoice(1,1,"S");catalog=SelectionCatalog(SelectionContext(1,2,3),(subject,),())
    panel.set_catalog(catalog);assert panel.selection is None
    token=catalog.select_subject(1)
    panel.restore_explicit(token);assert panel.selection==token
    newer=SelectionCatalog(SelectionContext(1,2,4),(subject,),())
    panel.set_catalog(newer)
    with pytest.raises(ValueError):panel.restore_explicit(token)
    assert panel.selection is None
