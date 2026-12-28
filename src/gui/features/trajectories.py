"""Researcher-reviewed image-plane trajectory editing and endpoint inspection."""
from PySide6.QtWidgets import QWidget,QVBoxLayout,QLabel,QPushButton,QPlainTextEdit,QInputDialog,QMessageBox
from src.services.trajectory_calculation_service import TrajectoryCalculationService
from src.services.trajectory_endpoint_service import endpoints_from_report
from src.services.trajectory_point_edit_service import TrajectoryPointEditService

class TrajectoryPanel(QWidget):
    def __init__(self,window):
        super().__init__();self.window=window
        layout=QVBoxLayout(self)
        layout.addWidget(QLabel("Image-plane centres (pixels), not ground-plane distances"))
        self.info=QPlainTextEdit();self.info.setReadOnly(True);layout.addWidget(self.info)
        for label,fn in (("Preview observed centres",lambda:self.preview(False)),
                         ("Inspect stored path",lambda:self.preview(True)),("Calibrated movement report",self.calibrated),
                         ("Store observed centre at frame",self.store),("Choose manual / bottom-centre point",self.store_manual),("Drag point on current frame",self.drag_mode),("Generate centres in range",self.batch),
                         ("Move stored point",lambda:self.change("move")),
                         ("Delete stored point",lambda:self.change("delete")),
                         ("Restore stored point",lambda:self.change("restore")),
                         ("Trajectory history and recovery",self.recover),("Undo latest trajectory change",lambda:self.recover("undo")),("Redo immediate trajectory recovery",lambda:self.recover("redo"))):
            b=QPushButton(label);layout.addWidget(b);b.clicked.connect(lambda _,f=fn:window.guarded(f))
        window.viewer.surface.trajectory_moved.connect(lambda tid,frame,xy:window.guarded(lambda:self.dragged(tid,frame,xy)))
        window.viewer.surface.trajectory_picked.connect(lambda tid,frame:window.guarded(lambda:self.seek_point(tid,frame)))
        window.scope_changed.connect(self.info.clear);window.research_changed.connect(self.info.clear)
    def drag_mode(self):
        self.window.viewer.pause();self.window.overlays.points.setChecked(True);self.window.viewer.surface.set_point_edit_mode()
        self.info.setPlainText("Drag a stored point from the displayed frame. Release to confirm a manual correction; pan/box mode exits point editing.")
    def dragged(self,tid,frame,xy):
        self.window.viewer.pause();ctx=self.window.workspace.capture_context()
        if frame!=ctx.frame_index:raise ValueError("Seek to point frame first")
        self.window.tracks.pick(tid)
        self.change("move",coordinates=xy)
    def store_manual(self):
        from src.trajectory import TrajectoryPointData
        from src.services.bounding_box_service import BoundingBoxService
        self.window.viewer.pause();ctx,key=self.target()
        box=BoundingBoxService(self.window.db()).list_boxes(*key,after_frame=ctx.frame_index-1,limit=1)
        from src.annotation.point_placement import proposed_point
        options=["Manual coordinates (ground contact only if verified)"]
        if box and box[0].frame_number==ctx.frame_index:options=["Box centre (derived)", "Bottom centre (manual evidence)",*options]
        mode,ok=QInputDialog.getItem(self,"Point placement","Choose source",options,editable=False)
        if not ok:return
        if mode=="Box centre (derived)":self.store();return
        suggestion=""
        if mode=="Bottom centre (manual evidence)":
            x,y=proposed_point(box[0].coordinates,"bottom");suggestion=f"{x},{y}"
        coord,ok=QInputDialog.getText(self,"Manual image-plane point","Verified x,y pixels. Bottom centre does not prove ground contact.",text=suggestion)
        if not ok:return
        x,y=(float(v.strip()) for v in coord.split(","))
        point=TrajectoryPointData(ctx.frame_index,ctx.scope.timestamp(ctx.frame_index),x,y,"manual")
        reason,ok=QInputDialog.getText(self,"Confirm manual point","Observed evidence/reason (pixel point only)")
        if not ok:return
        self.window.workspace.require_current(ctx)
        svc=TrajectoryPointEditService(self.window.db());snap=svc.read(*key,after_frame=ctx.frame_index-1,limit=1,include_deleted=True)
        svc.add_point(*key,point=point,expected_track_revision=snap.track_revision,expected_trajectory_revision=snap.trajectory_revision,confirmed=True,reviewer_id=self.window.scope_panel.actor(),reason=reason)
        self.window.tracks.changed(key[2]);self.preview(True)
    def seek_point(self,tid,frame):
        self.window.viewer.pause();self.window.viewer.seek(frame);self.window.tracks.pick(tid)
    def recover(self,mode=None):
        from src.services.trajectory_revision_service import TrajectoryRevisionService
        self.window.viewer.pause();ctx,key=self.target();svc=TrajectoryRevisionService(self.window.db())
        history=svc.history(*key)
        if not history.entries:raise ValueError("No trajectory history")
        latest=history.entries[-1]
        if mode=="undo":target=history.trajectory_revision-1
        elif mode=="redo":
            if latest.operation!="recover":raise ValueError("Redo requires immediate prior recovery")
            target=history.trajectory_revision-1
        else:
            labels=[f"{e.trajectory_revision} · {e.operation} · {e.reviewer_id} · {e.reason}" for e in history.entries if e.trajectory_revision<history.trajectory_revision]
            if history.earliest_revision<history.trajectory_revision:labels.insert(0,f"{history.earliest_revision} · earliest")
            if not labels:raise ValueError("No earlier trajectory revision")
            label,ok=QInputDialog.getItem(self,"Trajectory history","Select earlier revision",labels,editable=False)
            if not ok:return
            target=int(label.split(" · ")[0])
        plan=svc.preview(*key,target_revision=target)
        reason,ok=QInputDialog.getText(self,"Confirm trajectory recovery",f"Restore revision {target}; {len(plan.changes)} point changes as new revision. Reason")
        if not ok:return
        self.window.workspace.require_current(ctx)
        svc.recover(*key,target_revision=target,expected_track_revision=plan.track_revision,expected_trajectory_revision=plan.trajectory_revision,
            confirmed=True,reviewer_id=self.window.scope_panel.actor(),reason=reason)
        self.window.tracks.changed(key[2]);self.preview(True)
    def target(self):
        ctx=self.window.workspace.capture_context();record=self.window.tracks.selected()
        return ctx,(ctx.scope.project_id,ctx.scope.video_id,record.track.track_id)
    def preview(self,stored):
        self.window.viewer.pause()
        _,key=self.target()
        service=TrajectoryCalculationService(self.window.db())
        report=(service.analyze_stored if stored else service.preview_boxes)(*key)
        a=endpoints_from_report(report).analysis
        def describe(e):
            return "None" if e is None else f"{e.point.frame_number}: ({e.point.x:g}, {e.point.y:g}) — {e.classification}"
        self.info.setPlainText(f"Source: {report.source}\nPoints: {len(report.points)}\nFirst: {describe(a.first_observation)}\nLast: {describe(a.last_observation)}\nObservation gaps: {len(a.gaps)}\nEndpoint classification is evidence, not proof of crossing.")
    def calibrated(self):
        """Read-only metric report only from independently reviewed contacts."""
        import json
        from pathlib import Path
        from PySide6.QtWidgets import QFileDialog
        from src.gui.features.regions import calibration_preview
        from src.services.calibrated_movement_service import CalibratedMovementService,GroundContact,GroundContactReview
        self.window.viewer.pause();ctx,key=self.target()
        calibration_path,_=QFileDialog.getOpenFileName(self,"Validated calibration specification","","JSON (*.json)")
        if not calibration_path:return
        spec,_=calibration_preview(calibration_path,ctx.scope)
        path,_=QFileDialog.getOpenFileName(self,"Researcher-reviewed ground contacts (not automatic box centres)","","JSON (*.json)")
        if not path:return
        p=Path(path)
        if p.stat().st_size>5_000_000:raise ValueError("Ground-contact review too large")
        payload=json.loads(p.read_text(encoding="utf-8-sig"))
        if set(payload)!={"project_id","video_id","track_id","track_revision","contacts","confirmed","reviewer_id","reason"}:raise ValueError("Invalid reviewed contact structure")
        payload["contacts"]=tuple(GroundContact(**row) for row in payload["contacts"])
        review=GroundContactReview(**payload)
        if QMessageBox.question(self,"Ground-contact analysis","Use the supplied independently reviewed contacts? No coordinate or trajectory records will be changed.")!=QMessageBox.Yes:return
        self.window.workspace.require_current(ctx)
        report=CalibratedMovementService(self.window.db()).analyze_stored(*key,calibration=spec,ground_review=review)
        measured=report.observed_distance_m
        distance="Unavailable" if measured is None else f"{measured:.6g} m"
        speed="Unavailable" if report.mean_measured_speed_m_per_second is None else f"{report.mean_measured_speed_m_per_second:.6g} m/s"
        self.info.setPlainText(f"Calibration: {report.calibration_sha256}\nReviewed by: {review.reviewer_id}\nMeasured segments: {report.measured_segments} / {len(report.segments)}\nMeasured distance: {distance}\nMean measured speed: {speed}\nGaps and unavailable contacts excluded. No scientific approval or persistence implied.")
    def store(self):
        self.window.viewer.pause();ctx,key=self.target()
        svc=TrajectoryPointEditService(self.window.db())
        snapshot=svc.read(*key,after_frame=ctx.frame_index-1,limit=1,include_deleted=True)
        report=TrajectoryCalculationService(self.window.db()).preview_boxes(*key,first_frame=ctx.frame_index,last_frame=ctx.frame_index)
        if len(report.points)!=1:raise ValueError("Current frame needs an observed box")
        svc.add_point(*key,point=report.points[0],expected_track_revision=report.track_revision,
            expected_trajectory_revision=snapshot.trajectory_revision,confirmed=True,
            reviewer_id=self.window.scope_panel.actor(),reason="Researcher accepted observed centre")
        self.window.tracks.changed(key[2]);self.preview(True)
    def batch(self):
        self.window.viewer.pause();ctx,key=self.target()
        text,ok=QInputDialog.getText(self,"Generate centres from reviewed boxes","First,last frame (existing points are preserved)",text=f"0,{ctx.frame_index}")
        if not ok:return
        first,last=(int(x.strip()) for x in text.split(","))
        reason,ok=QInputDialog.getText(self,"Confirm range","Reason for deriving centres from observed boxes")
        if not ok:return
        self.window.workspace.require_current(ctx)
        from src.services.geometry_review_service import store_observed_centres
        count,skip=store_observed_centres(self.window.db(),ctx.scope,key[2],first,last,actor=self.window.scope_panel.actor(),reason=reason,confirmed=True)
        self.window.tracks.changed(key[2]);self.info.setPlainText(f"Created {count}; preserved {skip} existing points. Image-plane pixels.")
    def change(self,op,coordinates=None):
        self.window.viewer.pause();ctx,key=self.target()
        svc=TrajectoryPointEditService(self.window.db())
        snap=svc.read(*key,after_frame=ctx.frame_index-1,limit=1,include_deleted=True)
        if not snap.points or snap.points[0].data.frame_number!=ctx.frame_index:raise ValueError("No stored point at displayed frame")
        p=snap.points[0];kwargs={}
        if op=="move" and coordinates is not None:kwargs["coordinates"]=coordinates
        elif op=="move":
            coord,ok=QInputDialog.getText(self,"Move centre","Original pixel x, y",text=f"{p.data.x},{p.data.y}")
            if not ok:return
            kwargs["coordinates"]=tuple(float(x.strip()) for x in coord.split(","))
        reason,ok=QInputDialog.getText(self,"Confirm "+op,"Research reason")
        if not ok:return
        self.window.workspace.require_current(ctx)
        svc.change_point(*key,p.point_id,operation=op,expected_track_revision=snap.track_revision,
            expected_trajectory_revision=snap.trajectory_revision,expected_point_revision=p.revision,
            confirmed=True,reviewer_id=self.window.scope_panel.actor(),reason=reason,**kwargs)
        self.window.tracks.changed(key[2]);self.preview(True)

def install(window):
    window.trajectories=TrajectoryPanel(window)
    window.add_panel("Trajectories","Trajectory and endpoints",window.trajectories)
