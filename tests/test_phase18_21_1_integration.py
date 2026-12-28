"""Integration acceptance: requires the isolated migrated PostgreSQL and PySide6."""
from dataclasses import replace
from datetime import datetime,timezone,timedelta
from sqlalchemy import select,update,func
import pytest
from PySide6.QtCore import QSettings,QPoint,Qt
from src.database.connection import SessionLocal
from src.database.models import (Video,Subject,ResearchBoundingBox,TrajectoryPoint,
    BoundingBoxRevision,EthogramDefinitionRevision,Project,CatalogueDeletion)
from src.gui.workspace import VideoScope
from src.gui.desktop import MainWindow
from src.gui.timeline_editor import TimelineEditorPanel,NewLane
from src.annotation import (EthogramDefinition,EventKind,EventCategoryChoice,TimelineOperation)
from src.services.geometry_review_service import propose,accept,store_observed_centres
from src.services.desktop_track_capture import TrackCaptureService
from src.services.subject_video_service import SubjectVideoService
from src.services.subject_service import SubjectService
from src.services.project_catalogue_service import ProjectCatalogue
from src.services.catalogue_deletion_service import CatalogueDeletionService
from src.services.ethogram_exchange_service import EthogramExchangeService
from src.services.trajectory_point_edit_service import TrajectoryPointEditService
from src.services.unified_revision_service import UnifiedRevisionService
from src.services.revision_service import RevisionService
from scripts.demo_timeline_editor import synthetic_timeline

@pytest.fixture
def scope():
    p=ProjectCatalogue(SessionLocal).create("Phase 18.21.1")
    with SessionLocal.begin() as s:
        v=Video(project_id=p.id,filename="scope.mp4",file_path="unused",duration=31,width=100,height=100,fps=10)
        s.add(v);s.flush();vid=v.id
    return VideoScope(p.id,vid,100,100,10,310)

def track(scope,with_point=False):
    svc=TrackCaptureService(SessionLocal)
    t=svc.start(scope,0,(1,1,20,20),"T","tester",with_point=with_point)
    for frame,coords in ((100,(11,11,30,30)),(300,(31,31,50,50))):
        svc.keyframe(scope,svc.list(scope)[0],frame,coords,"tester")
    return t.track_id

def test_long_gap_accept_and_stale(scope):
    tid=track(scope)
    with pytest.raises(ValueError):propose(SessionLocal,scope,tid,200,20)
    p=propose(SessionLocal,scope,tid,200,None)
    assert (p.left,p.right,p.coordinates)==(100,300,(21,21,40,40))
    box=accept(SessionLocal,p,with_point=True,confirmed=True,actor="tester",reason="Verified")
    assert box.frame_number==200
    data=TrajectoryPointEditService(SessionLocal).read(scope.project_id,scope.video_id,tid)
    assert data.points[0].data.source=="research_box"
    assert (data.points[0].data.x,data.points[0].data.y)==(30.5,30.5)
    with pytest.raises(ValueError):accept(SessionLocal,p,confirmed=True,actor="tester",reason="Duplicate")

def test_pair_rolls_back_when_manual_point_exists(scope):
    from src.trajectory import TrajectoryPointData
    tid=track(scope);key=(scope.project_id,scope.video_id,tid)
    service=TrajectoryPointEditService(SessionLocal);snap=service.read(*key)
    service.add_point(*key,point=TrajectoryPointData(150,15,12,12,"manual"),
        expected_track_revision=snap.track_revision,expected_trajectory_revision=snap.trajectory_revision,
        confirmed=True,reviewer_id="tester",reason="Manual evidence")
    p=propose(SessionLocal,scope,tid,150,None)
    with pytest.raises(ValueError,match="Point already exists"):
        accept(SessionLocal,p,with_point=True,confirmed=True,actor="tester",reason="Not overwrite")
    with SessionLocal() as s:
        assert s.scalar(select(ResearchBoundingBox.id).where(ResearchBoundingBox.track_id==tid,ResearchBoundingBox.frame_number==150)) is None
    assert service.read(*key).points[0].data.source=="manual"

def test_batch_centres_preserves_existing(scope):
    tid=track(scope,with_point=True)
    count,skip=store_observed_centres(SessionLocal,scope,tid,0,300,actor="tester",reason="Verify centres",confirmed=True)
    assert (count,skip)==(2,1)
    assert store_observed_centres(SessionLocal,scope,tid,0,300,actor="tester",reason="Repeat",confirmed=True)==(0,3)

def test_subject_video_isolation_and_reuse(scope):
    with SessionLocal.begin() as s:
        v=Video(project_id=scope.project_id,filename="other.mp4",file_path="other",duration=31,width=100,height=100,fps=10)
        s.add(v);s.flush();vid=v.id
    svc=SubjectVideoService(SessionLocal)
    a=svc.create(scope.project_id,scope.video_id,"LONDON","tester")
    b=svc.create(scope.project_id,vid,"MANCHESTER","tester")
    assert {x.subject_id for x in svc.list(scope.project_id,scope.video_id)}=={a.subject_id}
    svc.link(scope.project_id,scope.video_id,b.subject_id,actor="tester",reason="Same identity confirmed",confirmed=True)
    assert {x.subject_id for x in svc.list(scope.project_id,scope.video_id)}=={a.subject_id,b.subject_id}
    assert {x.subject_id for x in svc.list(scope.project_id,vid)}=={b.subject_id}
    other=ProjectCatalogue(SessionLocal).create("Other")
    with pytest.raises(ValueError):svc.link(other.id,scope.video_id,b.subject_id,actor="tester",reason="Cross scope",confirmed=True)

def test_atomic_new_subject_and_track(scope):
    service=TrackCaptureService(SessionLocal)
    t=service.start(scope,0,(1,1,20,20),"T","tester",new_subject_code="NEW",with_point=True)
    assert {x.subject_id for x in SubjectVideoService(SessionLocal).list(scope.project_id,scope.video_id)}=={t.subject_id}
    from src.services.exceptions import ValidationError
    with pytest.raises(ValidationError):service.start(scope,0,(1,1,1000,20),"BAD","tester",new_subject_code="ROLLBACK")
    assert not any(x.subject_code=="ROLLBACK" for x in SubjectService(SessionLocal).list_subjects(scope.project_id))

def test_import_atomic_history_and_duplicate_policy(scope):
    pid=scope.project_id
    specs=tuple(EthogramDefinition(f"CODE_{i}",f"Name {i}","Observed","ACTIVITY") for i in range(110))
    with SessionLocal.begin() as s:
        svc=EthogramExchangeService(s)
        assert svc.import_selected(pid,specs,{},policy="reject",actor="tester",reason="Import")== (110,0)
    with SessionLocal.begin() as s:
        svc=EthogramExchangeService(s);versions=svc.versions(pid)
        assert svc.import_selected(pid,specs,versions,policy="skip",actor="tester",reason="Skip")== (0,110)
        changed=replace(specs[0],name="Updated")
        assert svc.import_selected(pid,(changed,),versions,policy="update",actor="tester",reason="Correct")==(1,0)
        history=svc.history(pid,versions[specs[0].code][0])
        assert len(history)==2 and history[1].before["name"]==specs[0].name and history[1].after["name"]=="Updated"
    with SessionLocal.begin() as s:
        svc=EthogramExchangeService(s);versions=svc.versions(pid)
        a=EthogramDefinition("NEW_A","A","A","ACTIVITY",shortcut="Z")
        b=EthogramDefinition("NEW_B","B","B","ACTIVITY",shortcut="Z")
        with pytest.raises(ValueError):svc.import_selected(pid,(a,b),versions,policy="reject",actor="tester",reason="Conflict")
        assert "NEW_A" not in svc.versions(pid)

def test_empty_delete_and_dependency_block(scope):
    p=ProjectCatalogue(SessionLocal)
    svc=CatalogueDeletionService(SessionLocal)
    existing=next(x for x in p.list() if x.id==scope.project_id)
    archived=p.update(existing,archive=True)
    assert not svc.preview("project",archived.id,archived.id).allowed
    empty=p.update(p.create("Empty"),archive=True)
    preview=svc.preview("project",empty.id,empty.id)
    assert preview.allowed
    with pytest.raises(ValueError):svc.delete(preview,actor="tester",reason="Clean",confirmation="NO")
    svc.delete(preview,actor="tester",reason="Clean",confirmation=f"DELETE PROJECT {empty.id}")
    with SessionLocal() as s:
        assert s.get(Project,empty.id) is None
        assert s.scalar(select(CatalogueDeletion.id).where(CatalogueDeletion.entity_id==empty.id,CatalogueDeletion.entity_kind=="project")) is not None

def test_revision_clock_regression(scope):
    from src.services.bounding_box_service import BoundingBoxService
    tid=track(scope);key=(scope.project_id,scope.video_id,tid)
    box=BoundingBoxService(SessionLocal).list_boxes(*key)[0]
    undo=RevisionService(SessionLocal).apply(*key,box.box_id,operation="undo",expected_revision=box.revision,confirmed=True,reviewer_id="tester",reason="Undo")
    RevisionService(SessionLocal).apply(*key,box.box_id,operation="redo",expected_revision=undo.revision,confirmed=True,reviewer_id="tester",reason="Redo")
    # Simulate clock regression without changing operation or local revision.
    now=datetime.now(timezone.utc)
    with SessionLocal.begin() as s:
        for i in (1,2,3):
            s.execute(update(BoundingBoxRevision).where(BoundingBoxRevision.box_id==box.box_id,BoundingBoxRevision.revision==i).values(created_at=now-timedelta(seconds=i)))
    svc=UnifiedRevisionService(SessionLocal);page=svc.history(*key[:2],domain="box")
    assert [e.entity_revision for e in page.entries if e.entity_id==box.box_id]==[1,2,3]
    actual=[];cursor=None
    while True:
        page=svc.history(*key[:2],domain="box",limit=1,after=cursor);actual.extend(page.entries)
        cursor=page.next_cursor
        if cursor is None:break
    assert [e.entity_revision for e in actual if e.entity_id==box.box_id]==[1,2,3]

def test_qt_solid_live_drag(qtbot):
    panel=TimelineEditorPanel();qtbot.addWidget(panel);panel.resize(1000,700);panel.set_snapshot(synthetic_timeline());panel.show()
    qtbot.wait(30);c=panel.canvas;c.repaint()
    rect,event=next((r,e) for r,e in c.hits if e.target.event_id==1)
    x=round(rect.center().x());y=round(rect.center().y())
    qtbot.mousePress(c,Qt.LeftButton,pos=QPoint(x,y))
    with qtbot.waitSignal(panel.live_seek_requested,timeout=1000):
        qtbot.mouseMove(c,QPoint(x+40,y))
    assert c.live and c.live[1].start>event.start and c.ghost is None
    qtbot.mouseRelease(c,Qt.LeftButton,pos=QPoint(x+40,y))
    assert c.live and not panel.busy and panel.apply.isEnabled()
    qtbot.keyClick(c,Qt.Key_Escape)
    assert c.live is None and not panel.apply.isEnabled()

def test_qt_shortcuts_and_colour(qtbot,tmp_path,scope):
    from src.gui.features.track_colors import track_color,set_track_color
    from PySide6.QtGui import QColor
    w=MainWindow(session_factory=SessionLocal,settings=QSettings(str(tmp_path/"prefs"),QSettings.IniFormat));qtbot.addWidget(w)
    w.workspace.select_project(scope.project_id);w.workspace.complete_video(w.workspace.request_video(scope.video_id),scope)
    set_track_color(w,5,QColor("#112233"));assert track_color(w,5).name()=="#112233"
    profile=dict(w.shortcuts.current);keys=list(profile)
    profile[keys[0]]=["Ctrl+Shift+F12"];profile[keys[1]]=["Ctrl+Shift+F12"]
    with pytest.raises(ValueError):w.shortcuts.apply(profile)
