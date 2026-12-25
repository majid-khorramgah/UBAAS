"""Research geometry overlays, distinct from editable drafts and AI proposals."""
from dataclasses import dataclass
from PySide6.QtCore import Qt,QRectF,QPointF
from PySide6.QtGui import QPen,QColor,QPainterPath,QFont
from PySide6.QtWidgets import QWidget,QVBoxLayout,QCheckBox,QGraphicsRectItem,QGraphicsSimpleTextItem,QGraphicsPathItem
from sqlalchemy import select
from src.database.models import Track,Video,ResearchBoundingBox

@dataclass(frozen=True)
class OverlayBox:
    track_id:int
    label:str
    frame:int
    xyxy:tuple

def read_boxes(factory,scope,first,last):
    with factory() as s:
        rows=s.execute(select(ResearchBoundingBox,Track.track_code).join(Track,Track.id==ResearchBoundingBox.track_id)
            .join(Video,Video.id==Track.video_id)
            .where(Video.id==scope.video_id,Video.project_id==scope.project_id,Video.archived_at.is_(None),
                   Track.is_active.is_(True),ResearchBoundingBox.is_active.is_(True),
                   ResearchBoundingBox.frame_number.between(first,last))
            .order_by(ResearchBoundingBox.frame_number,Track.id).limit(5000))
        return tuple(OverlayBox(b.track_id,label,b.frame_number,(b.x1,b.y1,b.x2,b.y2)) for b,label in rows)

class OverlayPanel(QWidget):
    def __init__(self,window):
        super().__init__();self.window=window;self.items=[]
        layout=QVBoxLayout(self)
        self.boxes=QCheckBox("Reviewed boxes");self.ids=QCheckBox("Track IDs");self.paths=QCheckBox("Recent observed paths")
        self.boxes.setChecked(True);self.ids.setChecked(True)
        for c in (self.boxes,self.ids,self.paths):
            layout.addWidget(c);c.toggled.connect(self.refresh)
        window.frame_changed.connect(self.refresh);window.scope_changed.connect(self.refresh);window.research_changed.connect(self.refresh)
    def clear(self):
        for item in self.items:self.window.viewer.surface.scene().removeItem(item)
        self.items=[]
    def add(self,item):
        item.setZValue(10);self.window.viewer.surface.scene().addItem(item);self.items.append(item)
    def refresh(self):
        self.clear()
        state=self.window.workspace.state
        if not state.frame_ready or not any(c.isChecked() for c in (self.boxes,self.ids,self.paths)):return
        try:
            boxes=read_boxes(self.window.db(),state.scope,max(0,state.frame_index-100) if self.paths.isChecked() else state.frame_index,state.frame_index)
        except Exception:
            self.window.statusBar().showMessage("Research overlays unavailable")
            return
        colors=["#6be3a7","#64c8f2","#e9bc6a","#dc8bfa"]
        paths={}
        for b in boxes:
            x1,y1,x2,y2=b.xyxy;pen=QPen(QColor(colors[b.track_id%len(colors)]),2);pen.setCosmetic(True)
            paths.setdefault(b.track_id,[]).append((b.frame,(x1+x2)/2,(y1+y2)/2))
            if b.frame!=state.frame_index:continue
            if self.boxes.isChecked():
                item=QGraphicsRectItem(QRectF(x1,y1,x2-x1,y2-y1));item.setPen(pen);self.add(item)
            if self.ids.isChecked():
                text=QGraphicsSimpleTextItem(b.label);text.setBrush(pen.color());text.setPos(x1,y1);self.add(text)
        if self.paths.isChecked():
            for track,points in paths.items():
                path=QPainterPath();prior=None
                for frame,x,y in points:
                    if prior is None or frame!=prior+1:path.moveTo(x,y)
                    else:path.lineTo(x,y)
                    prior=frame
                item=QGraphicsPathItem(path);pen=QPen(QColor(colors[track%len(colors)]),2);pen.setCosmetic(True);item.setPen(pen);self.add(item)

def install(window):
    window.overlays=OverlayPanel(window)
    window.add_panel("Overlays","Video overlays",window.overlays,Qt.RightDockWidgetArea)
