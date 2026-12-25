from PySide6.QtCore import Qt
from PySide6.QtWidgets import QWidget,QVBoxLayout,QHBoxLayout,QListWidget,QListWidgetItem,QPushButton,QInputDialog,QMessageBox
from src.services.desktop_track_capture import TrackCaptureService
from src.services.annotation_selection_service import AnnotationSelectionService
from src.services.subject_service import SubjectService

class TrackPanel(QWidget):
    def __init__(self,window):
        super().__init__();self.window=window;self.records={}
        layout=QVBoxLayout(self);self.items=QListWidget();layout.addWidget(self.items)
        for commands in ((("Refresh",self.reload),("Select",self.select),("Start Track",self.start)),
                         (("Save keyframe",self.keyframe),("End Track",self.finish))):
            row=QHBoxLayout();layout.addLayout(row)
            for title,handler in commands:
                button=QPushButton(title);row.addWidget(button)
                button.clicked.connect(lambda _,f=handler:window.guarded(f))
        window.scope_changed.connect(self.clear)
        self.items.itemDoubleClicked.connect(lambda _:window.guarded(self.select))
    def service(self):return TrackCaptureService(self.window.db())
    def context(self):return self.window.workspace.capture_context()
    def clear(self):self.records={};self.items.clear()
    def reload(self):
        scope=self.window.workspace.state.scope
        chosen=self.items.currentItem().data(Qt.UserRole) if self.items.currentItem() else None
        self.clear()
        if scope is None:return
        for r in self.service().list(scope):
            self.records[r.track.track_id]=r
            state="Open" if r.open else r.end_reason or "existing"
            item=QListWidgetItem(f"{r.track.track_code} [{state}]  {r.track.start_time:.2f}–{r.track.end_time:.2f}s")
            item.setData(Qt.UserRole,r.track.track_id);self.items.addItem(item)
            if chosen==r.track.track_id:self.items.setCurrentItem(item)
    def selected(self):
        item=self.items.currentItem()
        if not item:raise ValueError("Choose a track")
        return self.records[item.data(Qt.UserRole)]
    def draft(self):
        canvas=self.window.viewer.surface
        if canvas.draft is None:raise ValueError("Draw the person box first")
        self.window.workspace.require_current(canvas.draft.context)
        return canvas.draft
    def changed(self,track_id):
        self.window.viewer.surface.clear_draft()
        self.window.workspace.invalidate_research_snapshot()
        self.window.research_changed.emit();self.reload()
        for i in range(self.items.count()):
            if self.items.item(i).data(Qt.UserRole)==track_id:self.items.setCurrentRow(i)
    def start(self):
        self.window.viewer.pause()
        draft=self.draft();scope=draft.context.scope
        code,ok=QInputDialog.getText(self,"Start track","Track code")
        if not ok:return
        subjects=SubjectService(self.window.db()).list_subjects(scope.project_id)
        names=["Unassigned"]+[f"{s.subject_code} (#{s.subject_id})" for s in subjects]
        name,ok=QInputDialog.getItem(self,"Assign subject","Explicit subject choice",names,editable=False)
        if not ok:return
        sid=None if name==names[0] else subjects[names.index(name)-1].subject_id
        self.window.workspace.require_current(draft.context)
        result=self.service().start(scope,draft.context.frame_index,draft.xyxy,code,self.window.scope_panel.actor(),sid)
        self.changed(result.track_id)
    def select(self):
        r=self.selected();ctx=self.context()
        with self.window.db()() as s:
            token=AnnotationSelectionService(s).catalog(ctx.annotation_context).select_track(r.track.track_id)
        self.window.workspace.apply_selection(ctx,token)
        self.window.statusBar().showMessage(f"Selected track: {r.track.track_code}")
    def keyframe(self):
        self.window.viewer.pause();draft=self.draft();r=self.selected()
        result=self.service().keyframe(draft.context.scope,r,draft.context.frame_index,draft.xyxy,self.window.scope_panel.actor())
        self.changed(result.track_id)
    def finish(self):
        self.window.viewer.pause();ctx=self.context();r=self.selected()
        reason,ok=QInputDialog.getItem(self,"End Track","Observed outcome",["exited","lost","video_ended","manual_stop"],editable=False)
        if not ok:return
        self.window.workspace.require_current(ctx)
        if self.window.viewer.surface.draft is not None and reason!="lost":
            draft=self.draft()
            result=self.service().keyframe(ctx.scope,r,ctx.frame_index,draft.xyxy,self.window.scope_panel.actor(),finish_reason=reason)
        else:
            result=self.service().close_unobserved(ctx.scope,r,ctx.frame_index,self.window.scope_panel.actor(),reason)
        self.changed(result.track_id)

def install(window):
    window.tracks=TrackPanel(window)
    window.add_panel("Tracks","Research tracks",window.tracks,Qt.LeftDockWidgetArea)
    window.add_action(window.research_menu,"Start Track",window.tracks.start,"Ctrl+Shift+T",toolbar=True)
    window.add_action(window.research_menu,"Save keyframe",window.tracks.keyframe,"K",toolbar=True)
    window.add_action(window.research_menu,"End Track",window.tracks.finish,"Ctrl+Shift+E",toolbar=True)
