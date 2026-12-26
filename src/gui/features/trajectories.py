"""Researcher-reviewed image-plane trajectory editing and endpoint inspection."""
from PySide6.QtWidgets import QWidget,QVBoxLayout,QLabel,QPushButton,QPlainTextEdit,QInputDialog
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
                         ("Inspect stored path",lambda:self.preview(True)),
                         ("Store observed centre at frame",self.store),
                         ("Move stored point",lambda:self.change("move")),
                         ("Delete stored point",lambda:self.change("delete")),
                         ("Restore stored point",lambda:self.change("restore"))):
            b=QPushButton(label);layout.addWidget(b);b.clicked.connect(lambda _,f=fn:window.guarded(f))
        window.scope_changed.connect(self.info.clear);window.research_changed.connect(self.info.clear)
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
    def change(self,op):
        self.window.viewer.pause();ctx,key=self.target()
        svc=TrajectoryPointEditService(self.window.db())
        snap=svc.read(*key,after_frame=ctx.frame_index-1,limit=1,include_deleted=True)
        if not snap.points or snap.points[0].data.frame_number!=ctx.frame_index:raise ValueError("No stored point at displayed frame")
        p=snap.points[0];kwargs={}
        if op=="move":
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
