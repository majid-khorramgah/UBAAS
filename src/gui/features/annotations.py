"""Frame-bound manual event editor plus independent in-memory duration drafts."""
from dataclasses import dataclass
from PySide6.QtWidgets import QWidget,QVBoxLayout,QHBoxLayout,QPushButton,QComboBox,QLabel,QScrollArea
from src.gui.annotation_selection import AnnotationSelectionPanel
from src.gui.event_editor import EventEditorPanel
from src.annotation import EventKind
from src.services.annotation_selection_service import AnnotationSelectionService
from src.services.manual_event_service import ManualEventService

def identity(token):
    return token.mode,token.subject_id,token.track_id,token.participant_ids

@dataclass(frozen=True)
class DurationDraft:
    selection: object
    category: object
    start: float
    actor: str
    @property
    def key(self):
        return (self.selection.context.project_id,self.selection.context.video_id,identity(self.selection),self.category.category_id)
    def finish(self,token,category,end,actor):
        if (token.context.project_id,token.context.video_id,identity(token),category.category_id)!=self.key:
            raise ValueError("Re-select the same identity and definition at the end frame")
        if actor!=self.actor or category!=self.category or token.subjects!=self.selection.subjects:
            raise ValueError("Researcher, definition or subject revision changed; discard and review draft")
        if end<=self.start:raise ValueError("Duration requires a later frame")
        return self.start,end

class AnnotationPanel(QWidget):
    def __init__(self,window):
        super().__init__();self.window=window;self.drafts={};self.context=None
        layout=QVBoxLayout(self)
        self.selection=AnnotationSelectionPanel();layout.addWidget(self.selection)
        self.editor=EventEditorPanel();layout.addWidget(self.editor)
        self.open_drafts=QComboBox();layout.addWidget(self.open_drafts)
        self.events=QComboBox();layout.addWidget(self.events)
        for entries in ((("Load current frame",self.reload),("Use playhead start",lambda:self.mark(self.editor.start)),("Use playhead end",lambda:self.mark(self.editor.end))),
                        (("Start duration",self.start),("Stop / prepare",self.stop),("Discard draft",self.discard)),
                        (("Edit selected event",self.edit),)):
            row=QHBoxLayout();layout.addLayout(row)
            for label,fn in entries:
                b=QPushButton(label);row.addWidget(b);b.clicked.connect(lambda _,f=fn:window.guarded(f))
        self.selection.selection_changed.connect(self.select)
        self.selection.refresh_requested.connect(lambda:window.guarded(self.reload))
        self.editor.new_requested.connect(lambda:window.guarded(self.reload))
        self.editor.save_requested.connect(self.save)
        window.frame_changed.connect(self.invalidate)
        window.scope_changed.connect(self.invalidate)
        window.research_changed.connect(self.invalidate)
    def invalidate(self):
        self.context=None;self.selection.set_catalog(None);self.editor.set_selection(None)
        self.editor.status.setText("Frame or data changed. Load current frame before saving. Open duration drafts remain unsaved.")
        self.render_drafts()
    def render_drafts(self):
        scope=self.window.workspace.state.scope
        self.open_drafts.clear()
        for d in self.drafts.values():
            if scope is not None and d.key[:2]==(scope.project_id,scope.video_id):
                self.open_drafts.addItem(f"{d.category.code} · {d.selection.track_id or d.selection.subject_id or d.selection.participant_ids} · start {d.start:g}s",d.key)
    def reload(self):
        self.window.viewer.pause();ctx=self.window.workspace.capture_context()
        with self.window.db()() as s:
            service=ManualEventService(s)
            cat=service.selection.catalog(ctx.annotation_context)
            categories=service.categories(ctx.annotation_context);segments=service.segments(ctx.annotation_context)
            events=service.events(ctx.scope.project_id,ctx.scope.video_id)
        self.editor.set_context(ctx.annotation_context,categories,segments)
        self.editor.actor.setText(self.window.scope_panel.reviewer.text())
        self.selection.set_catalog(cat);self.context=ctx
        self.events.clear()
        for e in events:self.events.addItem(f"Event #{e.event_id} · {e.after['start_time']:g}–{e.after['end_time']:g}s",e)
        self.render_drafts()
    def select(self,token):
        if token is not None:
            self.window.workspace.require_current(self.context)
        self.editor.set_selection(token)
    def mark(self,field):
        self.window.viewer.pause();ctx=self.window.workspace.capture_context()
        self.window.workspace.require_current(self.context)
        field.setText(str(ctx.annotation_context.timestamp))
    def start(self):
        self.window.workspace.require_current(self.context)
        token=self.editor.selection;c=self.editor.category.currentData()
        if token is None or c is None:raise ValueError("Choose explicit identity and behaviour")
        draft=DurationDraft(token,c,token.context.timestamp,self.window.scope_panel.actor())
        if draft.key in self.drafts:raise ValueError("This duration is already open")
        self.drafts[draft.key]=draft;self.render_drafts()
        self.editor.status.setText("Duration started (unsaved). You can start other behaviours independently.")
    def stop(self):
        self.window.workspace.require_current(self.context)
        d=self.drafts.get(self.open_drafts.currentData());token=self.editor.selection
        if d is None or token is None:raise ValueError("Select open draft and re-select identity")
        index=next((i for i in range(1,self.editor.category.count()) if self.editor.category.itemData(i)==d.category),-1)
        if index<0:raise ValueError("Definition changed or archived")
        self.editor.category.setCurrentIndex(index)
        start,end=d.finish(token,self.editor.category.currentData(),token.context.timestamp,self.window.scope_panel.actor())
        self.editor.target=None;self.editor.heading.setText("New duration event")
        self.editor.kind.setCurrentIndex(self.editor.kind.findData(EventKind.DURATION.value))
        self.editor.start.setText(str(start));self.editor.end.setText(str(end))
        self.editor.status.setText("Complete evidence, notes and reason, then save pending event.")
    def discard(self):
        key=self.open_drafts.currentData()
        if key in self.drafts:del self.drafts[key];self.render_drafts()
    def edit(self):
        self.window.workspace.require_current(self.context);entry=self.events.currentData()
        if entry is None:raise ValueError("Choose event")
        self.editor.load_event(entry);self.selection.clear_selection()
    def save(self,request):
        try:
            self.window.workspace.require_current(self.context)
            if request.actor.strip()!=self.window.scope_panel.actor() or request.selection!=self.editor.selection:raise ValueError("Researcher or selection changed")
            with self.window.db().begin() as s:entry=ManualEventService(s).save(request)
            for key,d in tuple(self.drafts.items()):
                if key==(request.selection.context.project_id,request.selection.context.video_id,identity(request.selection),request.category.category_id) and d.start==request.start_time and request.kind==EventKind.DURATION:
                    del self.drafts[key]
            self.editor.saved(entry);self.window.workspace.invalidate_research_snapshot();self.window.research_changed.emit();self.reload()
            self.editor.status.setText(f"Saved pending event {entry.event_id} (revision {entry.revision})")
        except Exception as exc:self.editor.save_failed(f"Not saved: {type(exc).__name__}")

def install(window):
    window.annotations=AnnotationPanel(window)
    scroll=QScrollArea();scroll.setWidgetResizable(True);scroll.setWidget(window.annotations)
    window.add_panel("Annotation","Behaviour annotation",scroll)
    window.add_action(window.research_menu,"Load annotation at displayed frame",window.annotations.reload)
