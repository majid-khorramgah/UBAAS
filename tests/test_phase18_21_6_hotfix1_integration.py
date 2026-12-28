"""Regression acceptance on isolated PostgreSQL with Qt (native or offscreen)."""
from types import SimpleNamespace
import pytest
import numpy as np
from PySide6.QtCore import Qt, QPoint, QRect, QObject, Signal
from PySide6.QtWidgets import QWidget,QPushButton,QInputDialog
from src.gui.timeline_editor import TimelineEditorPanel
from src.gui.proposal_controls import ProposalControls
from src.gui.video_canvas import VideoCanvas
from src.gui.features.keyframes import KeyframePanel
from src.gui.workspace import WorkspaceController
from src.database.connection import SessionLocal
from src.services.desktop_track_capture import TrackCaptureService
from src.services.bounding_box_service import BoundingBoxService
from src.services.trajectory_point_edit_service import TrajectoryPointEditService
from test_phase18_21_1_integration import scope,track


def test_timeline_fields_wrap_and_remain_editable(qtbot):
    panel=TimelineEditorPanel();qtbot.addWidget(panel)
    panel.resize(1880,650);panel.show();qtbot.wait(40)
    fields=(panel.operation,panel.timestamp,panel.segment,panel.actor,panel.reason)
    def positions():
        return [w.mapTo(panel,QPoint()) for w in fields]
    wide=positions()
    assert max(p.y() for p in wide)-min(p.y() for p in wide)<=4
    assert all(a.x()<b.x() for a,b in zip(wide,wide[1:]))
    panel.reason.setText("Keep this edit")
    panel.resize(720,650);qtbot.wait(40)
    narrow=positions()
    assert max(p.y() for p in narrow)-min(p.y() for p in narrow)>4
    for field in fields:
        rect=QRect(field.mapTo(panel,QPoint()),field.size())
        assert panel.rect().contains(rect)
    panel.resize(1880,650);qtbot.wait(40)
    assert panel.reason.text()=="Keep this edit"
    assert max(p.y() for p in positions())-min(p.y() for p in positions())<=4


def test_proposal_controls_move_independently_and_buttons_remain_live(qtbot):
    parent=QWidget();qtbot.addWidget(parent);parent.resize(760,460);parent.show()
    calls=[]
    toolbar=ProposalControls(parent,[("Accept",lambda:calls.append("accept")),
        ("Edit",lambda:calls.append("edit")),("Reject",lambda:calls.append("reject"))],
        lambda:toolbar.place(QRect(200,100,80,100)))
    toolbar.place(QRect(200,100,80,100));qtbot.wait(20)
    old=toolbar.pos()
    start=toolbar.handle.rect().center()
    qtbot.mousePress(toolbar.handle,Qt.LeftButton,pos=start)
    qtbot.mouseMove(toolbar.handle,start+QPoint(100,20))
    qtbot.mouseRelease(toolbar.handle,Qt.LeftButton,pos=start)
    assert toolbar.pos()!=old and toolbar.manual_position is not None
    moved=toolbar.pos()
    toolbar.place(QRect(420,220,90,90))
    assert toolbar.pos()==moved
    qtbot.mouseClick(next(b for b in toolbar.findChildren(QPushButton) if b.text()=="Edit"),Qt.LeftButton)
    assert calls==["edit"]
    toolbar.move_manually(QPoint(9999,-9999))
    assert parent.rect().contains(toolbar.geometry())
    toolbar.reset_placement()
    assert toolbar.manual_position is None


class Window(QObject):
    frame_changed=Signal()
    scope_changed=Signal()
    research_changed=Signal()
    def __init__(self,scope,tid,qtbot):
        super().__init__()
        self.workspace=WorkspaceController()
        self.workspace.select_project(scope.project_id)
        self.workspace.complete_video(self.workspace.request_video(scope.video_id),scope)
        self.surface=VideoCanvas(self.workspace);qtbot.addWidget(self.surface)
        self.surface.resize(600,450);self.surface.show()
        self.seeks=[]
        self.viewer=SimpleNamespace(surface=self.surface,pause=lambda:None,seek=self.seeks.append)
        self.scope_panel=SimpleNamespace(actor=lambda:"tester")
        self.tracks=SimpleNamespace(selected=lambda:next(r for r in TrackCaptureService(SessionLocal).list(scope)
            if r.track.track_id==tid),draft=lambda:self.surface.draft,changed=lambda _:self.research_changed.emit())
        self.db=lambda:SessionLocal
        self.guarded=lambda f:f()
        self.frame(200)
    def frame(self,frame):
        self.workspace.complete_frame(self.workspace.request_frame(frame),frame)
        self.surface.display(np.zeros((100,100,3),np.uint8))


def test_accept_adjusted_proposal_without_reason_dialog(scope,qtbot,monkeypatch):
    tid=track(scope);w=Window(scope,tid,qtbot);panel=KeyframePanel(w);qtbot.addWidget(panel)
    panel.unlimited.setChecked(True);panel.preview()
    assert panel.proposal is not None
    # Drag the actual rectangle body, then resize its right side. Visual
    # controls have their own independent position.
    c=w.surface; c.set_draft((20,20),(40,40))
    vp=c.viewport()
    from PySide6.QtCore import QPointF
    def drag(a,b):
        x=c.mapFromScene(QPointF(*a));y=c.mapFromScene(QPointF(*b))
        qtbot.mousePress(vp,Qt.LeftButton,pos=x);qtbot.mouseMove(vp,y);qtbot.mouseRelease(vp,Qt.LeftButton,pos=y)
    panel.floating.move_manually(QPoint(0,0))
    drag((30,30),(35,33));drag((45,33),(48,33))
    coords=c.draft.xyxy
    assert coords==pytest.approx((25,23,48,43),abs=.5)
    def forbidden(*args,**kwargs):pytest.fail("Acceptance requested a reason dialog")
    monkeypatch.setattr(QInputDialog,"getText",forbidden)
    panel.accept(next_frame=True)
    svc=BoundingBoxService(SessionLocal)
    key=scope.project_id,scope.video_id,tid
    box=next(b for b in svc.list_boxes(*key) if b.frame_number==200)
    assert box.coordinates==pytest.approx(coords)
    history=svc.history(*key,box.box_id)
    assert len(history)==1 and "accepted adjusted proposal" in history[0]["reason"]
    points=TrajectoryPointEditService(SessionLocal).read(*key).points
    point=next(p.data for p in points if p.data.frame_number==200)
    assert (point.x,point.y)==pytest.approx(((coords[0]+coords[2])/2,(coords[1]+coords[3])/2))
    assert w.seeks==[201] and panel.proposal is None


def test_point_only_has_coordinate_confirmation_not_reason(scope,qtbot,monkeypatch):
    tid=track(scope);w=Window(scope,tid,qtbot);panel=KeyframePanel(w);qtbot.addWidget(panel)
    panel.unlimited.setChecked(True);panel.preview()
    prompts=[]
    def coords(parent,title,*args,**kwargs):
        prompts.append(title)
        assert title=="Verify point only"
        return "24,30",True
    monkeypatch.setattr(QInputDialog,"getText",coords)
    panel.accept_point()
    assert prompts==["Verify point only"]
    key=scope.project_id,scope.video_id,tid
    assert all(b.frame_number!=200 for b in BoundingBoxService(SessionLocal).list_boxes(*key))
    p=TrajectoryPointEditService(SessionLocal).read(*key).points[0].data
    assert (p.x,p.y,p.source)==(24,30,"manual")


def test_batch_acceptance_requires_checked_rows_but_no_reason(scope,qtbot,monkeypatch):
    from PySide6.QtWidgets import QDialog,QTableWidget
    tid=track(scope);w=Window(scope,tid,qtbot);panel=KeyframePanel(w);qtbot.addWidget(panel)
    panel.unlimited.setChecked(True);panel.pair.setChecked(False)
    prompts=[]
    def interval(parent,title,*args,**kwargs):
        prompts.append(title)
        assert title=="Preview interpolation range"
        return "200,201",True
    monkeypatch.setattr(QInputDialog,"getText",interval)
    def accept_rows(dialog):
        table=dialog.findChild(QTableWidget)
        table.item(0,0).setCheckState(Qt.Checked)
        return QDialog.Accepted
    monkeypatch.setattr(QDialog,"exec",accept_rows)
    panel.batch_review()
    assert prompts==["Preview interpolation range"]
    key=scope.project_id,scope.video_id,tid
    frames={b.frame_number for b in BoundingBoxService(SessionLocal).list_boxes(*key)}
    assert 200 in frames and 201 not in frames
