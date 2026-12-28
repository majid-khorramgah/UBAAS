"""Research recovery chooser; explicit commands, not implicit clock ordering."""
from PySide6.QtWidgets import QDialog,QVBoxLayout,QHBoxLayout,QComboBox,QLabel,QPushButton,QListWidget,QListWidgetItem,QInputDialog,QMessageBox,QPlainTextEdit
from PySide6.QtCore import Qt
from sqlalchemy import select
from src.database.models import Track,ResearchBoundingBox,TrackEditOperation
from src.annotation.recovery_batch import RecoveryCommand,DOMAINS
from src.services.workspace_recovery_service import WorkspaceRecoveryService
from src.services.unified_revision_service import UnifiedRevisionService
from src.services.manual_event_service import ManualEventService
from src.services.trajectory_revision_service import TrajectoryRevisionService

class RecoveryBinding:
    def __init__(self,w):self.w=w
    def open(self,default=None):
        scope=self.w.workspace.state.scope
        if scope is None:raise ValueError("Open registered video")
        self.w.viewer.pause();pid,vid=scope.project_id,scope.video_id
        d=QDialog(self.w);d.setWindowTitle("Research recovery center");d.resize(850,650);layout=QVBoxLayout(d)
        layout.addWidget(QLabel("Choose explicit targets and operations. Queued commands commit together or roll back together."))
        mode=QComboBox();mode.addItems(DOMAINS);operation=QComboBox();operation.addItems(["undo","redo","restore"])
        if default:operation.setCurrentText(default)
        row=QHBoxLayout();layout.addLayout(row);row.addWidget(mode);row.addWidget(operation)
        history=QPlainTextEdit();history.setReadOnly(True);layout.addWidget(history)
        cursor=None
        def page(reset=False):
            nonlocal cursor
            if reset:cursor=None;history.clear()
            result=UnifiedRevisionService(self.w.db()).history(pid,vid,after=cursor,limit=100)
            history.appendPlainText("\n".join(f"{e.domain} #{e.entity_id} · {e.operation} · {e.created_at} · {e.reviewer_id or '-'} · {e.reason or '-'}" for e in result.entries));cursor=result.next_cursor
            next_button.setEnabled(cursor is not None)
        next_button=QPushButton("Next 100 history rows");layout.addWidget(next_button);next_button.clicked.connect(lambda:self.w.guarded(page))
        b=QPushButton("Reload shared track/box history");layout.addWidget(b);b.clicked.connect(lambda:self.w.guarded(lambda:page(True)))
        queue=QListWidget();layout.addWidget(queue)
        def pick(label,items):
            if not items:raise ValueError("No available target")
            names=[a for a,_ in items];v,ok=QInputDialog.getItem(d,"Choose recovery target",label,names,editable=False)
            return items[names.index(v)][1] if ok else None
        def build():
            domain=mode.currentText();op=operation.currentText()
            with self.w.db()() as s:
                tracks=list(s.scalars(select(Track).where(Track.video_id==vid).order_by(Track.id)))
                if domain=="behaviour":
                    events=ManualEventService(s).events(pid,vid)
                    event=pick("Managed event",[(f"#{e.event_id} · {e.after['start_time']:g}–{e.after['end_time']:g}s · rev {e.revision}",e) for e in events])
                    if event is None:return
                    target=None
                    if op=="restore":
                        from src.services.behaviour_revision_service import BehaviourRevisionService
                        entries=BehaviourRevisionService(s).history(pid,vid,event.event_id)
                        target=pick("Earlier revision",[(f"{e.revision}: {e.action}",e.revision) for e in entries[:-1]])
                        if target is None:return
                    cmd=RecoveryCommand(domain,op,event.event_id,event.revision,target_revision=target)
                elif domain=="topology":
                    operations=list(s.scalars(select(TrackEditOperation).where(TrackEditOperation.video_id==vid).order_by(TrackEditOperation.id)))
                    o=pick("Topology operation",[(f"#{x.id}: {x.operation}",x) for x in operations])
                    if o is None:return
                    tids={i for i in (o.source_first_id,o.source_second_id,o.result_first_id,o.result_second_id) if i is not None}
                    revisions=tuple((t.id,t.revision) for t in tracks if t.id in tids)
                    if len(revisions)!=len(tids):raise ValueError("Participant disappeared")
                    cmd=RecoveryCommand(domain,op,o.id,None,topology_revisions=revisions)
                else:
                    t=pick("Track",[(f"#{t.id} · {t.track_code} · rev {t.revision}",t) for t in tracks])
                    if t is None:return
                    if domain=="box":
                        boxes=list(s.scalars(select(ResearchBoundingBox).where(ResearchBoundingBox.track_id==t.id).order_by(ResearchBoundingBox.frame_number)))
                        box=pick("Box/frame",[(f"Frame {b.frame_number} · box #{b.id} · rev {b.revision}",b) for b in boxes])
                        if box is None:return
                        cmd=RecoveryCommand(domain,op,box.id,box.revision,t.id)
                    elif domain=="trajectory":
                        h=TrajectoryRevisionService(self.w.db()).history(pid,vid,t.id);target=None
                        if op=="restore":
                            target=pick("Earlier revision",[(str(i),i) for i in sorted({h.earliest_revision,*[entry.trajectory_revision for entry in h.entries]}-{h.trajectory_revision})])
                            if target is None:return
                        cmd=RecoveryCommand(domain,op,t.id,h.trajectory_revision,t.id,h.track_revision,target)
                    else:cmd=RecoveryCommand(domain,op,t.id,t.revision,t.id)
            item=QListWidgetItem(f"{cmd.operation.upper()} {cmd.domain} #{cmd.entity_id} · rev {cmd.revision}");item.setData(Qt.UserRole,cmd);queue.addItem(item)
        row=QHBoxLayout();layout.addLayout(row)
        for label,fn in (("Add recovery command",build),("Remove selected",lambda:queue.takeItem(queue.currentRow()) if queue.currentRow()>=0 else None)):
            b=QPushButton(label);row.addWidget(b);b.clicked.connect(lambda _,f=fn:self.w.guarded(f))
        def commit():
            if self.w.workspace.state.scope!=scope:raise ValueError("Scope changed")
            commands=tuple(queue.item(i).data(Qt.UserRole) for i in range(queue.count()))
            if not commands:raise ValueError("Add commands")
            reason,ok=QInputDialog.getText(d,"Confirm recovery","Observed evidence/reason; recovered events return to pending")
            if not ok:return
            if QMessageBox.question(d,"Atomic recovery",f"Apply all {len(commands)} explicit commands?")!=QMessageBox.Yes:return
            WorkspaceRecoveryService(self.w.db()).apply(pid,vid,commands,confirmed=True,actor=self.w.scope_panel.actor(),reason=reason)
            queue.clear();self.w.workspace.invalidate_research_snapshot();self.w.research_changed.emit();page(True)
        b=QPushButton("Confirm and apply queued recovery");layout.addWidget(b);b.clicked.connect(lambda:self.w.guarded(commit))
        b=QPushButton("Close");layout.addWidget(b);b.clicked.connect(d.accept)
        page(True);d.exec()
def install(window):
    binding=RecoveryBinding(window);window.recovery=binding
    window.add_action(window.edit_menu,"Research recovery center",binding.open)
    window.add_action(window.edit_menu,"Undo research (choose target)",lambda:binding.open("undo"),"Ctrl+Alt+Z")
    window.add_action(window.edit_menu,"Redo research (choose target)",lambda:binding.open("redo"),"Ctrl+Alt+Y")
