"""Embeddable Qt timeline with explicit preview/apply, no direct database writes."""
from PySide6.QtCore import Qt, Signal, QRectF, QPointF
from PySide6.QtGui import QPainter,QColor,QPen,QPolygonF
from PySide6.QtWidgets import (QWidget,QVBoxLayout,QHBoxLayout,QFormLayout,QLabel,QLineEdit,
    QComboBox,QPushButton,QScrollArea,QSlider,QCheckBox)
from src.annotation import (TimelineSnapshot,TimelineOperation,TimelineSegmentPolicy,
    TimelineEdit,ValidationStatus,EventKind,layout_rows,edited_interval)


class TimelineCanvas(QWidget):
    event_selected=Signal(object)
    time_proposed=Signal(object,float)
    seek_requested=Signal(float)
    LEFT=128
    TOP=42
    ROW=36

    def __init__(self,parent=None):
        super().__init__(parent)
        self.snapshot=None;self.rows=();self.selected=None;self.playhead=0
        self.lo=0.;self.hi=1.;self.hits=[];self.drag=None;self.ghost=None
        self.setMouseTracking(True)
        self.setMinimumWidth(360)

    def set_content(self,snapshot,rows,lo,hi):
        self.snapshot=snapshot;self.rows=rows;self.lo=lo;self.hi=hi
        self.drag=None;self.ghost=None;self.hits=[]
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
        for i in range(6):
            t=self.lo+(self.hi-self.lo)*i/5;x=self.x_at(t)
            p.setPen(pal.mid().color());p.drawLine(QPointF(x,32),QPointF(x,self.height()))
            p.setPen(pal.text().color())
            p.drawText(QRectF(x-38,4,76,23),Qt.AlignmentFlag.AlignCenter,f"{t:.3g}s")
        for idx,row in enumerate(self.rows):
            y=self.TOP+idx*self.ROW
            if idx%2:p.fillRect(QRectF(0,y,self.LEFT,self.ROW),pal.alternateBase())
            label=f"{row.lane[0].title()} {row.lane[1]}" if row.lane[0]!="unassigned" else "Unassigned"
            if row.level:label=f"  ↳ {row.level+1}"
            p.setPen(pal.text().color());p.drawText(QRectF(8,y,116,self.ROW),Qt.AlignmentFlag.AlignVCenter,label)
            p.setPen(pal.mid().color());p.drawLine(QPointF(0,y+self.ROW),QPointF(self.width(),y+self.ROW))
            for e in row.events:
                if e.end<self.lo or e.start>self.hi:continue
                l=max(self.LEFT,self.x_at(e.start));r=min(self.width()-12,self.x_at(e.end))
                c=QColor(e.color)
                if not c.isValid():c=QColor("#527a9a")
                border=QColor("#d49a27" if e.status is ValidationStatus.PENDING else
                              "#29916b" if e.status is ValidationStatus.APPROVED else "#b74d56")
                p.setPen(QPen(pal.highlight().color() if e.target.event_id==self.selected else border,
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
                    label=p.fontMetrics().elidedText(f"{e.code} #{e.target.event_id} · {e.status.value}",
                        Qt.TextElideMode.ElideRight,max(0,int(hit.width()-9)))
                    p.drawText(hit.adjusted(6,0,-3,0),Qt.AlignmentFlag.AlignVCenter,label)
                    p.restore()
                self.hits.append((hit,e))
                if self.ghost and self.ghost[0]==e.target.event_id:
                    a,b=self.ghost[1:];p.setPen(QPen(pal.highlight().color(),2,Qt.PenStyle.DashLine))
                    p.setBrush(Qt.BrushStyle.NoBrush)
                    p.drawRect(QRectF(self.x_at(a),y+3,max(3,self.x_at(b)-self.x_at(a)),self.ROW-6))
        if self.lo<=self.playhead<=self.hi:
            x=self.x_at(self.playhead);p.setPen(QPen(pal.highlight().color(),2))
            p.drawLine(QPointF(x,28),QPointF(x,self.height()))
        p.end()

    def mousePressEvent(self,event):
        if event.button()!=Qt.MouseButton.LeftButton:return
        pos=event.position()
        for rect,e in reversed(self.hits):
            if rect.contains(pos):
                self.event_selected.emit(e.target.event_id)
                op=TimelineOperation.MOVE
                if e.kind is EventKind.DURATION and rect.width()>=18:
                    if e.start>=self.lo and abs(pos.x()-self.x_at(e.start))<=7:op=TimelineOperation.RESIZE_START
                    elif e.end<=self.hi and abs(pos.x()-self.x_at(e.end))<=7:op=TimelineOperation.RESIZE_END
                self.drag=(e,op,pos.x());return
        if self.snapshot and pos.x()>=self.LEFT:
            self.seek_requested.emit(max(0,min(self.snapshot.duration,self.time_at(pos.x()))))

    def _drag_value(self,x):
        e,op,origin=self.drag
        base=e.end if op is TimelineOperation.RESIZE_END else e.start
        return base+(self.time_at(x)-self.time_at(origin))

    def mouseMoveEvent(self,event):
        if self.drag is None:
            hover=next((e for r,e in reversed(self.hits) if r.contains(event.position())),None)
            self.setCursor(Qt.CursorShape.PointingHandCursor if hover else Qt.CursorShape.ArrowCursor)
            self.setToolTip(f"{hover.code} #{hover.target.event_id} | {hover.start:g}–{hover.end:g}s | {hover.status.value}" if hover else "")
            return
        e,op,_=self.drag
        try:
            a,b=edited_interval(e,op,self._drag_value(event.position().x()),self.snapshot.duration)
            self.ghost=(e.target.event_id,a,b)
        except ValueError:self.ghost=None
        self.update()

    def mouseReleaseEvent(self,event):
        if self.drag is None or event.button()!=Qt.MouseButton.LeftButton:return
        e,op,x=self.drag
        value=self._drag_value(event.position().x())
        self.drag=None;self.ghost=None;self.update()
        if abs(event.position().x()-x)>=3:
            self.time_proposed.emit(op,value)


class TimelineEditorPanel(QWidget):
    save_requested=Signal(object)
    seek_requested=Signal(float)
    reload_requested=Signal()

    def __init__(self,parent=None):
        super().__init__(parent)
        self.snapshot=None;self.selected=None;self.busy=False
        layout=QVBoxLayout(self)
        controls=QHBoxLayout();layout.addLayout(controls)
        self.subject=QComboBox();self.category=QComboBox();self.status_filter=QComboBox()
        for label,widget in (("Subject",self.subject),("Behaviour",self.category),("Status",self.status_filter)):
            controls.addWidget(QLabel(label));controls.addWidget(widget)
        self.reload_button=QPushButton("Reload / discard");controls.addWidget(self.reload_button)
        self.status_filter.addItem("All",None)
        for status in ValidationStatus:self.status_filter.addItem(status.value.title(),status.value)
        zoom=QHBoxLayout();layout.addLayout(zoom)
        self.zoom=QSlider(Qt.Orientation.Horizontal);self.zoom.setRange(1,20);self.zoom.setValue(1)
        self.pan=QSlider(Qt.Orientation.Horizontal);self.pan.setRange(0,1000)
        zoom.addWidget(QLabel("Zoom"));zoom.addWidget(self.zoom)
        zoom.addWidget(QLabel("Scroll"));zoom.addWidget(self.pan)
        self.canvas=TimelineCanvas()
        scroll=QScrollArea();scroll.setWidgetResizable(True);scroll.setWidget(self.canvas);layout.addWidget(scroll,1)
        pick=QHBoxLayout();layout.addLayout(pick)
        pick.addWidget(QLabel("Event"));self.event_picker=QComboBox();pick.addWidget(self.event_picker,1)
        self.info=QLabel("Select an event. Drag the body to move; drag an edge to resize.");self.info.setWordWrap(True);layout.addWidget(self.info)
        form=QFormLayout();layout.addLayout(form)
        self.operation=QComboBox()
        for label,op in (("Move (new start)",TimelineOperation.MOVE),("Resize start",TimelineOperation.RESIZE_START),("Resize end",TimelineOperation.RESIZE_END)):
            self.operation.addItem(label,op.value)
        self.timestamp=QLineEdit()
        self.segment=QComboBox()
        for label,policy in (("Keep existing segment",TimelineSegmentPolicy.KEEP),("Resolve automatically",TimelineSegmentPolicy.AUTOMATIC),("Unassigned",TimelineSegmentPolicy.UNASSIGNED)):
            self.segment.addItem(label,policy.value)
        self.actor=QLineEdit();self.reason=QLineEdit()
        self.confirm=QCheckBox("Reconfirm recorded operational cues in the revised interval")
        for label,widget in (("Operation",self.operation),("Target time (s)",self.timestamp),
            ("Segment",self.segment),("Researcher",self.actor),("Reason",self.reason)):
            form.addRow(label,widget)
        form.addRow(self.confirm)
        actions=QHBoxLayout();layout.addLayout(actions)
        self.preview=QLabel();self.preview.setWordWrap(True);actions.addWidget(self.preview,1)
        self.apply=QPushButton("Save pending correction");actions.addWidget(self.apply)
        for widget in (self.subject,self.category,self.status_filter):widget.currentIndexChanged.connect(self._filter_changed)
        for widget in (self.zoom,self.pan):widget.valueChanged.connect(self._render)
        self.operation.currentIndexChanged.connect(self._operation_changed)
        self.timestamp.textChanged.connect(self._preview)
        self.confirm.toggled.connect(self._preview)
        self.event_picker.currentIndexChanged.connect(self._pick_event)
        self.canvas.event_selected.connect(self.select_event)
        self.canvas.time_proposed.connect(self._propose)
        self.canvas.seek_requested.connect(self._seek)
        self.reload_button.clicked.connect(self.reload_requested)
        self.apply.clicked.connect(self._save)
        self.set_snapshot(None)

    def set_snapshot(self,snapshot):
        if snapshot is not None and not isinstance(snapshot,TimelineSnapshot):raise TypeError("Expected TimelineSnapshot")
        self.snapshot=snapshot;self.selected=None;self.canvas.selected=None;self.canvas.playhead=0
        self.busy=False;self._set_busy(False)
        for w in (self.subject,self.category):
            w.blockSignals(True);w.clear();w.addItem("All",None)
        if snapshot:
            for sid in sorted({i for e in snapshot.events for k,i in e.lanes if k=="subject"}):self.subject.addItem(str(sid),sid)
            for code in sorted({e.code for e in snapshot.events}):self.category.addItem(code,code)
        for w in (self.subject,self.category):w.blockSignals(False)
        self.status_filter.setCurrentIndex(0)
        self.zoom.setValue(1);self.pan.setValue(0)
        self.info.setText("Select an event. Drag body to move, edge to resize; then confirm and save.")
        self.timestamp.clear();self.reason.clear();self.confirm.setChecked(False)
        self._refresh_picker();self._render();self._preview()

    def _set_busy(self,busy):
        self.busy=busy
        for widget in (self.canvas,self.reload_button,self.subject,self.category,self.status_filter,self.zoom,self.pan,
                       self.operation,self.timestamp,self.segment,self.actor,self.reason,self.confirm,self.event_picker):
            widget.setEnabled(not busy)
        self.apply.setEnabled(False)

    def _rows(self):
        if self.snapshot is None:return ()
        s=self.status_filter.currentData()
        return layout_rows(self.snapshot,subject_id=self.subject.currentData(),code=self.category.currentData(),
                           status=ValidationStatus(s) if s else None)

    def _filter_changed(self,*_):
        self.selected=None;self.canvas.selected=None;self.timestamp.clear()
        self.info.setText("Select a visible event.")
        self._refresh_picker();self._render();self._preview()

    def _refresh_picker(self):
        self.event_picker.blockSignals(True)
        self.event_picker.clear();self.event_picker.addItem("Select event",None)
        unique={e.target.event_id:e for row in self._rows() for e in row.events}
        for i,e in sorted(unique.items(),key=lambda pair:(pair[1].start,pair[0])):
            self.event_picker.addItem(f"#{i} {e.code} · {e.start:g}–{e.end:g}s · {e.status.value}",i)
        self.event_picker.blockSignals(False)

    def _pick_event(self,*_):
        value=self.event_picker.currentData()
        if value is not None:self.select_event(value)
        else:
            self.selected=None;self.canvas.selected=None;self.timestamp.clear();self.canvas.update();self._preview()

    def _render(self,*_):
        duration=max(self.snapshot.duration if self.snapshot else 0,1e-9)
        span=duration/self.zoom.value();lo=(duration-span)*self.pan.value()/1000
        self.canvas.set_content(self.snapshot,self._rows(),lo,lo+span)

    def set_playhead(self,time):
        if not self.snapshot:return
        value=max(0,min(self.snapshot.duration,time));self.canvas.playhead=value;self.canvas.update()

    def _seek(self,time):
        self.set_playhead(time)
        if self.snapshot:self.seek_requested.emit(self.canvas.playhead)

    def select_event(self,event_id):
        if self.busy or self.snapshot is None:return
        if not any(e.target.event_id==event_id for row in self._rows() for e in row.events):return
        self.selected=self.snapshot.event(event_id);e=self.selected
        self.canvas.selected=event_id;self.canvas.update()
        self.event_picker.blockSignals(True);self.event_picker.setCurrentIndex(self.event_picker.findData(event_id));self.event_picker.blockSignals(False)
        self.info.setText(f"#{event_id} {e.code} · {e.start:g}–{e.end:g}s · {e.status.value} · revision {e.target.expected_revision}")
        self.operation.setCurrentIndex(0);self.segment.setCurrentIndex(0)
        self.reason.clear();self.confirm.setChecked(False);self.confirm.setVisible(e.operational)
        self._operation_changed();self._seek(e.start)

    def _operation_changed(self,*_):
        if self.selected:
            self.timestamp.setText(str(self.selected.end if self.operation.currentData()==TimelineOperation.RESIZE_END.value else self.selected.start))
        self._preview()

    def _propose(self,operation,time):
        self.operation.setCurrentIndex(self.operation.findData(operation.value))
        self.timestamp.setText(str(time))

    def _preview(self,*_):
        self.apply.setEnabled(False)
        self.confirm.setVisible(bool(self.selected and self.selected.operational))
        if self.selected is None:self.preview.setText("No event selected");return
        try:
            a,b=edited_interval(self.selected,TimelineOperation(self.operation.currentData()),float(self.timestamp.text()),self.snapshot.duration)
        except ValueError as exc:self.preview.setText(str(exc));return
        self.preview.setText(f"Proposed: {a:.6g}–{b:.6g}s · pending after save")
        self.apply.setEnabled(not self.busy and (not self.selected.operational or self.confirm.isChecked()))

    def request(self):
        if self.selected is None:raise ValueError("Select an event")
        op=TimelineOperation(self.operation.currentData());time=float(self.timestamp.text())
        edited_interval(self.selected,op,time,self.snapshot.duration)
        return TimelineEdit(self.selected.target,op,time,self.actor.text(),self.reason.text(),
                            TimelineSegmentPolicy(self.segment.currentData()),self.confirm.isChecked())

    def _save(self):
        if self.busy:return
        try:r=self.request()
        except ValueError as exc:self.preview.setText(str(exc));return
        self._set_busy(True);self.save_requested.emit(r)

    def save_failed(self,message):
        self._set_busy(False);self._preview();self.preview.setText(message)

    def saved(self,snapshot):
        """Host calls only after successful outer commit; refresh all projections."""
        self.set_snapshot(snapshot);self.preview.setText("Saved pending correction. Select an event to continue.")
