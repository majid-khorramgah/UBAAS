"""Embeddable Qt timeline with explicit preview/apply, no direct database writes."""
from PySide6.QtCore import Qt, Signal, QRectF, QPointF
from src.annotation.live_timeline import live_interval
from dataclasses import dataclass,asdict,replace
from src.annotation.timeline_drafts import DraftLedger
from src.annotation.lane_preferences import lane_key,LanePreference,decode_preferences,presentation_groups
from src.annotation.timeline import TimelineRow
from PySide6.QtGui import QPainter,QColor,QPen,QPolygonF
from PySide6.QtWidgets import (QWidget,QVBoxLayout,QHBoxLayout,QLabel,QLineEdit,
    QComboBox,QPushButton,QScrollArea,QSlider,QCheckBox,QMessageBox)
from src.gui.compact_controls import CompactControls
from src.annotation import (TimelineSnapshot,TimelineOperation,TimelineSegmentPolicy,
    TimelineEdit,ValidationStatus,EventKind,layout_rows,edited_interval)


@dataclass(frozen=True)
class NewLane:
    """Explicit, detached category/identity selection. No event until saved."""
    key: tuple
    label: str
    color: str
    kind: EventKind
    bounds: tuple
    category: object
    track_id: int | None
    subject_id: int | None
    identity_revision: int
    assigned_subject_id: int|None=None

@dataclass(frozen=True)
class EmptyRow:
    lane: tuple
    level: int
    events: tuple
    creation: NewLane|None=None
    label: str|None=None
    layout_key: str|None=None
    locked: bool=False
    collapsed: bool=False

def behaviour_rows(rows,lanes):
    """Reuse one identity/behaviour lane, with additional subrows for overlap."""
    groups={}
    for row in rows:
        for e in row.events:
            key=("track",e.track_id,e.code,e.kind) if e.track_id is not None else (row.lane[0],row.lane[1],e.code,e.kind)
            groups.setdefault(key,{})[e.target.event_id]=e
    creations={}
    for lane in lanes:
        key=("track",lane.track_id,lane.category.code,lane.kind) if lane.track_id is not None else ("subject",lane.subject_id,lane.category.code,lane.kind)
        groups.setdefault(key,{})
        creations[key]=lane
    result=[]
    for (mode,ident,code,kind),events in groups.items():
        key=mode,ident,code,kind
        levels=[]
        for e in sorted(events.values(),key=lambda x:(x.start,x.end,x.target.event_id)):
            for level in levels:
                if level[-1].end<e.start:level.append(e);break
            else:levels.append([e])
        for i,level in enumerate(levels or [[]]):
            label=f"{mode[0].upper()}{ident} · {code}"+(f" ({i+1})" if i else "")
            result.append(EmptyRow((mode,ident),i,tuple(level),creations.get(key) if i==0 else None,label,lane_key(mode,ident,code,kind)))
    return tuple(result)


class TimelineCanvas(QWidget):
    event_selected=Signal(object)
    gesture_starting=Signal()
    time_proposed=Signal(object,float)
    seek_requested=Signal(float)
    live_requested=Signal(float)
    drag_finished=Signal(float)
    drag_cancelled=Signal(float)
    draft_changed=Signal(object,object)
    new_draft_changed=Signal(object,object,bool)
    event_menu_requested=Signal(object,object)
    event_edit_requested=Signal(object)
    observed_frame_requested=Signal(int,int)
    LEFT=128
    TOP=42
    ROW=36

    def __init__(self,parent=None):
        super().__init__(parent)
        self.snapshot=None;self.rows=();self.selected=None;self.playhead=0
        self.lo=0.;self.hi=1.;self.hits=[];self.drag=None;self.ghost=None
        self.coverage={};self.coverage_samples={};self.track_subjects={};self.locked_ids=set();self.fps=None;self.clamp=False;self.live=None;self.new_drag=None;self.new_draft=None;self.origin_playhead=0;self.offset=0;self.identity_track=None;self.time_precision=3;self.time_clock=False;self.pending={};self._cancelling_gesture=False
        self.setFocusPolicy(Qt.StrongFocus)
        self.setMouseTracking(True)
        self.setMinimumWidth(360)

    def set_content(self,snapshot,rows,lo,hi):
        self.snapshot=snapshot;self.rows=rows;self.lo=lo;self.hi=hi
        self.locked_ids={e.target.event_id for row in rows if getattr(row,"locked",False) or getattr(row,"collapsed",False) for e in row.events}
        self.drag=None;self.ghost=None;self.live=None;self.new_drag=None;self.new_draft=None;self.hits=[]
        self.setMinimumHeight(max(160,self.TOP+len(rows)*self.ROW+8))
        self.update()

    def x_at(self,t):
        return self.LEFT+(t-self.lo)/(self.hi-self.lo)*max(1,self.width()-self.LEFT-12)

    def time_at(self,x):
        return self.lo+(x-self.LEFT)/max(1,self.width()-self.LEFT-12)*(self.hi-self.lo)

    def paintEvent(self,_):
        p=QPainter(self);p.setRenderHint(QPainter.RenderHint.Antialiasing)
        pal=self.palette();p.fillRect(self.rect(),pal.base())
        p.setPen(pal.text().color());p.drawText(10,25,"Subject / Track")
        self.hits=[]
        from src.annotation.time_display import format_time
        tick_count=max(2,min(6,(self.width()-self.LEFT)//(145 if self.time_clock else 100)+1))
        for i in range(tick_count):
            t=self.lo+(self.hi-self.lo)*i/(tick_count-1);x=self.x_at(t)
            p.setPen(pal.mid().color());p.drawLine(QPointF(x,32),QPointF(x,self.height()))
            p.setPen(pal.text().color())
            p.drawText(QRectF(x-70,4,140,23),Qt.AlignmentFlag.AlignCenter,format_time(max(0,t),self.time_precision,clock=self.time_clock))
        active=self.snapshot.event(self.selected) if self.snapshot and self.selected is not None else None
        tid=active.track_id if active and active.track_id is not None else self.identity_track
        bounds=self.coverage.get(tid)
        if bounds:
            l=max(self.LEFT,min(self.width()-12,self.x_at(bounds[0])))
            r=max(self.LEFT,min(self.width()-12,self.x_at(bounds[1])))
            p.fillRect(QRectF(self.LEFT,30,max(0,l-self.LEFT),self.height()-30),QColor(120,50,50,38))
            p.fillRect(QRectF(r,30,max(0,self.width()-12-r),self.height()-30),QColor(120,50,50,38))
            p.fillRect(QRectF(l,30,max(1,r-l),8),QColor(90,120,145,95))
            # The neutral strip is the track span, green frames have observed boxes.
            # Unobserved gaps are unknown, not a claim that the person was absent.
            if self.fps:
                for first,last in self.coverage_samples.get(tid,()):
                    a=max(l,self.x_at(first/self.fps));b=min(r,self.x_at((last+1)/self.fps))
                    if b>=a and b>=l and a<=r:p.fillRect(QRectF(a,30,max(1,b-a),8),QColor("#29916b"))
        # Only visit visible rows of the scroll area's child (including a small
        # margin), while retaining hit regions across partial repaint events.
        visible=self.visibleRegion().boundingRect()
        first=max(0,(visible.top()-self.TOP)//self.ROW)
        last=min(len(self.rows),max(first,(visible.bottom()-self.TOP)//self.ROW+2))
        for idx in range(first,last):
            row=self.rows[idx];y=self.TOP+idx*self.ROW
            if idx%2:p.fillRect(QRectF(0,y,self.LEFT,self.ROW),pal.alternateBase())
            label=f"{row.lane[0].title()} {row.lane[1]}" if row.lane[0]!="unassigned" else "Unassigned"
            creation=getattr(row,"creation",None)
            if row.lane[0]=="coverage":
                bounds=self.coverage.get(row.lane[1])
                if bounds:
                    l=max(self.LEFT,self.x_at(bounds[0]));r=min(self.width()-12,self.x_at(bounds[1]))
                    if r>=l:p.fillRect(QRectF(l,y+6,max(2,r-l),self.ROW-12),QColor(90,120,145,95))
                    if self.fps:
                        for first,last in self.coverage_samples.get(row.lane[1],()):
                            a=max(self.LEFT,self.x_at(first/self.fps));b=min(self.width()-12,self.x_at((last+1)/self.fps))
                            if b>=a and b>=self.LEFT and a<=self.width()-12:
                                p.fillRect(QRectF(a,y+6,max(2,b-a),self.ROW-12),QColor("#29916b"))
                                for frame in {first,last}:
                                    x=self.x_at(frame/self.fps)
                                    if self.LEFT<=x<=self.width()-12:
                                        p.setPen(QPen(QColor("#c1e6de"),2));p.drawLine(QPointF(x,y+3),QPointF(x,y+self.ROW-3))

            if getattr(row,"label",None):label=row.label
            elif creation:label=creation.label
            elif row.level:label=f"  ↳ {row.level+1}"
            p.setPen(pal.text().color());p.drawText(QRectF(8,y,116,self.ROW),Qt.AlignmentFlag.AlignVCenter,label)
            p.setPen(pal.mid().color());p.drawLine(QPointF(0,y+self.ROW),QPointF(self.width(),y+self.ROW))
            if creation:
                l=max(self.LEFT,self.x_at(creation.bounds[0]));r=min(self.width()-12,self.x_at(creation.bounds[1]))
                if r>l:p.fillRect(QRectF(l,y+2,r-l,self.ROW-4),QColor(60,130,100,24))
                if self.new_draft and self.new_draft[0]==creation:
                    _,a,b,valid=self.new_draft
                    l=max(self.LEFT,self.x_at(a));r=min(self.width()-12,self.x_at(b))
                    p.setPen(QPen(QColor("#b74d56") if not valid else QColor(creation.color),2))
                    p.setBrush(QColor(creation.color) if valid else QColor("#b74d56"))
                    if r>=l:p.drawRoundedRect(QRectF(l,y+5,max(5,r-l),self.ROW-10),4,4)
            for e in row.events:
                if getattr(row,"collapsed",False):continue
                draft=self.live[1] if self.live and self.live[0]==e.target.event_id else self.pending.get(e.target.event_id)
                a,b=(draft.start,draft.end) if draft else (e.start,e.end)
                if max(a,b)<self.lo or min(a,b)>self.hi:continue
                l=max(self.LEFT,self.x_at(min(a,b)));r=min(self.width()-12,self.x_at(max(a,b)))
                c=QColor(e.color)
                if not c.isValid():c=QColor("#527a9a")
                border=QColor("#d49a27" if e.status is ValidationStatus.PENDING else
                              "#29916b" if e.status is ValidationStatus.APPROVED else "#b74d56")
                if draft and not draft.valid:c=QColor("#b74d56");border=QColor("#ff6262")
                p.setPen(QPen((border if draft and not draft.valid else pal.highlight().color()) if e.target.event_id==self.selected else border,
                              3 if e.target.event_id==self.selected else 2))
                p.setBrush(c)
                if e.kind is EventKind.INSTANTANEOUS:
                    x=max(self.LEFT,min(self.width()-12,l));cy=y+self.ROW/2
                    p.drawPolygon(QPolygonF([QPointF(x,cy-9),QPointF(x+7,cy),QPointF(x,cy+9),QPointF(x-7,cy)]))
                    hit=QRectF(x-8,cy-12,16,24)
                else:
                    # Minimum pixel hit area, never changes time coordinates.
                    hit=QRectF(l,y+5,max(5,r-l),self.ROW-10)
                    p.drawRoundedRect(hit,4,4)
                    text_color=QColor("black") if c.lightness()>145 else QColor("white")
                    p.setPen(text_color)
                    p.save();p.setClipRect(hit)
                    label=p.fontMetrics().elidedText(f"{e.code} #{e.target.event_id} · {'unsaved draft' if draft else e.status.value}",
                        Qt.TextElideMode.ElideRight,max(0,int(hit.width()-9)))
                    p.drawText(hit.adjusted(6,0,-3,0),Qt.AlignmentFlag.AlignVCenter,label)
                    p.restore()
                self.hits.append((hit,replace(e,start=a,end=b) if draft and draft.valid else e))
        if self.lo<=self.playhead<=self.hi:
            x=self.x_at(self.playhead);p.setPen(QPen(pal.highlight().color(),2))
            p.drawLine(QPointF(x,28),QPointF(x,self.height()))
        p.end()

    def mousePressEvent(self,event):
        pos=event.position()
        if event.button()==Qt.MouseButton.RightButton:
            e=next((e for rect,e in reversed(self.hits) if rect.contains(pos)),None)
            if e is not None:self.event_menu_requested.emit(e,event.globalPosition().toPoint())
            return
        if event.button()!=Qt.MouseButton.LeftButton:return
        for rect,e in reversed(self.hits):
            if rect.contains(pos):
                if e.target.event_id in self.locked_ids:self.event_selected.emit(e.target.event_id);return
                self.setFocus();self.origin_playhead=self.playhead
                self.gesture_starting.emit()
                if self.selected!=e.target.event_id:self.event_selected.emit(e.target.event_id)
                op=TimelineOperation.MOVE
                if e.kind is EventKind.DURATION and rect.width()>=18:
                    if e.start>=self.lo and abs(pos.x()-self.x_at(e.start))<=7:op=TimelineOperation.RESIZE_START
                    elif e.end<=self.hi and abs(pos.x()-self.x_at(e.end))<=7:op=TimelineOperation.RESIZE_END
                self.drag=(e,op,pos.x());self.offset=max(0,min(e.end-e.start,self.time_at(pos.x())-e.start));self.live=None;return
        row_index=int((pos.y()-self.TOP)//self.ROW)
        if self.snapshot and pos.x()>=self.LEFT and 0<=row_index<len(self.rows):
            lane=getattr(self.rows[row_index],"creation",None)
            if lane is not None and not getattr(self.rows[row_index],"locked",False):
                self.setFocus();self.origin_playhead=self.playhead;self.live=None
                t=self._snapped(self.time_at(pos.x()))
                if self.clamp:t=max(lane.bounds[0],min(lane.bounds[1],t))
                self.new_drag=(lane,t)
                self._new_drag(pos.x());return
        if self.snapshot and pos.x()>=self.LEFT:
            self.seek_requested.emit(max(0,min(self.snapshot.duration,self.time_at(pos.x()))))

    def mouseDoubleClickEvent(self,event):
        if event.button()==Qt.MouseButton.LeftButton:
            pos=event.position();idx=int((pos.y()-self.TOP)//self.ROW)
            if self.snapshot and self.fps and pos.x()>=self.LEFT and 0<=idx<len(self.rows) and self.rows[idx].lane[0]=="coverage":
                from src.annotation.time_display import nearest_observed_frame
                tid=self.rows[idx].lane[1]
                try:frame=nearest_observed_frame(max(0,round(self.time_at(pos.x())*self.fps)),self.coverage_samples.get(tid,()))
                except ValueError:return
                self.observed_frame_requested.emit(tid,frame);event.accept();return
            e=next((e for rect,e in reversed(self.hits) if rect.contains(event.position())),None)
            if e is not None and e.target.event_id not in self.locked_ids:
                self.drag=None;self.event_edit_requested.emit(e);event.accept();return
        super().mouseDoubleClickEvent(event)

    def _drag_value(self,x):
        e,op,origin=self.drag
        base=e.end if op is TimelineOperation.RESIZE_END else e.start
        return base+(self.time_at(x)-self.time_at(origin))

    def _snapped(self,t):
        return round(t*self.fps)/self.fps if self.fps else t

    def _new_drag(self,x):
        lane,t=self.new_drag;v=self._snapped(self.time_at(x))
        if self.clamp:
            v=max(lane.bounds[0],min(lane.bounds[1],v))
        a,b=(t,t) if lane.kind is EventKind.INSTANTANEOUS else tuple(sorted((t,v)))
        valid=lane.bounds[0]<=a<=b<=lane.bounds[1] and (a<b or lane.kind is EventKind.INSTANTANEOUS)
        self.new_draft=(lane,a,b,valid)
        self.new_draft_changed.emit(lane,(a,b,valid),False)
        self.live_requested.emit(t if lane.kind is EventKind.INSTANTANEOUS else v);self.update()

    def mouseMoveEvent(self,event):
        if self.new_drag:
            self._new_drag(event.position().x());return
        if self.drag is None:
            hover=next((e for r,e in reversed(self.hits) if r.contains(event.position())),None)
            self.setCursor(Qt.CursorShape.PointingHandCursor if hover else Qt.CursorShape.ArrowCursor)
            self.setToolTip(f"{hover.code} #{hover.target.event_id} | {hover.start:g}–{hover.end:g}s | {hover.status.value}" if hover else "")
            return
        self._update_drag(event.position().x())

    def _update_drag(self,x):
        e,op,_=self.drag
        result=live_interval(e,op,self._drag_value(x),self.snapshot.duration,
            bounds=self.coverage.get(e.track_id),fps=self.fps,clamp=self.clamp,grabbed_offset=self.offset)
        self.live=(e.target.event_id,result);self.draft_changed.emit(op,result)
        self.live_requested.emit(result.scrub);self.update()
        return result

    def mouseReleaseEvent(self,event):
        if event.button()!=Qt.MouseButton.LeftButton:return
        if self.new_drag:
            self._new_drag(event.position().x())
            lane,a,b,valid=self.new_draft
            self.new_drag=None
            self.new_draft_changed.emit(lane,(a,b,valid),True)
            v=self._snapped(self.time_at(event.position().x()))
            if self.clamp:v=max(lane.bounds[0],min(lane.bounds[1],v))
            self.drag_finished.emit(v if lane.kind is EventKind.DURATION else a)
            return
        if self.drag is None:return
        e,op,x=self.drag
        if abs(event.position().x()-x)>=3 or self.live:
            result=self._update_drag(event.position().x());self.drag=None
            self.time_proposed.emit(op,result.target);self.drag_finished.emit(result.scrub)
        else:self.drag=None;self.live=None;self.update()

    def cancel_draft(self):
        self._cancelling_gesture=bool(self.drag or self.new_drag)
        self.drag=None;self.live=None;self.ghost=None;self.new_drag=None;self.new_draft=None;self.update()
        self.drag_cancelled.emit(self.origin_playhead)
        self._cancelling_gesture=False

    def keyPressEvent(self,event):
        if event.key()==Qt.Key_Escape and (self.drag or self.live or self.new_drag or self.new_draft or self.selected in self.pending):
            self.cancel_draft();event.accept()
        else:super().keyPressEvent(event)


class TimelineEditorPanel(QWidget):
    save_requested=Signal(object)
    seek_requested=Signal(float)
    reload_requested=Signal()
    add_lane_requested=Signal()
    create_requested=Signal(object,float,float,str,str)
    live_seek_requested=Signal(float)
    final_seek_requested=Signal(float)
    layout_changed=Signal(object)
    creation_lanes_changed=Signal(object)
    drafts_changed=Signal()

    def __init__(self,parent=None):
        super().__init__(parent)
        self.snapshot=None;self.selected=None;self.busy=False;self._gesture=False;self._last_draft=None;self.lanes=[];self.new_pending=None;self.fixed_view=None;self.identity_filter=None;self.lane_preferences=()
        self.drafts=DraftLedger();self._scope_drafts={};self._field_pending=None;self._field_invalid=False;self._saved_ids=()
        layout=QVBoxLayout(self);layout.setContentsMargins(4,4,4,4);layout.setSpacing(4)
        controls=CompactControls();layout.addLayout(controls)
        self.subject=QComboBox();self.category=QComboBox();self.status_filter=QComboBox()
        for label,widget in (("Subject",self.subject),("Behaviour",self.category),("Status",self.status_filter)):
            widget.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
            widget.setMinimumContentsLength(8)
            controls.add_field(label,widget,1)
        self.reload_button=QPushButton("Reload (keep drafts)");controls.addWidget(self.reload_button)
        self.add_lane=QPushButton("Add Lane");controls.addWidget(self.add_lane);self.add_lane.clicked.connect(self.add_lane_requested)
        self.remove_lane=QPushButton("Remove creation lanes");controls.addWidget(self.remove_lane);self.remove_lane.clicked.connect(self.clear_lanes)
        self.manage_lanes=QPushButton("Manage lanes");controls.addWidget(self.manage_lanes);self.manage_lanes.clicked.connect(self.edit_lane_layout)
        self.status_filter.addItem("All",None)
        for status in ValidationStatus:self.status_filter.addItem(status.value.title(),status.value)
        zoom=CompactControls();layout.addLayout(zoom)
        self.zoom=QSlider(Qt.Orientation.Horizontal);self.zoom.setRange(1,20);self.zoom.setValue(1)
        self.pan=QSlider(Qt.Orientation.Horizontal);self.pan.setRange(0,1000)
        self.zoom.setMinimumWidth(100);self.pan.setMinimumWidth(100)
        zoom.add_field("Zoom",self.zoom,1)
        zoom.add_field("Scroll",self.pan,1)
        self.group_behaviours=QCheckBox("Behaviour lanes");zoom.addWidget(self.group_behaviours)
        self.group_behaviours.toggled.connect(self._render)
        self.clamp=QCheckBox("Clamp drag to coverage");zoom.addWidget(self.clamp)
        self.cancel=QPushButton("Cancel draft");zoom.addWidget(self.cancel)
        self.follow=QCheckBox("Follow playhead");zoom.addWidget(self.follow)
        self.all_identities=QPushButton("All identities");zoom.addWidget(self.all_identities);self.all_identities.clicked.connect(lambda:self.set_identity_filter(None))
        self.clamp.toggled.connect(lambda checked:setattr(self.canvas,"clamp",checked))
        self.cancel.clicked.connect(lambda:self.canvas.cancel_draft())
        self.canvas=TimelineCanvas()
        scroll=QScrollArea();scroll.setWidgetResizable(True);scroll.setWidget(self.canvas);scroll.setMinimumHeight(120);layout.addWidget(scroll,1)
        pick=QHBoxLayout();layout.addLayout(pick)
        pick.addWidget(QLabel("Event"));self.event_picker=QComboBox();self.event_picker.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon);self.event_picker.setMinimumContentsLength(16);pick.addWidget(self.event_picker,1)
        self.info=QLabel("Select an event. Drag the body to move; drag an edge to resize.");self.info.setWordWrap(True);layout.addWidget(self.info)
        form=CompactControls();layout.addLayout(form)
        self.operation=QComboBox()
        for label,op in (("Move (new start)",TimelineOperation.MOVE),("Resize start",TimelineOperation.RESIZE_START),("Resize end",TimelineOperation.RESIZE_END)):
            self.operation.addItem(label,op.value)
        self.timestamp=QLineEdit()
        self.segment=QComboBox()
        for label,policy in (("Keep existing segment",TimelineSegmentPolicy.KEEP),("Resolve automatically",TimelineSegmentPolicy.AUTOMATIC),("Unassigned",TimelineSegmentPolicy.UNASSIGNED)):
            self.segment.addItem(label,policy.value)
        self.actor=QLineEdit();self.reason=QLineEdit()
        self.timestamp.setMaximumWidth(110);self.actor.setMinimumWidth(80);self.reason.setMinimumWidth(110)
        for combo,length in ((self.operation,17),(self.segment,21)):
            combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon);combo.setMinimumContentsLength(length)
        self.confirm=QCheckBox("Reconfirm recorded operational cues for every interval being applied")
        for label,widget in (("Operation",self.operation),("Target time (s)",self.timestamp),
            ("Segment",self.segment),("Researcher",self.actor),("Reason",self.reason)):
            form.add_field(label,widget,1 if widget is self.reason else 0)
        self.preview=QLabel();self.preview.setWordWrap(True);layout.addWidget(self.preview)
        actions=CompactControls();layout.addLayout(actions);actions.addWidget(self.confirm)
        self.apply=QPushButton("Apply selected");actions.addWidget(self.apply)
        draft_actions=actions
        self.draft_count=QLabel("0 drafts");draft_actions.addWidget(self.draft_count)
        self.apply_all=QPushButton("Apply all");draft_actions.addWidget(self.apply_all);self.apply_all.clicked.connect(lambda:self._save_all())
        self.undo_draft=QPushButton("Undo draft");draft_actions.addWidget(self.undo_draft);self.undo_draft.clicked.connect(lambda:self._undo_redo(False))
        self.redo_draft=QPushButton("Redo draft");draft_actions.addWidget(self.redo_draft);self.redo_draft.clicked.connect(lambda:self._undo_redo(True))
        self.discard_all=QPushButton("Discard all drafts");draft_actions.addWidget(self.discard_all);self.discard_all.clicked.connect(self._discard_all)
        self.create=QPushButton("Save pending new event");actions.addWidget(self.create);self.create.setEnabled(False);self.create.clicked.connect(self._create)
        self.canvas.new_draft_changed.connect(self._new_draft)
        for widget in (self.subject,self.category,self.status_filter):widget.currentIndexChanged.connect(self._filter_changed)
        for widget in (self.zoom,self.pan):widget.valueChanged.connect(self._manual_view)
        self.operation.currentIndexChanged.connect(self._operation_changed)
        self.timestamp.textChanged.connect(self._preview)
        self.timestamp.editingFinished.connect(self._stage_field)
        self.confirm.toggled.connect(self._preview)
        self.event_picker.currentIndexChanged.connect(self._pick_event)
        self.canvas.event_selected.connect(self.select_event)
        self.canvas.gesture_starting.connect(self._stage_field)
        self.canvas.time_proposed.connect(self._propose)
        self.canvas.seek_requested.connect(self._seek)
        self.canvas.live_requested.connect(self.live_seek_requested)
        self.canvas.drag_finished.connect(self.final_seek_requested)
        self.canvas.drag_cancelled.connect(self._cancel)
        self.canvas.draft_changed.connect(self._live)
        self.reload_button.clicked.connect(self.reload_requested)
        self.apply.clicked.connect(self._save)
        self.set_snapshot(None)

    def set_snapshot(self,snapshot,*,preserve_view=False):
        if snapshot is not None and not isinstance(snapshot,TimelineSnapshot):raise TypeError("Expected TimelineSnapshot")
        old_scope=(self.snapshot.project_id,self.snapshot.video_id) if self.snapshot else None
        new_scope=(snapshot.project_id,snapshot.video_id) if snapshot else None
        preserve=preserve_view and old_scope is not None and old_scope==new_scope
        prior_id=self.selected.target.event_id if preserve and self.selected else None
        values=(self.subject.currentData(),self.category.currentData(),self.status_filter.currentData()) if preserve else (None,None,None)
        playhead=self.canvas.playhead if preserve else 0
        reason=self.reason.text() if preserve else ""
        self._stage_field()
        if old_scope!=new_scope:
            if old_scope is not None:self._scope_drafts[old_scope]=self.drafts
            self.drafts=self._scope_drafts.setdefault(new_scope,DraftLedger()) if new_scope is not None else DraftLedger()
            self.lanes=[];self.identity_filter=None;self.canvas.identity_track=None
        elif not preserve:
            self.drafts.clear()
        self._field_pending=None;self._field_invalid=False
        if not preserve:self.fixed_view=None
        self.canvas.live=None;self.canvas.new_draft=None
        self.new_pending=None;self.create.setEnabled(False)
        self.snapshot=snapshot;self._last_draft=None;self.selected=None;self.canvas.selected=None;self.canvas.playhead=playhead;self.canvas.drag=None;self.canvas.new_drag=None
        self.busy=False;self._set_busy(False)
        for w in (self.subject,self.category):
            w.blockSignals(True);w.clear();w.addItem("All",None)
        if snapshot:
            for sid in sorted({i for e in snapshot.events for k,i in e.lanes if k=="subject"}):self.subject.addItem(str(sid),sid)
            for code in sorted({e.code for e in snapshot.events}):self.category.addItem(code,code)
        for w,value in zip((self.subject,self.category,self.status_filter),values):
            prior=w.blockSignals(True)
            w.setCurrentIndex(max(0,w.findData(value)))
            w.blockSignals(prior if w is self.status_filter else False)
        if not preserve:self.zoom.setValue(1);self.pan.setValue(0)
        elif self.fixed_view:
            lo,hi=self.fixed_view
            self.fixed_view=(lo,min(hi,snapshot.duration)) if lo<min(hi,snapshot.duration) else None
        self.info.setText("Select an event. Drag body to move, edge to resize; then confirm and save.")
        self._set_timestamp("");self.reason.setText(reason);self.confirm.setChecked(False)
        self._refresh_picker();self._render();self._preview()
        if prior_id is not None:self.select_event(prior_id,seek=False)

    def _set_busy(self,busy):
        self.busy=busy
        for widget in (self.canvas,self.reload_button,self.subject,self.category,self.status_filter,self.zoom,self.pan,
                       self.operation,self.timestamp,self.segment,self.actor,self.reason,self.confirm,self.event_picker):
            widget.setEnabled(not busy)
        self.apply.setEnabled(False)
        for widget in (self.apply_all,self.undo_draft,self.redo_draft,self.discard_all):
            widget.setEnabled(not busy)

    def _unconfigured_rows(self):
        if self.snapshot is None:return ()
        s=self.status_filter.currentData()
        projected=replace(self.snapshot,events=tuple(self.drafts.effective(e) for e in self.snapshot.events))
        rows=layout_rows(projected,subject_id=self.subject.currentData(),code=self.category.currentData(),
                           status=ValidationStatus(s) if s else None)
        lanes=self.lanes
        if self.identity_filter:
            kind,ident=self.identity_filter
            def matches(e):
                return e.track_id==ident if kind=="track" else e.subject_id==ident or ident in e.participants
            rows=tuple(TimelineRow(row.lane,row.level,tuple(e for e in row.events if matches(e))) for row in rows)
            rows=tuple(row for row in rows if row.events)
            lanes=[l for l in lanes if (l.track_id if kind=="track" else l.subject_id)==ident]
        coverage=tuple(EmptyRow(("coverage",tid),0,(),label=f"T{tid} span") for tid in sorted(self.canvas.coverage)
            if not self.identity_filter or self.identity_filter==("track",tid) or self.identity_filter==("subject",self.canvas.track_subjects.get(tid)))
        if self.group_behaviours.isChecked():return coverage+behaviour_rows(rows,lanes)
        return coverage+rows+tuple(EmptyRow(("creation",0),0,(),lane) for lane in lanes)

    @staticmethod
    def _row_key(row):
        if getattr(row,"layout_key",None):return row.layout_key
        creation=getattr(row,"creation",None)
        return lane_key("creation",creation.key) if creation else lane_key(*row.lane)
    def _rows(self):
        result=[]
        for key,group,pref in presentation_groups(self._unconfigured_rows(),self._row_key,self.lane_preferences):
            if pref.collapsed:
                events=tuple({e.target.event_id:e for r in group for e in r.events}.values())
                title=getattr(group[0],"label",None) or str(group[0].lane)
                result.append(EmptyRow(group[0].lane,0,events,None,f"{title} ({len(events)}; collapsed)",key,True,True))
            else:
                result.extend(EmptyRow(r.lane,r.level,r.events,getattr(r,"creation",None),getattr(r,"label",None),key,pref.locked) for r in group)
        return tuple(result)
    def set_lane_preferences(self,prefs):
        self.lane_preferences=decode_preferences(prefs);self._filter_changed()
    def edit_lane_layout(self):
        from PySide6.QtWidgets import QDialog,QTableWidget,QTableWidgetItem,QDialogButtonBox
        rows=self._unconfigured_rows()
        by_key={self._row_key(r):getattr(r,"label",None) or str(r.lane) for r in rows}
        existing={p.key:p for p in self.lane_preferences}
        keys=list(existing)+[k for k in by_key if k not in existing]
        d=QDialog(self);d.setWindowTitle("Timeline lane preferences");d.resize(750,520)
        layout=QVBoxLayout(d);layout.addWidget(QLabel("Move up/down, hide, lock interval editing or collapse. No research data is deleted."))
        table=QTableWidget(len(keys),4);table.setHorizontalHeaderLabels(["Lane","Hide","Lock","Collapse"]);layout.addWidget(table)
        for i,k in enumerate(keys):
            pref=existing.get(k,LanePreference(k));cell=QTableWidgetItem(by_key.get(k,k));cell.setData(Qt.UserRole,k);cell.setFlags(cell.flags() & ~Qt.ItemIsEditable);table.setItem(i,0,cell)
            for column,flag in enumerate((pref.hidden,pref.locked,pref.collapsed),1):
                cell=QTableWidgetItem();cell.setFlags(Qt.ItemIsEnabled|Qt.ItemIsUserCheckable|Qt.ItemIsSelectable);cell.setCheckState(Qt.Checked if flag else Qt.Unchecked);table.setItem(i,column,cell)
        table.setSelectionBehavior(QTableWidget.SelectRows);table.horizontalHeader().setStretchLastSection(True)
        row=QHBoxLayout();layout.addLayout(row)
        def move(delta):
            i=table.currentRow();j=i+delta
            if i<0 or j<0 or j>=table.rowCount():return
            for c in range(4):
                first=table.takeItem(i,c);second=table.takeItem(j,c);table.setItem(i,c,second);table.setItem(j,c,first)
            table.selectRow(j)
        for label,delta in (("Move up",-1),("Move down",1)):
            b=QPushButton(label);row.addWidget(b);b.clicked.connect(lambda _,v=delta:move(v))
        reset=QPushButton("Reset layout");row.addWidget(reset)
        def reset_all():
            for i in range(table.rowCount()):
                for j in (1,2,3):table.item(i,j).setCheckState(Qt.Unchecked)
        reset.clicked.connect(reset_all)
        buttons=QDialogButtonBox(QDialogButtonBox.Ok|QDialogButtonBox.Cancel);layout.addWidget(buttons);buttons.accepted.connect(d.accept);buttons.rejected.connect(d.reject)
        if not d.exec():return
        prefs=[asdict(LanePreference(table.item(i,0).data(Qt.UserRole),*(table.item(i,c).checkState()==Qt.Checked for c in (1,2,3)))) for i in range(table.rowCount())]
        self.set_lane_preferences(prefs);self.layout_changed.emit(prefs)

    def set_identity_filter(self,value):
        self.identity_filter=value;self.canvas.identity_track=value[1] if value and value[0]=="track" else None
        if self.snapshot:self._filter_changed()
    def fit_range(self,start,end):
        if self.snapshot is None:raise ValueError("Open timeline")
        length=max(end-start,1/(self.canvas.fps or 1))
        pad=length*.05
        self.fixed_view=(max(0,start-pad),min(self.snapshot.duration,end+pad))
        if self.fixed_view[0]>=self.fixed_view[1]:self.fixed_view=None
        self._render()
    def _manual_view(self,*_):
        self.fixed_view=None;self._render()

    def _filter_changed(self,*_):
        self._stage_field();self.selected=None;self.canvas.selected=None;self._set_timestamp("")
        self.info.setText("Select a visible event.")
        self._refresh_picker();self._render();self._preview()

    def _refresh_picker(self):
        self.event_picker.blockSignals(True)
        self.event_picker.clear();self.event_picker.addItem("Select event",None)
        unique={e.target.event_id:e for row in self._rows() if not row.collapsed for e in row.events}
        for i,e in sorted(unique.items(),key=lambda pair:(pair[1].start,pair[0])):
            self.event_picker.addItem(f"#{i} {e.code} · {e.start:g}–{e.end:g}s · {e.status.value}",i)
        self.event_picker.blockSignals(False)

    def _pick_event(self,*_):
        value=self.event_picker.currentData()
        if value is not None:self.select_event(value)
        else:
            self._stage_field();self.selected=None;self.canvas.selected=None;self._set_timestamp("");self.canvas.update();self._preview()

    def _render(self,*_):
        duration=max(self.snapshot.duration if self.snapshot else 0,1e-9)
        span=duration/self.zoom.value();lo=(duration-span)*self.pan.value()/1000
        if self.fixed_view:lo,hi=self.fixed_view
        else:hi=lo+span
        new_draft=self.canvas.new_draft
        self.canvas.set_content(self.snapshot,self._rows(),lo,hi)
        self._sync_drafts()
        if self.new_pending and new_draft and any(getattr(row,"creation",None)==self.new_pending[0] for row in self.canvas.rows):
            self.canvas.new_draft=new_draft
        else:self.new_pending=None;self.create.setEnabled(False)
        self._preview()

    def set_playhead(self,time):
        if not self.snapshot:return
        value=max(0,min(self.snapshot.duration,time));self.canvas.playhead=value
        if self.follow.isChecked() and not (self.canvas.drag or self.canvas.new_drag) and not self.canvas.lo<=value<=self.canvas.hi:
            span=self.canvas.hi-self.canvas.lo
            lo=max(0,min(self.snapshot.duration-span,value-span*.2))
            self.fixed_view=(lo,lo+span);self._render()
        self.canvas.update()

    def _seek(self,time):
        self.set_playhead(time)
        if self.snapshot:self.seek_requested.emit(self.canvas.playhead)

    def select_event(self,event_id,*,seek=True):
        if self.busy or self.snapshot is None:return
        if not any(e.target.event_id==event_id for row in self._rows() if not row.collapsed for e in row.events):return
        self._stage_field()
        self.canvas.live=None;self._last_draft=None
        self.selected=self.snapshot.event(event_id);e=self.drafts.effective(self.selected)
        self.canvas.selected=event_id;self.canvas.update()
        self.event_picker.blockSignals(True);self.event_picker.setCurrentIndex(self.event_picker.findData(event_id));self.event_picker.blockSignals(False)
        bounds=self.canvas.coverage.get(e.track_id)
        self.info.setText(f"#{event_id} {e.code} · {e.start:g}–{e.end:g}s · {e.status.value} · revision {e.target.expected_revision}"+(
            f" | Track {e.track_id} span {bounds[0]:g}–{bounds[1]:g}s (not proof of continuous visibility)" if bounds else ""))
        self.operation.blockSignals(True);self.operation.setCurrentIndex(0);self.operation.blockSignals(False)
        self._field_pending=None;self._field_invalid=False
        self.confirm.setChecked(False);self.confirm.setVisible(e.operational or bool(self.drafts.items))
        self._operation_changed()
        if seek:self._seek(e.start)

    def _set_timestamp(self,value):
        blocked=self.timestamp.blockSignals(True)
        self.timestamp.setText(value)
        self.timestamp.blockSignals(blocked)

    def _operation_changed(self,*_):
        if self._gesture:return
        self._stage_field()
        self._field_invalid=False
        if self.selected:
            e=self.drafts.effective(self.selected)
            self._set_timestamp(str(e.end if self.operation.currentData()==TimelineOperation.RESIZE_END.value else e.start))
        self._preview()

    def _propose(self,operation,time):
        result=self._last_draft
        self._field_pending=None
        self._gesture=True
        try:
            self.operation.setCurrentIndex(self.operation.findData(operation.value))
            self._set_timestamp(str(time))
        finally:self._gesture=False
        if result is not None and result.valid and self.selected:
            try:self.drafts.stage(self.selected,result.start,result.end,self.snapshot.duration,self.canvas.coverage.get(self.selected.track_id))
            except ValueError as exc:
                self._field_invalid=True;self.preview.setText(str(exc));self._buttons();return
            self._field_invalid=False
            self._render();self._refresh_picker_selection()
        else:
            self._field_invalid=True;self._buttons()
            if result is not None:self.preview.setText(result.message+" · Not staged")


    def add_creation_lane(self,lane):
        if not any(x.key==lane.key for x in self.lanes):self.lanes.append(lane)
        else:self.lanes=[lane if x.key==lane.key else x for x in self.lanes]
        self._render();self.creation_lanes_changed.emit(tuple(self.lanes))

    def clear_lanes(self):
        self.lanes=[];self.new_pending=None;self.canvas.new_draft=None;self.create.setEnabled(False);self._render();self.creation_lanes_changed.emit(())

    def _new_draft(self,lane,interval,finished):
        a,b,valid=interval
        self._stage_field();self.selected=None;self.canvas.selected=None;self.apply.setEnabled(False)
        self.event_picker.blockSignals(True);self.event_picker.setCurrentIndex(0);self.event_picker.blockSignals(False)
        self.new_pending=(lane,a,b) if valid and finished else None
        self.create.setEnabled(bool(self.new_pending) and not self.busy)
        self.preview.setText(f"{lane.label}: {a:.6g}–{b:.6g}s · "+("unsaved new event" if valid else f"invalid; allowed {lane.bounds[0]:g}–{lane.bounds[1]:g}s"))
        self.info.setText("Draw in a creation lane; enter researcher and reason before saving. Use full form for operational evidence.")

    def _create(self):
        if not self.new_pending or self.busy:return
        if not self.reason.text().strip() or not self.actor.text().strip():
            self.preview.setText("Researcher and reason are required.");return
        self._set_busy(True);self.create.setEnabled(False)
        self.create_requested.emit(*self.new_pending,self.actor.text(),self.reason.text())

    def set_coverage(self,bounds,fps,samples=None,subjects=None):
        self.canvas.coverage=dict(bounds);self.canvas.fps=fps;self.canvas.coverage_samples=dict(samples or {});self.canvas.track_subjects=dict(subjects or {});self.canvas.update()

    def _live(self,operation,result):
        self._gesture=True
        try:
            self.operation.setCurrentIndex(self.operation.findData(operation.value))
            self._set_timestamp(str(result.target))
            self._last_draft=result
            self.preview.setText(result.message+" · unsaved")
            self.apply.setEnabled(False);self.apply_all.setEnabled(False)
        finally:self._gesture=False

    def _sync_drafts(self):
        self.canvas.pending={}
        if self.snapshot:
            for eid,item in self.drafts.items.items():
                try:current=self.snapshot.event(eid)
                except ValueError:continue
                if current==item.original:self.canvas.pending[eid]=item.display
        self.canvas.update();self.drafts_changed.emit()

    def _refresh_picker_selection(self):
        eid=self.selected.target.event_id if self.selected else None
        self._refresh_picker()
        if eid is not None:
            self.event_picker.blockSignals(True)
            self.event_picker.setCurrentIndex(self.event_picker.findData(eid))
            self.event_picker.blockSignals(False)

    def _stage_field(self,*_):
        if self._gesture or self.selected is None or self._field_pending is None or self.snapshot is None:return
        result=self._field_pending;self._field_pending=None
        if not result.valid:return
        try:self.drafts.stage(self.selected,result.start,result.end,self.snapshot.duration,self.canvas.coverage.get(self.selected.track_id))
        except ValueError as exc:
            self._field_invalid=True;self.preview.setText(str(exc));return
        if not self.canvas.drag and not self.canvas.new_drag:
            # Repack overlaps based on the staged, effective intervals.
            rows=self._rows();self.canvas.rows=rows
            self.canvas.locked_ids={e.target.event_id for row in rows if row.locked or row.collapsed for e in row.events}
            self.canvas.setMinimumHeight(max(160,self.canvas.TOP+len(rows)*self.canvas.ROW+8))
        self._sync_drafts();self._buttons()

    def _buttons(self):
        eid=self.selected.target.event_id if self.selected else None
        pending=self._field_pending is not None and self._field_pending.valid
        count=len(self.drafts.items)+(1 if pending and eid not in self.drafts.items else 0)
        stale=len(self.drafts.items)-len(self.canvas.pending)
        self.draft_count.setText(f"{count} unsaved event(s)"+(f" · {stale} stale" if stale else ""))
        self.confirm.setVisible(bool(self.selected and self.selected.operational or any(d.original.operational for d in self.drafts.items.values())))
        self.apply.setEnabled(not self.busy and not self._gesture and not self._field_invalid and eid is not None
            and eid not in self.canvas.locked_ids and (pending or eid in self.drafts.items)
            and (not self.selected.operational or self.confirm.isChecked()))
        self.apply_all.setEnabled(not self.busy and not self._gesture and not self._field_invalid and count>0)
        self.undo_draft.setEnabled(not self.busy and bool(self.drafts._undo or pending))
        self.redo_draft.setEnabled(not self.busy and bool(self.drafts._redo))
        self.discard_all.setEnabled(not self.busy and count>0)

    def _reset_fields(self):
        self._field_pending=None;self._field_invalid=False;self._last_draft=None
        self.canvas.live=None
        self._operation_changed();self._render();self._refresh_picker_selection()

    def _cancel(self,time):
        self._field_pending=None;self._field_invalid=False
        if not self.canvas._cancelling_gesture and self.selected is not None:
            self.drafts.discard(self.selected.target.event_id)
        self.new_pending=None;self.create.setEnabled(False)
        self._reset_fields()
        self.final_seek_requested.emit(time)

    def _undo_redo(self,redo):
        self._stage_field()
        (self.drafts.redo if redo else self.drafts.undo)()
        self._reset_fields()

    def _discard_all(self):
        if QMessageBox.question(self,"Discard drafts","Discard all unsaved interval changes for this video?")!=QMessageBox.Yes:return
        self.drafts.clear();self._reset_fields()

    def _preview(self,*_):
        if self._gesture:return
        self._field_pending=None;self._field_invalid=False
        self.canvas.live=None
        if self.selected is None:
            self.preview.setText("No event selected");self.canvas.update();self._buttons();return
        eid=self.selected.target.event_id
        existing=self.drafts.items.get(eid)
        if existing and existing.original!=self.selected:
            self.preview.setText("Stale draft: database revision changed. Discard explicitly.");self._field_invalid=True;self._buttons();return
        if eid in self.canvas.locked_ids:
            self.preview.setText("Unlock lane before editing");self._buttons();return
        try:
            op=TimelineOperation(self.operation.currentData());value=float(self.timestamp.text())
            e=self.drafts.effective(self.selected)
            base=e.end if op is TimelineOperation.RESIZE_END else e.start
            if value==base:
                result=None
            else:
                result=live_interval(e,op,value,self.snapshot.duration,bounds=self.canvas.coverage.get(e.track_id))
            if result is not None and (result.start,result.end)!=(e.start,e.end):
                self._field_pending=result
                self.canvas.live=(eid,result)
                self._field_invalid=not result.valid
                self.preview.setText(result.message+" · unsaved")
            elif existing:
                self.canvas.live=(eid,existing.display);self.preview.setText(existing.display.message+" · unsaved")
            else:self.preview.setText(f"{e.start:g}–{e.end:g}s · no unsaved change")
        except ValueError as exc:
            self._field_invalid=True;self.preview.setText(str(exc))
        self.canvas.update();self._buttons()

    def _requests(self,all_events):
        if self._field_invalid:raise ValueError("Correct or cancel the invalid interval first")
        self._stage_field()
        if self._field_invalid:raise ValueError("Draft cannot be staged")
        ids=tuple(self.drafts.items) if all_events else (self.selected.target.event_id,) if self.selected else ()
        if not ids or any(i not in self.drafts.items for i in ids):raise ValueError("No interval changes to apply")
        # Hidden but locked lanes also remain protected.
        locked=set(self.canvas.locked_ids)
        keys={p.key for p in self.lane_preferences if p.locked or p.collapsed}
        base_rows=layout_rows(self.snapshot)
        for row in (*base_rows,*behaviour_rows(base_rows,self.lanes)):
            if self._row_key(row) in keys:locked.update(e.target.event_id for e in row.events)
        return self.drafts.requests(self.snapshot,ids,self.actor.text(),self.reason.text(),
            TimelineSegmentPolicy(self.segment.currentData()),self.confirm.isChecked(),self.canvas.coverage,locked)

    def stage_interval(self,target,start,end):
        """Explicit form handoff: same saved event revision; no database write."""
        self._stage_field()
        if self.snapshot is None:raise ValueError("Open timeline first")
        original=self.snapshot.event(target.event_id)
        if original.target!=target:raise ValueError("Event revision changed; reload")
        if target.event_id in self.canvas.locked_ids:raise ValueError("Lane locked")
        self.drafts.stage(original,start,end,self.snapshot.duration,self.canvas.coverage.get(original.track_id))
        self.select_event(target.event_id,seek=False)
        self._render();self._refresh_picker_selection()

    def has_unsaved(self):
        return bool(self._field_pending or self.new_pending or self.drafts.items
                    or any(d.items for d in self._scope_drafts.values()))

    def request(self):
        return self._requests(False)[0]

    def _save(self):
        if self.busy:return
        try:r=self.request()
        except ValueError as exc:self.preview.setText(str(exc));return
        self._saved_ids=(r.target.event_id,)
        self._set_busy(True);self.save_requested.emit(r)

    def _save_all(self):
        if self.busy:return
        try:requests=self._requests(True)
        except ValueError as exc:self.preview.setText(str(exc));return
        summary="\n".join(f"#{r.target.event_id}: {r.final_start:g}–{r.final_end:g}s" for r in requests)
        if QMessageBox.question(self,"Apply all drafts",f"Apply {len(requests)} final intervals atomically as pending corrections?\n{summary}")!=QMessageBox.Yes:return
        self._saved_ids=tuple(r.target.event_id for r in requests)
        self._set_busy(True);self.save_requested.emit(requests)

    def save_failed(self,message):
        self._saved_ids=()
        self._set_busy(False);self._preview();self.create.setEnabled(self.new_pending is not None);self.preview.setText(message)

    def saved(self,snapshot,*,preserve_view=False):
        """Host calls only after successful outer commit; keep other event drafts."""
        self.drafts.committed(self._saved_ids);self._saved_ids=()
        self._field_pending=None
        self.set_snapshot(snapshot,preserve_view=preserve_view);self.preview.setText("Saved pending correction(s).")
