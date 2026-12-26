"""Scoped logical study segments and independently checked calibration preview."""
import json
from pathlib import Path
from PySide6.QtWidgets import QWidget,QVBoxLayout,QFormLayout,QLineEdit,QComboBox,QPushButton,QLabel,QFileDialog
from sqlalchemy import select
from src.annotation.segment_association import SegmentWindow
from src.database.models import Video,SpatialSegment,BehaviouralEvent
from src.trajectory.calibration import CalibrationSpec,CalibrationLandmark,fit_calibration

def save_segment(factory,scope,name,start,end,segment_id=None,expected=None):
    spec=SegmentWindow(segment_id or 1,scope.video_id,start,end,name.strip())
    if end>scope.duration:raise ValueError("Segment exceeds media duration")
    with factory.begin() as s:
        v=s.scalar(select(Video).where(Video.id==scope.video_id,Video.project_id==scope.project_id).with_for_update())
        if v is None or end>v.duration:raise ValueError("Video no longer available")
        if segment_id is None:
            row=SpatialSegment(video_id=v.id,location_name=spec.location_name,start_time=start,end_time=end);s.add(row)
        else:
            row=s.scalar(select(SpatialSegment).where(SpatialSegment.id==segment_id,SpatialSegment.video_id==v.id).with_for_update())
            if row is None or (row.location_name,row.start_time,row.end_time)!=expected:raise ValueError("Segment changed")
            if s.scalar(select(BehaviouralEvent.id).where(BehaviouralEvent.segment_id==segment_id).limit(1)) is not None:
                raise ValueError("Referenced segment cannot be edited without annotation revision")
            row.location_name=spec.location_name;row.start_time=start;row.end_time=end
        s.flush();return row.id

def calibration_preview(path,scope):
    path=Path(path)
    if path.stat().st_size>100_000:raise ValueError("Calibration file too large")
    obj=json.loads(path.read_text(encoding="utf-8"))
    obj["controls"]=tuple(CalibrationLandmark(**p) for p in obj["controls"])
    obj["checks"]=tuple(CalibrationLandmark(**p) for p in obj["checks"])
    spec=CalibrationSpec(**obj)
    if (spec.project_id,spec.video_id,spec.width,spec.height)!=(scope.project_id,scope.video_id,scope.width,scope.height) or spec.last_frame>=scope.frame_count:
        raise ValueError("Calibration belongs to another media or range")
    return spec,fit_calibration(spec)

class RegionsPanel(QWidget):
    def __init__(self,window):
        super().__init__();self.window=window;layout=QVBoxLayout(self)
        self.picker=QComboBox();layout.addWidget(self.picker)
        form=QFormLayout();layout.addLayout(form)
        self.name=QLineEdit();self.start=QLineEdit("0");self.end=QLineEdit("0")
        for label,w in (("Location",self.name),("Start time (s)",self.start),("End time (s)",self.end)):form.addRow(label,w)
        self.info=QLabel("Logical video intervals, not image polygons.");self.info.setWordWrap(True)
        for label,fn in (("Reload segments",self.reload),("Use playhead as start",lambda:self.mark(self.start)),
                         ("Use playhead as end",lambda:self.mark(self.end)),("Save segment",self.save),
                         ("Validate local calibration JSON",self.calibration)):
            b=QPushButton(label);layout.addWidget(b);b.clicked.connect(lambda _,f=fn:window.guarded(f))
        layout.addWidget(self.info)
        self.picker.currentIndexChanged.connect(self.load)
        window.scope_changed.connect(self.clear)
        self.clear()
    def clear(self):
        self.picker.clear();self.picker.addItem("New segment",None);self.load()
        self.info.setText("Logical video intervals, not image polygons.")
    def load(self,*_):
        row=self.picker.currentData()
        self.name.setText(row[1] if row else "")
        self.start.setText(str(row[2] if row else 0));self.end.setText(str(row[3] if row else 0))
    def mark(self,field):
        ctx=self.window.workspace.capture_context();field.setText(str(ctx.annotation_context.timestamp))
    def reload(self):
        self.clear();scope=self.window.workspace.state.scope
        if scope is None:return
        with self.window.db()() as s:
            for r in s.scalars(select(SpatialSegment).where(SpatialSegment.video_id==scope.video_id).order_by(SpatialSegment.start_time)):
                self.picker.addItem(f"{r.location_name} [{r.start_time:g}–{r.end_time:g}s]",(r.id,r.location_name,r.start_time,r.end_time))
    def save(self):
        self.window.viewer.pause();ctx=self.window.workspace.capture_context()
        self.window.scope_panel.actor();r=self.picker.currentData()
        save_segment(self.window.db(),ctx.scope,self.name.text(),float(self.start.text()),float(self.end.text()),r[0] if r else None,r[1:] if r else None)
        self.reload();self.window.workspace.invalidate_research_snapshot();self.window.research_changed.emit()
    def calibration(self):
        self.window.viewer.pause();ctx=self.window.workspace.capture_context()
        path,_=QFileDialog.getOpenFileName(self,"Select calibration specification","","JSON (*.json)")
        if not path:return
        self.window.workspace.require_current(ctx)
        spec,fit=calibration_preview(path,ctx.scope)
        self.info.setText(f"Validated calibration preview only; independent check RMSE {fit.check_rmse_m:.4g} m\nFingerprint: {spec.fingerprint}\nNo metric movement measurement saved.")

def install(window):
    window.regions=RegionsPanel(window);window.add_panel("Regions","Segments and calibration",window.regions)
