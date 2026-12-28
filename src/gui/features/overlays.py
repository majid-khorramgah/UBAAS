"""Research geometry overlays, distinct from editable drafts and AI proposals."""
from dataclasses import dataclass
import json
from src.annotation.overlay_preferences import FLAGS,BOUNDS,validate_overlay
from PySide6.QtCore import Qt,QRectF,QPointF
from PySide6.QtGui import QPen,QColor,QPainterPath,QFont,QBrush
from PySide6.QtWidgets import QWidget,QVBoxLayout,QCheckBox,QGraphicsRectItem,QGraphicsSimpleTextItem,QGraphicsPathItem,QSpinBox,QComboBox,QColorDialog,QPushButton
from sqlalchemy import select,or_,and_
from src.database.models import Track,Video,ResearchBoundingBox,Trajectory,TrajectoryPoint,BehaviouralEvent,BehaviourCategory,EventSubject
from src.gui.features.track_colors import track_color

@dataclass(frozen=True)
class OverlayBox:
    track_id:int
    label:str
    frame:int
    xyxy:tuple
    subject_id:int|None=None

def read_boxes(factory,scope,first,last):
    with factory() as s:
        rows=s.execute(select(ResearchBoundingBox,Track.track_code,Track.subject_id).join(Track,Track.id==ResearchBoundingBox.track_id)
            .join(Video,Video.id==Track.video_id)
            .where(Video.id==scope.video_id,Video.project_id==scope.project_id,Video.archived_at.is_(None),
                   Track.is_active.is_(True),ResearchBoundingBox.is_active.is_(True),
                   ResearchBoundingBox.frame_number.between(first,last))
            .order_by(ResearchBoundingBox.frame_number,Track.id))
        return tuple(OverlayBox(b.track_id,label,b.frame_number,(b.x1,b.y1,b.x2,b.y2),sid) for b,label,sid in rows)

class OverlayPanel(QWidget):
    def __init__(self,window):
        super().__init__();self.window=window;self.items=[]
        layout=QVBoxLayout(self)
        self.boxes=QCheckBox("Reviewed boxes");self.ids=QCheckBox("Track IDs");self.paths=QCheckBox("Recent observed paths")
        self.boxes.setChecked(True);self.ids.setChecked(True)
        for c in (self.boxes,self.ids,self.paths):
            layout.addWidget(c);c.toggled.connect(self.refresh)
        self.behaviours=QCheckBox("Active behaviour labels (track / subject / shared)");layout.addWidget(self.behaviours);self.behaviours.toggled.connect(self.refresh)
        self.points=QCheckBox("Stored trajectory points");self.lines=QCheckBox("Stored trajectory lines")
        self.arrows=QCheckBox("Movement direction arrows");self.selected_only=QCheckBox("Selected track only")
        self.endpoints=QCheckBox("First/last stored point markers (not proof of entry/exit)");layout.addWidget(self.endpoints);self.endpoints.toggled.connect(self.refresh)
        self.opacity=QSpinBox();self.opacity.setRange(10,100);self.opacity.setValue(100);self.opacity.setPrefix("Overlay opacity %: ");layout.addWidget(self.opacity);self.opacity.valueChanged.connect(self.refresh)
        self.font=QSpinBox();self.font.setRange(6,72);self.font.setValue(11);self.font.setPrefix("Label font: ");layout.addWidget(self.font);self.font.valueChanged.connect(self.refresh)
        self.point_color=None
        color=QPushButton("Point colour override");layout.addWidget(color);color.clicked.connect(self.choose_point_color)
        reset=QPushButton("Use track colour for points");layout.addWidget(reset);reset.clicked.connect(self.reset_point_color)
        self.first=QSpinBox();self.last=QSpinBox()
        for w,prefix in ((self.first,"Custom first frame: "),(self.last,"Custom last frame: ")):
            w.setRange(0,2000000000);w.setPrefix(prefix);layout.addWidget(w);w.valueChanged.connect(self.refresh)
        self.range=QComboBox()
        for name,value in (("Recent 100 frames",100),("Past to playhead",-1),("Full stored path",0),("Custom frame range",-2)):self.range.addItem(name,value)
        self.thickness=QSpinBox();self.thickness.setRange(1,12);self.thickness.setValue(2);self.thickness.setPrefix("Line width: ")
        self.point_size=QSpinBox();self.point_size.setRange(1,20);self.point_size.setValue(4);self.point_size.setPrefix("Point radius: ")
        for c in (self.points,self.lines,self.arrows,self.selected_only):
            layout.addWidget(c);c.toggled.connect(self.refresh)
        for c in (self.range,self.thickness,self.point_size):
            layout.addWidget(c)
        self.range.currentIndexChanged.connect(self.refresh);self.thickness.valueChanged.connect(self.refresh);self.point_size.valueChanged.connect(self.refresh)
        window.frame_changed.connect(self.refresh);window.scope_changed.connect(self.refresh);window.research_changed.connect(self.refresh)
        try:
            stored=json.loads(str(window.settings.value("overlay_preferences","null")))
            if stored is not None:self.apply_profile(stored)
        except (ValueError,TypeError):pass
        for key in FLAGS:getattr(self,key).toggled.connect(self.persist)
        for key in BOUNDS:getattr(self,key).valueChanged.connect(self.persist)
        self.range.currentIndexChanged.connect(self.persist)
    def profile(self):
        return {**{k:getattr(self,k).isChecked() for k in FLAGS},**{k:getattr(self,k).value() for k in BOUNDS},"range":self.range.currentData(),"point_color":self.point_color.name() if self.point_color else None}
    def persist(self,*_):self.window.settings.setValue("overlay_preferences",json.dumps(self.profile()))
    def apply_profile(self,data):
        data=validate_overlay(data);widgets=[getattr(self,k) for k in (*FLAGS,*BOUNDS,"range")];blocked=[w.blockSignals(True) for w in widgets]
        try:
            for k in FLAGS:getattr(self,k).setChecked(data[k])
            for k in BOUNDS:getattr(self,k).setValue(data[k])
            self.range.setCurrentIndex(self.range.findData(data["range"]));self.point_color=QColor(data["point_color"]) if data["point_color"] else None
        finally:
            for w,b in zip(widgets,blocked):w.blockSignals(b)
        self.persist();self.refresh()

    def choose_point_color(self):
        c=QColorDialog.getColor(self.point_color or QColor("#42d9c8"),self,"Point colour")
        if c.isValid():self.point_color=c;self.persist();self.refresh()
    def reset_point_color(self):
        self.point_color=None;self.persist();self.refresh()
    def clear(self):
        for item in self.items:self.window.viewer.surface.scene().removeItem(item)
        self.items=[]
    def add(self,item):
        item.setZValue(10);item.setOpacity(self.opacity.value()/100);self.window.viewer.surface.scene().addItem(item);self.items.append(item)
    def refresh(self):
        self.clear()
        state=self.window.workspace.state
        if not state.frame_ready or not any(c.isChecked() for c in (self.boxes,self.ids,self.paths,self.points,self.lines,self.arrows,self.behaviours,self.endpoints)):return
        try:
            boxes=read_boxes(self.window.db(),state.scope,max(0,state.frame_index-100) if self.paths.isChecked() else state.frame_index,state.frame_index)
        except Exception:
            self.window.statusBar().showMessage("Research overlays unavailable")
            return
        selected=getattr(self.window.viewer.surface,"active_track",None)
        labels={}
        if self.behaviours.isChecked():
            try:
                timestamp=state.scope.timestamp(state.frame_index)
                timeline=getattr(self.window,"timeline",None)
                drafts={}
                if timeline is not None and timeline.panel.snapshot is not None and (timeline.panel.snapshot.project_id,timeline.panel.snapshot.video_id)==(state.scope.project_id,state.scope.video_id):
                    drafts=dict(timeline.panel.canvas.pending)
                    if timeline.panel.canvas.live and timeline.panel.canvas.live[1].valid:
                        eid,draft=timeline.panel.canvas.live;drafts[eid]=draft
                with self.window.db()() as s:
                    rows=tuple(s.execute(select(BehaviouralEvent,BehaviourCategory.code).join(BehaviourCategory).where(
                        BehaviouralEvent.project_id==state.scope.project_id,BehaviouralEvent.video_id==state.scope.video_id,
                        or_(and_(BehaviouralEvent.validation_status.in_(("pending","approved")),
                        BehaviouralEvent.start_time<=timestamp,BehaviouralEvent.end_time>=timestamp),BehaviouralEvent.id.in_(tuple(drafts))))))
                    shared=[e.id for e,_ in rows if e.is_multi_subject]
                    members={}
                    if shared:
                        for eid,sid in s.execute(select(EventSubject.event_id,EventSubject.subject_id).where(EventSubject.project_id==state.scope.project_id,EventSubject.event_id.in_(shared))):
                            members.setdefault(eid,[]).append(sid)
                    from src.annotation.active_labels import labels_for_boxes
                    labels=labels_for_boxes(((b.track_id,b.subject_id) for b in boxes if b.frame==state.frame_index),
                        ((e.id,e.track_id,e.subject_id,members.get(e.id,()),(e.ethogram_snapshot or {}).get("code",code),
                          "draft" if e.id in drafts else e.validation_status) for e,code in rows
                         if e.id not in drafts or drafts[e.id].start<=timestamp<=drafts[e.id].end))
            except Exception:self.window.statusBar().showMessage("Behaviour labels unavailable")
        paths={}
        for b in boxes:
            if self.selected_only.isChecked() and b.track_id!=selected:continue
            x1,y1,x2,y2=b.xyxy;pen=QPen(track_color(self.window,b.track_id),self.thickness.value());pen.setCosmetic(True)
            paths.setdefault(b.track_id,[]).append((b.frame,(x1+x2)/2,(y1+y2)/2))
            if b.frame!=state.frame_index:continue
            if self.boxes.isChecked():
                item=QGraphicsRectItem(QRectF(x1,y1,x2-x1,y2-y1));item.setPen(pen);item.setData(0,b.track_id);item.setData(2,"observed_box");self.add(item)
            if self.ids.isChecked() or b.track_id in labels:
                label=(b.label if self.ids.isChecked() else "")+(" | "+", ".join(labels[b.track_id]) if b.track_id in labels else "")
                text=QGraphicsSimpleTextItem(label);text.setBrush(pen.color());text.setFont(QFont("Sans Serif",self.font.value()));text.setPos(x1,y1);text.setData(0,b.track_id);self.add(text)
        if self.paths.isChecked():
            for track,points in paths.items():
                path=QPainterPath();prior=None
                for frame,x,y in points:
                    if prior is None or frame!=prior+1:path.moveTo(x,y)
                    else:path.lineTo(x,y)
                    prior=frame
                item=QGraphicsPathItem(path);pen=QPen(track_color(self.window,track),self.thickness.value());pen.setCosmetic(True);item.setPen(pen);self.add(item)

        if self.points.isChecked() or self.lines.isChecked() or self.arrows.isChecked() or self.endpoints.isChecked():
            self.stored(state,selected)

    def stored(self,state,selected):
        from math import hypot
        span=self.range.currentData();first=max(0,state.frame_index-span) if span>0 else 0
        last=state.scope.frame_count-1 if span==0 else state.frame_index
        if span==-2:first,last=self.first.value(),min(self.last.value(),state.scope.frame_count-1)
        if first>last:return
        try:
            with self.window.db()() as s:
                q=select(TrajectoryPoint,Trajectory.track_id).join(Trajectory).join(Track).join(Video).where(
                    Video.id==state.scope.video_id,Video.project_id==state.scope.project_id,
                    Track.is_active.is_(True),TrajectoryPoint.is_active.is_(True),
                    TrajectoryPoint.frame_number.between(first,last))
                if self.selected_only.isChecked():q=q.where(Trajectory.track_id==selected)
                groups={}
                for p,tid in s.execute(q.order_by(Trajectory.track_id,TrajectoryPoint.frame_number)):
                    groups.setdefault(tid,[]).append((p.frame_number,p.x,p.y))
            for tid,points in groups.items():
                color=track_color(self.window,tid);pen=QPen(color,self.thickness.value());pen.setCosmetic(True)
                path=QPainterPath();prior=None
                for frame,x,y in points:
                    if prior is not None and frame==prior[0]+1:
                        path.lineTo(x,y)
                        if self.arrows.isChecked():
                            dx,dy=x-prior[1],y-prior[2];length=hypot(dx,dy)
                            if length>3:
                                ux,uy=dx/length,dy/length
                                arrow=QPainterPath(QPointF(x-8*ux+4*uy,y-8*uy-4*ux));arrow.lineTo(x,y);arrow.lineTo(x-8*ux-4*uy,y-8*uy+4*ux)
                                item=QGraphicsPathItem(arrow);item.setPen(pen);self.add(item)
                    else:path.moveTo(x,y)
                    prior=frame,x,y
                    if self.points.isChecked():
                        radius=self.point_size.value()
                        pc=self.point_color or color
                        item=self.window.viewer.surface.scene().addEllipse(x-radius,y-radius,2*radius,2*radius,QPen(pc),QBrush(pc))
                        item.setOpacity(self.opacity.value()/100)
                        item.setData(0,tid);item.setData(1,frame);item.setZValue(25);self.items.append(item)
                if self.lines.isChecked():
                    item=QGraphicsPathItem(path);item.setPen(pen);self.add(item)
                if self.endpoints.isChecked() and span==0 and points:
                    for label,(frame,x,y),color in (("First observed",points[0],QColor("#29a56c")),("Last observed",points[-1],QColor("#d98236"))):
                        label_item=QGraphicsSimpleTextItem(label);label_item.setBrush(color);label_item.setFont(QFont("Sans Serif",self.font.value()));label_item.setPos(x,y);label_item.setData(0,tid);label_item.setData(1,frame);self.add(label_item)

        except Exception:self.window.statusBar().showMessage("Stored trajectory overlay unavailable")

def install(window):
    window.overlays=OverlayPanel(window)
    window.add_panel("Overlays","Video overlays",window.overlays,Qt.RightDockWidgetArea)
