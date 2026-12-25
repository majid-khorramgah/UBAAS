"""Reviewed geometry correction plus non-authoritative interpolation preview."""
from PySide6.QtCore import Qt,QRectF
from PySide6.QtGui import QPen,QColor
from PySide6.QtWidgets import QWidget,QVBoxLayout,QPushButton,QLabel,QGraphicsRectItem
from sqlalchemy import select
from src.database.models import ResearchBoundingBox,ResearchTrackState
from src.services.bounding_box_service import BoundingBoxService
from src.services.revision_service import RevisionService

def interpolation(factory,scope,tid,frame,max_gap=20):
    scope.timestamp(frame)
    with factory() as s:
        # Scope and active track verified by the existing service.
        boxes=BoundingBoxService(factory).list_boxes(scope.project_id,scope.video_id,tid,limit=1000)
        if any(b.frame_number==frame for b in boxes):raise ValueError("Frame already has observed geometry")
        left=max((b for b in boxes if b.frame_number<frame),key=lambda b:b.frame_number,default=None)
        right=min((b for b in boxes if b.frame_number>frame),key=lambda b:b.frame_number,default=None)
        if left is None or right is None or right.frame_number-left.frame_number>max_gap:raise ValueError("No short bracketed observation gap")
        if s.scalar(select(ResearchTrackState.id).where(ResearchTrackState.track_id==tid,
            ResearchTrackState.dimension=="visibility",ResearchTrackState.state.in_(["lost","fully_occluded","partially_occluded","unknown"]),
            ResearchTrackState.start_time<=scope.timestamp(right.frame_number),
            ResearchTrackState.end_time>=scope.timestamp(left.frame_number)).limit(1)) is not None:
            raise ValueError("Visibility uncertainty inside gap")
        fraction=(frame-left.frame_number)/(right.frame_number-left.frame_number)
        coords=tuple(a+(b-a)*fraction for a,b in zip(left.coordinates,right.coordinates))
        return coords,left.frame_number,right.frame_number

class KeyframePanel(QWidget):
    def __init__(self,window):
        super().__init__();self.window=window;self.preview_item=None
        layout=QVBoxLayout(self);self.info=QLabel("Select a track and frame");self.info.setWordWrap(True);layout.addWidget(self.info)
        for label,handler in (("Load observed box",self.load),("Correct observed box",lambda:self.change("correct")),
                ("Delete interior box",lambda:self.change("delete")),("Restore interior box",lambda:self.change("restore")),
                ("Undo box revision",lambda:self.change("undo")),("Redo box revision",lambda:self.change("redo")),
                ("Preview interpolation (not data)",self.preview)):
            b=QPushButton(label);layout.addWidget(b);b.clicked.connect(lambda _,f=handler:window.guarded(f))
        window.frame_changed.connect(self.clear);window.scope_changed.connect(self.clear);window.research_changed.connect(self.clear)
    def clear(self):
        if self.preview_item is not None:
            self.window.viewer.surface.scene().removeItem(self.preview_item);self.preview_item=None
        self.info.setText("Select a track and frame")
    def target(self):
        ctx=self.window.workspace.capture_context();record=self.window.tracks.selected()
        boxes=BoundingBoxService(self.window.db()).list_boxes(ctx.scope.project_id,ctx.scope.video_id,record.track.track_id,include_deleted=True,after_frame=ctx.frame_index-1,limit=1)
        if not boxes or boxes[0].frame_number!=ctx.frame_index:raise ValueError("No persistent geometry here")
        return ctx,record,boxes[0]
    def load(self):
        self.window.viewer.pause()
        _,_,box=self.target()
        if not box.is_active:raise ValueError("Restore deleted box first")
        self.window.viewer.surface.set_draw_mode(True)
        self.window.viewer.surface.set_draft(box.coordinates[:2],box.coordinates[2:])
    def change(self,op):
        self.window.viewer.pause();ctx,r,b=self.target()
        if op!="correct" and ctx.frame_index in (r.first_frame,r.last_observed_frame):
            raise ValueError("Capture boundary geometry is protected")
        key=ctx.scope.project_id,ctx.scope.video_id,r.track.track_id,b.box_id
        options=dict(operation=op,expected_revision=b.revision,confirmed=True,reviewer_id=self.window.scope_panel.actor(),reason="Researcher-reviewed geometry edit")
        if op in ("undo","redo"):
            RevisionService(self.window.db()).apply(*key,**options)
        else:
            if op=="correct":options["coordinates"]=self.window.tracks.draft().xyxy
            BoundingBoxService(self.window.db()).change(*key,**options)
        self.window.tracks.changed(r.track.track_id)
    def preview(self):
        self.window.viewer.pause();self.clear();ctx=self.window.workspace.capture_context();record=self.window.tracks.selected()
        coords,left,right=interpolation(self.window.db(),ctx.scope,record.track.track_id,ctx.frame_index)
        x1,y1,x2,y2=coords;item=QGraphicsRectItem(QRectF(x1,y1,x2-x1,y2-y1))
        pen=QPen(QColor("#fdad41"),2,Qt.DashLine);pen.setCosmetic(True);item.setPen(pen);item.setZValue(50)
        self.window.viewer.surface.scene().addItem(item);self.preview_item=item
        self.info.setText(f"Unreviewed linear prediction from frames {left}–{right}. Inspect the actual frame and draw an observed box if warranted. Nothing saved.")

def install(window):
    window.keyframes=KeyframePanel(window)
    window.add_panel("Keyframes","Keyframes and revision",window.keyframes,Qt.RightDockWidgetArea)
