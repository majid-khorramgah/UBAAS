"""Local stored geometry/time continuity candidate review, not identity inference."""
from datetime import datetime,timezone
from sqlalchemy import select,func
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog,QVBoxLayout,QHBoxLayout,QLabel,QComboBox,QListWidget,QListWidgetItem,QPushButton,QInputDialog,QMessageBox,QPlainTextEdit
from src.database.models import TrackingRun,DetectionRun,TrackingFrame,DetectionFrame,Video
from src.services.reid_persistence_service import ReIDPersistenceService
from src.reid import CandidatePolicy,ReviewAction
class ContinuityReview:
    def __init__(self,w):self.w=w
    def open(self):
        scope=self.w.workspace.state.scope
        if scope is None:raise ValueError("Open registered video")
        self.w.viewer.pause();d=QDialog(self.w);d.setWindowTitle("Continuity candidate review");d.resize(850,650);layout=QVBoxLayout(d)
        label=QLabel("Review geometry/time hypotheses from completed tracking runs. No appearance inference or research identity assignment.");label.setWordWrap(True);layout.addWidget(label)
        svc=ReIDPersistenceService(self.w.db());runs=QComboBox();batch=QComboBox();layout.addWidget(runs);layout.addWidget(batch)
        with self.w.db()() as s:
            records=s.execute(select(TrackingRun.id,TrackingRun.tracker_name,TrackingRun.frame_step).join(DetectionRun,TrackingRun.detection_run_id==DetectionRun.id).join(Video,DetectionRun.video_id==Video.id).where(Video.id==scope.video_id,Video.project_id==scope.project_id,Video.archived_at.is_(None),TrackingRun.status=="completed",DetectionRun.status=="completed").order_by(TrackingRun.id)).all()
        for rid,name,step in records:runs.addItem(f"Run #{rid} · {name} · step {step}",(rid,step))
        if not records:raise ValueError("No completed tracking run")
        items=QListWidget();layout.addWidget(items);details=QPlainTextEdit();details.setReadOnly(True);layout.addWidget(details);snapshot=None
        def verify_scope():
            if self.w.workspace.state.scope!=scope:raise ValueError("Scope changed")
        def load():
            nonlocal snapshot
            verify_scope();items.clear();details.clear();snapshot=None
            if batch.currentData() is None:return
            snapshot=svc.load(batch.currentData())
            if (snapshot.tracking_run_id,snapshot.video_id)!=(runs.currentData()[0],scope.video_id):raise ValueError("Batch outside scope")
            for c in snapshot.cases:
                a,b=c.candidate.proposal.previous,c.candidate.proposal.following
                row=QListWidgetItem(f"#{c.candidate.rank}: tracker {a.key.tracker_id} → {b.key.tracker_id} | {a.frame_index} → {b.frame_index} | {c.status.value}");row.setData(Qt.UserRole,c);items.addItem(row)
            details.setPlainText(f"Batch #{snapshot.batch_id}\nProtocol: {snapshot.batch.protocol}\nSource digest: {snapshot.fingerprint}\n{snapshot.summary}")
        def refresh_batches(select_id=None):
            batch.blockSignals(True);batch.clear()
            for bid in svc.list_batches(runs.currentData()[0]):batch.addItem(f"Candidate batch #{bid}",bid)
            if select_id is not None:batch.setCurrentIndex(batch.findData(select_id))
            batch.blockSignals(False);load()
        def create():
            verify_scope();rid,step=runs.currentData()
            with self.w.db()() as s:
                a,b=s.execute(select(func.min(DetectionFrame.frame_index),func.max(DetectionFrame.frame_index)).join(TrackingFrame,TrackingFrame.detection_frame_id==DetectionFrame.id).where(TrackingFrame.run_id==rid)).one()
            if a is None:raise ValueError("No stored frames")
            raw,ok=QInputDialog.getText(d,"Frame slice","First,last source frames (max 10000 samples)",text=f"{a},{min(b,a+9999*step)}")
            if not ok:return
            first,last=(int(x.strip()) for x in raw.split(","))
            gap,ok=QInputDialog.getDouble(d,"Gap policy","Maximum elapsed seconds",2,0.001,10000,3)
            if not ok:return
            dist,ok=QInputDialog.getDouble(d,"Distance policy","Maximum pixel endpoint distance",100,0.01,100000,2)
            if not ok:return
            if QMessageBox.question(d,"Generate hypotheses","Persist candidate review batch? No research identity is assigned.")!=QMessageBox.Yes:return
            refresh_batches(svc.create_batch(rid,first_frame=first,last_frame=last,policy=CandidatePolicy(gap,dist)))
        def selected():
            item=items.currentItem()
            if item is None:raise ValueError("Choose candidate")
            return item.data(Qt.UserRole)
        def inspect():
            if items.currentItem() is None:return
            c=selected();p=c.candidate.proposal
            details.setPlainText(f"Candidate {c.candidate.candidate_id}\nGap: {p.gap_seconds:g}s · distance: {p.distance_pixels:g}px\nStatus: {c.status.value}; revision: {c.revision}\n"+"\n".join(f"{e.reviewed_at.isoformat()} {e.action.value} {e.reviewer_id}: {e.reason}" for e in snapshot.history if e.candidate_id==c.candidate.candidate_id))
        def seek(following):
            verify_scope();p=selected().candidate.proposal;frame=(p.following if following else p.previous).frame_index
            if not 0<=frame<scope.frame_count:raise ValueError("Frame outside current viewer")
            self.w.viewer.seek(frame)
        def decide(action):
            verify_scope();c=selected();reason,ok=QInputDialog.getText(d,"Candidate review","Evidence/reason; decision affects candidate queue only")
            if not ok:return
            svc.review(snapshot.batch_id,c.candidate.candidate_id,action,reviewer_id=self.w.scope_panel.actor(),reason=reason,reviewed_at=datetime.now(timezone.utc),expected_revision=c.revision);load()
        row=QHBoxLayout();layout.addLayout(row)
        for label,fn in (("Generate batch",create),("Previous frame",lambda:seek(False)),("Following frame",lambda:seek(True)),("Reload",load)):
            b=QPushButton(label);row.addWidget(b);b.clicked.connect(lambda _,f=fn:self.w.guarded(f))
        row=QHBoxLayout();layout.addLayout(row)
        for action in ReviewAction:
            b=QPushButton(action.value.replace("_"," ").title());row.addWidget(b);b.clicked.connect(lambda _,a=action:self.w.guarded(lambda:decide(a)))
        runs.currentIndexChanged.connect(lambda _:self.w.guarded(refresh_batches));batch.currentIndexChanged.connect(lambda _:self.w.guarded(load));items.currentItemChanged.connect(lambda *_:self.w.guarded(inspect))
        refresh_batches();d.exec()
def install(window):
    window.continuity_review=ContinuityReview(window)
    window.add_action(window.research_menu,"Review tracking continuity candidates",window.continuity_review.open)
