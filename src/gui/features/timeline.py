"""One timeline for the registered video, with audited time-only corrections."""
from PySide6.QtCore import Qt
from src.gui.timeline_editor import TimelineEditorPanel
from src.services.timeline_service import TimelineService

class TimelineBinding:
    def __init__(self,window):
        self.window=window;self.panel=TimelineEditorPanel()
        self.panel.reload_requested.connect(lambda:window.guarded(self.reload))
        self.panel.seek_requested.connect(lambda t:window.guarded(lambda:self.seek(t)))
        self.panel.save_requested.connect(self.save)
        window.scope_changed.connect(self.clear)
        window.research_changed.connect(self.clear)
        window.frame_changed.connect(self.playhead)
    def clear(self):self.panel.set_snapshot(None)
    def reload(self):
        scope=self.window.workspace.state.scope
        if scope is None:self.clear();return
        with self.window.db()() as s:snap=TimelineService(s).snapshot(scope.project_id,scope.video_id)
        self.panel.set_snapshot(snap);self.panel.actor.setText(self.window.scope_panel.reviewer.text());self.playhead()
    def playhead(self):
        state=self.window.workspace.state
        if state.frame_ready:self.panel.set_playhead(state.scope.timestamp(state.frame_index))
    def seek(self,time):
        scope=self.window.workspace.state.scope
        if scope is None:raise ValueError("No current video")
        self.window.viewer.pause();self.window.viewer.seek(max(0,min(scope.frame_count-1,round(time*scope.fps))))
    def save(self,request):
        try:
            scope=self.window.workspace.state.scope;t=request.target
            if scope is None or (t.project_id,t.video_id)!=(scope.project_id,scope.video_id) or request.actor.strip()!=self.window.scope_panel.actor():raise ValueError("Scope or actor changed")
            self.window.viewer.pause()
            with self.window.db().begin() as s:
                service=TimelineService(s);service.apply(request);snap=service.snapshot(t.project_id,t.video_id)
            self.window.workspace.invalidate_research_snapshot();self.window.research_changed.emit()
            self.panel.saved(snap);self.playhead()
        except Exception as exc:self.panel.save_failed(f"Not saved: {type(exc).__name__}")

def install(window):
    binding=TimelineBinding(window);window.timeline=binding
    window.add_panel("Timeline","Behaviour timeline",binding.panel,Qt.BottomDockWidgetArea)
    window.add_action(window.research_menu,"Reload timeline",binding.reload)
    # Tabify panels by workflow, rather than consuming the entire video surface.
    for area in (Qt.LeftDockWidgetArea,Qt.RightDockWidgetArea):
        docks=[dock for dock in window.docks.values() if window.dockWidgetArea(dock)==area]
        for dock in docks[1:]:window.tabifyDockWidget(docks[0],dock)
        if docks:docks[0].raise_()
    window.resizeDocks([window.docks["Timeline"]],[240],Qt.Vertical)
