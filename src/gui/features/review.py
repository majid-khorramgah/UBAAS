"""Scoped annotation approval and append-only recovery in the desktop."""
from PySide6.QtWidgets import QScrollArea
from src.gui.manual_review_panel import ManualReviewPanel
from src.gui.manual_history_panel import ManualHistoryPanel
from src.services.manual_review_service import ManualReviewService
from src.services.manual_history_service import ManualHistoryService

class ReviewBinding:
    def __init__(self,window):
        self.window=window;self.panel=ManualReviewPanel();self.history=ManualHistoryPanel()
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
        self.panel.set_events(());self.history.set_history(None,())
    def clear_if_empty(self,*_):
        if self.panel.picker.currentData() is None:self.history.set_history(None,())
    def reload(self):
        self.clear();scope=self.window.workspace.state.scope
        if scope is None:return
        with self.window.db()() as s:rows=ManualReviewService(s).queue(scope.project_id,scope.video_id,status=None)
        self.panel.actor.setText(self.window.scope_panel.reviewer.text());self.history.actor.setText(self.panel.actor.text());self.panel.set_events(rows)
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
