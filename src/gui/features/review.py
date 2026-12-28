"""Scoped annotation approval and append-only recovery in the desktop."""
from PySide6.QtWidgets import QScrollArea,QPushButton,QLabel,QInputDialog,QMessageBox,QDialog,QVBoxLayout,QListWidget,QListWidgetItem,QDialogButtonBox,QComboBox
from PySide6.QtCore import Qt
from src.services.manual_review_service import ReviewRequest,ReviewDecision
from src.annotation import ValidationStatus
from src.gui.manual_review_panel import ManualReviewPanel
from src.gui.manual_history_panel import ManualHistoryPanel
from src.services.manual_review_service import ManualReviewService
from src.services.manual_history_service import ManualHistoryService

class ReviewBinding:
    def __init__(self,window):
        self.window=window;self.panel=ManualReviewPanel();self.history=ManualHistoryPanel()
        self.counts=QLabel();self.panel.layout().insertWidget(0,self.counts)
        for label,fn in (("Previous visible event",lambda:self.navigate(-1)),("Next visible event",lambda:self.navigate(1)),("Seek to selected event",self.seek),("Approve and advance",self.approve_advance),("Batch review pending",self.batch),("Quality findings report",self.quality)):
            b=QPushButton(label);self.panel.layout().addWidget(b);b.clicked.connect(lambda _,f=fn:window.guarded(f))
        self.panel.reload_requested.connect(lambda:window.guarded(self.reload))
        self.panel.inspect_requested.connect(self.inspect)
        self.panel.review_requested.connect(self.decide)
        self.panel.picker.currentIndexChanged.connect(self.clear_if_empty)
        self.history.reload_requested.connect(lambda:window.guarded(self.reload_history))
        for mode in ("restore","undo","redo"):
            getattr(self.history,mode+"_requested").connect(lambda request,m=mode:self.recover(m,request))
        window.scope_changed.connect(self.clear);window.research_changed.connect(self.clear)
    def validate(self,target,actor=None):
        scope=self.window.workspace.state.scope
        if scope is None or (target.project_id,target.video_id)!=(scope.project_id,scope.video_id):raise ValueError("Wrong video")
        if actor is not None and actor.strip()!=self.window.scope_panel.actor():raise ValueError("Researcher changed")
    def clear(self):
        self.counts.clear()
        self.panel.set_events(());self.history.set_history(None,())
    def clear_if_empty(self,*_):
        if self.panel.picker.currentData() is None:self.history.set_history(None,())
    def reload(self):
        self.clear();scope=self.window.workspace.state.scope
        if scope is None:return
        with self.window.db()() as s:rows=ManualReviewService(s).queue(scope.project_id,scope.video_id,status=None)
        self.panel.actor.setText(self.window.scope_panel.reviewer.text());self.history.actor.setText(self.panel.actor.text());self.panel.set_events(rows)
        self.counts.setText(" | ".join(f"{status.title()}: {sum(e.status.value==status for e in rows)}" for status in ("pending","approved","rejected")))
    def navigate(self,direction):
        from src.analysis.quality_filters import adjacent_review_id
        picker=self.panel.picker;current=picker.currentData()
        ids=[picker.itemData(i).target.event_id for i in range(1,picker.count())]
        target=adjacent_review_id(ids,current.target.event_id if current else None,direction)
        if target is not None:self.panel.picker.setCurrentIndex(ids.index(target)+1);self.seek()
    def seek(self):
        event=self.panel.picker.currentData()
        if event is None:raise ValueError("Select event")
        self.validate(event.target)
        scope=self.window.workspace.state.scope
        self.window.viewer.pause();self.window.viewer.seek(max(0,min(scope.frame_count-1,round(event.start*scope.fps))))
    def decide_target(self,target,decision):
        self.validate(target)
        self.window.viewer.pause()
        reason,ok=QInputDialog.getText(self.panel,"Confirm reviewed observation",f"{decision.value.title()} event #{target.event_id}: evidence/reason")
        if not ok:return False
        if QMessageBox.question(self.panel,"Confirm decision","I have inspected the observation and confirm this decision?")!=QMessageBox.Yes:return False
        self.validate(target)
        with self.window.db().begin() as s:ManualReviewService(s).decide(ReviewRequest(target,decision,self.window.scope_panel.actor(),reason,True))
        self.changed();return True
    def approve_advance(self):
        event=self.panel.picker.currentData()
        if event is None:raise ValueError("Select a pending event")
        if event.status is not ValidationStatus.PENDING:raise ValueError("Only pending events")
        from src.analysis.quality_filters import adjacent_review_id
        picker=self.panel.picker
        ids=[picker.itemData(i).target.event_id for i in range(1,picker.count()) if picker.itemData(i).status is ValidationStatus.PENDING]
        target=adjacent_review_id(ids,event.target.event_id,1)
        if self.decide_target(event.target,ReviewDecision.APPROVE):
            self.panel.status.setCurrentText("pending")
            idx=next((i for i in range(1,picker.count()) if picker.itemData(i).target.event_id==target),None)
            if idx is not None:self.panel.picker.setCurrentIndex(idx);self.seek()
            else:self.panel.feedback.setText("Approved. No next visible pending event.")
    def batch(self):
        scope=self.window.workspace.state.scope
        if scope is None:raise ValueError("Open video")
        with self.window.db()() as s:
            svc=ManualReviewService(s);events=svc.queue(scope.project_id,scope.video_id)
            rows=[(e,svc.inspect(e.target)) for e in events]
        d=QDialog(self.panel);d.setWindowTitle("Review pending observations");d.resize(750,500);layout=QVBoxLayout(d)
        layout.addWidget(QLabel("Check only observations you have inspected. Each event is revalidated; entire batch rolls back on conflict."))
        items=QListWidget();layout.addWidget(items)
        for e,report in rows:
            item=QListWidgetItem(f"#{e.target.event_id} {e.code} {e.start:g}–{e.end:g}s | "+", ".join(f"{f.severity.value}:{f.code}" for f in report.findings))
            item.setFlags(item.flags()|Qt.ItemIsUserCheckable);item.setCheckState(Qt.Unchecked);item.setData(Qt.UserRole,e.target);items.addItem(item)
        decision=QComboBox();decision.addItem("Approve",ReviewDecision.APPROVE);decision.addItem("Reject",ReviewDecision.REJECT);layout.addWidget(decision)
        buttons=QDialogButtonBox(QDialogButtonBox.Ok|QDialogButtonBox.Cancel);layout.addWidget(buttons);buttons.accepted.connect(d.accept);buttons.rejected.connect(d.reject)
        if not d.exec():return
        targets=[items.item(i).data(Qt.UserRole) for i in range(items.count()) if items.item(i).checkState()==Qt.Checked]
        if not targets:return
        reason,ok=QInputDialog.getText(self.panel,"Confirm review batch",f"Evidence/reason for {len(targets)} reviewed events")
        if not ok:return
        actor=self.window.scope_panel.actor()
        requests=[]
        for target in targets:self.validate(target);requests.append(ReviewRequest(target,decision.currentData(),actor,reason,True))
        with self.window.db().begin() as s:ManualReviewService(s).decide_many(requests)
        self.changed();self.panel.feedback.setText(f"Committed {len(requests)} review decisions.")
    def quality(self):
        scope=self.window.workspace.state.scope
        if scope is None:raise ValueError("Open video")
        from src.services.workspace_quality_service import quality_report
        report=quality_report(self.window.db(),scope.project_id,scope.video_id)
        from src.analysis.quality_filters import filter_findings,export_findings
        from PySide6.QtWidgets import QHBoxLayout,QLineEdit,QTableWidget,QTableWidgetItem,QFileDialog
        d=QDialog(self.panel);d.resize(950,620);d.setWindowTitle("Scoped quality dashboard")
        layout=QVBoxLayout(d);summary=QLabel(report.summary);summary.setWordWrap(True);layout.addWidget(summary)
        row=QHBoxLayout();layout.addLayout(row)
        severity=QComboBox();severity.addItem("All severities",None)
        for k in sorted({f[0] for f in report.findings}):severity.addItem(k,k)
        domain=QComboBox();domain.addItem("All domains",None)
        for k in sorted({f[1] for f in report.findings}):domain.addItem(k,k)
        search=QLineEdit(placeholderText="Filter by code, finding or entity ID")
        for w in (severity,domain,search):row.addWidget(w)
        count=QLabel();layout.addWidget(count);table=QTableWidget(0,4);table.setHorizontalHeaderLabels(["Severity","Domain","ID","Finding"]);table.horizontalHeader().setStretchLastSection(True);layout.addWidget(table)
        visible=[]
        def refresh(*_):
            visible[:]=filter_findings(report.findings,severity=severity.currentData(),domain=domain.currentData(),query=search.text())
            table.setRowCount(len(visible));count.setText(f"{len(visible)} of {len(report.findings)} findings")
            for i,f in enumerate(visible):
                for j,v in enumerate(f):
                    item=QTableWidgetItem(str(v));item.setFlags(Qt.ItemIsSelectable|Qt.ItemIsEnabled);table.setItem(i,j,item)
        def export():
            if self.window.workspace.state.scope!=scope:raise ValueError("Scope changed")
            path,_=QFileDialog.getSaveFileName(d,"Export filtered findings","quality-findings.csv","CSV (*.csv)")
            if path:export_findings(path,visible)
        for w in (severity,domain):w.currentIndexChanged.connect(refresh)
        search.textChanged.connect(refresh)
        b=QPushButton("Export filtered findings");layout.addWidget(b);b.clicked.connect(lambda:self.window.guarded(export))
        def reload_report():
            nonlocal report
            if self.window.workspace.state.scope!=scope:raise ValueError("Scope changed")
            report=quality_report(self.window.db(),scope.project_id,scope.video_id);summary.setText(report.summary)
            for box,index in ((severity,0),(domain,1)):
                prior=box.currentData();box.blockSignals(True);box.clear();box.addItem("All",None)
                for k in sorted({f[index] for f in report.findings}):box.addItem(k,k)
                box.setCurrentIndex(max(0,box.findData(prior)));box.blockSignals(False)
            refresh()
        def locate(row,column):
            if row>=len(visible) or self.window.workspace.state.scope!=scope:return
            _,kind,ident,_=visible[row]
            if kind=="track":
                self.window.tracks.pick(ident);self.window.tracks.jump("start")
            elif kind=="event":
                self.reload();self.panel.status.setCurrentText("all")
                index=next((i for i in range(1,self.panel.picker.count()) if self.panel.picker.itemData(i).target.event_id==ident),-1)
                if index<0:raise ValueError("Event unavailable")
                self.panel.picker.setCurrentIndex(index);self.seek();self.window.docks["Review"].show()
            else:raise ValueError("Inspect this finding with the relevant geometry/identity editor")
        button=QPushButton("Refresh findings");layout.addWidget(button);button.clicked.connect(lambda:self.window.guarded(reload_report))
        table.cellDoubleClicked.connect(lambda r,c:self.window.guarded(lambda:locate(r,c)))
        refresh();d.exec()
    def inspect(self,target):
        try:
            self.validate(target)
            with self.window.db()() as s:
                report=ManualReviewService(s).inspect(target);rows=ManualHistoryService(s).history(target)
            self.panel.show_findings(report);self.history.set_history(target,rows)
        except Exception as exc:
            self.history.set_history(None,());self.panel.feedback.setText(f"Reload required: {type(exc).__name__}")
    def reload_history(self):
        entry=self.panel.picker.currentData()
        if entry is not None:self.inspect(entry.target)
    def changed(self):
        self.window.workspace.invalidate_research_snapshot();self.window.research_changed.emit();self.reload()
    def decide(self,request):
        try:
            self.validate(request.target,request.actor);self.window.viewer.pause()
            with self.window.db().begin() as s:ManualReviewService(s).decide(request)
            self.changed();self.panel.feedback.setText("Decision committed.")
        except Exception as exc:self.panel.failed(f"Not saved: {type(exc).__name__}")
    def recover(self,mode,request):
        try:
            self.validate(request.target,request.actor);self.window.viewer.pause()
            with self.window.db().begin() as s:
                service=ManualHistoryService(s)
                if mode=="restore":service.restore(request)
                else:getattr(service,mode)(request.target,actor=request.actor,reason=request.reason,confirmed=request.confirmed)
            self.changed();self.history.feedback.setText("Recovery recorded as a new pending revision.")
        except Exception as exc:self.history.failed(f"Not saved: {type(exc).__name__}")

def install(window):
    binding=ReviewBinding(window);window.review=binding
    for name,title,panel in (("Review","Annotation review",binding.panel),("History","Annotation revision history",binding.history)):
        scroll=QScrollArea();scroll.setWidgetResizable(True);scroll.setWidget(panel)
        dock=window.add_panel(name,title,scroll);window.tabifyDockWidget(window.docks["Scope"],dock)
    window.docks["Scope"].raise_()
    window.add_action(window.research_menu,"Reload annotation review",binding.reload)
    window.add_action(window.research_menu,"Approve and advance",binding.approve_advance)
    window.add_action(window.analysis_menu,"Research quality findings",binding.quality)
