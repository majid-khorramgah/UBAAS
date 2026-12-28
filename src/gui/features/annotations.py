"""Frame-bound manual event editor plus recoverable, unreviewed duration drafts."""
from src.gui.compact_controls import CompactControls
from PySide6.QtWidgets import QWidget,QVBoxLayout,QHBoxLayout,QPushButton,QComboBox,QLabel,QScrollArea,QInputDialog,QMessageBox
from PySide6.QtCore import Qt
from PySide6.QtGui import QShortcut,QKeySequence
from src.gui.annotation_selection import AnnotationSelectionPanel
from src.gui.event_editor import EventEditorPanel
from src.annotation import EventKind, ManualEventRequest
from src.services.annotation_selection_service import AnnotationSelectionService
from src.services.manual_event_service import ManualEventService

from src.annotation.duration_draft import DurationDraft, identity
from src.services.duration_draft_service import DurationDraftService

class AnnotationPanel(QWidget):
    def __init__(self,window):
        super().__init__();self.window=window;self.drafts={};self.context=None;self.remembered=None;self.palette_rows=();self.quick_shortcuts=[]
        layout=QVBoxLayout(self)
        self.selection=AnnotationSelectionPanel();layout.addWidget(self.selection)
        self.editor=EventEditorPanel();layout.addWidget(self.editor)
        self.open_drafts=QComboBox();layout.addWidget(self.open_drafts)
        self.events=QComboBox();layout.addWidget(self.events)
        self.quick_kind=QComboBox();self.quick_kind.addItem("Duration toggle",EventKind.DURATION);self.quick_kind.addItem("Point event",EventKind.INSTANTANEOUS)
        layout.addWidget(self.quick_kind)
        self.quick_info=QLabel("Select identity to use quick behaviour buttons");self.quick_info.setWordWrap(True);layout.addWidget(self.quick_info)
        self.quick_box=QWidget();self.quick_layout=CompactControls(self.quick_box);layout.addWidget(self.quick_box)
        b=QPushButton("Open Ethogram editor");layout.addWidget(b);b.clicked.connect(lambda:window.guarded(self.open_ethogram))
        b=QPushButton("Reload quick behaviours");layout.addWidget(b);b.clicked.connect(lambda:window.guarded(self.load_palette))
        b=QPushButton("Stop all prepared durations");layout.addWidget(b);b.clicked.connect(lambda:window.guarded(self.stop_all))
        b=QPushButton("Close track drafts at confirmed end");layout.addWidget(b);b.clicked.connect(lambda:window.guarded(self.close_track_drafts))
        for entries in ((("Load current frame",self.reload),("Use playhead start",lambda:self.mark(self.editor.start)),("Use playhead end",lambda:self.mark(self.editor.end))),
                        (("Start duration",self.start),("Stop / prepare",self.stop),("Discard draft",self.discard)),
                        (("Edit selected event",self.edit),("Stage interval in timeline",self.stage_interval))):
            row=CompactControls();layout.addLayout(row)
            for label,fn in entries:
                b=QPushButton(label);row.addWidget(b);b.clicked.connect(lambda _,f=fn:window.guarded(f))
        self.selection.selection_changed.connect(self.select)
        self.selection.clear_button.clicked.connect(self.forget_selection)
        self.selection.refresh_requested.connect(lambda:window.guarded(self.reload))
        self.editor.new_requested.connect(lambda:window.guarded(self.reload))
        self.editor.save_requested.connect(self.save)
        window.frame_changed.connect(self.invalidate)
        window.scope_changed.connect(self.scope_clear)
        window.research_changed.connect(self.invalidate)
        window.scope_panel.reviewer.editingFinished.connect(lambda:window.guarded(self.reload_drafts))
    def open_ethogram(self):
        if self.window.workspace.state.project_id is None:raise ValueError("Choose project")
        self.window.viewer.pause()
        binding=self.window.ethogram
        if binding.panel.project_id!=self.window.workspace.state.project_id:binding.reload()
        dock=self.window.docks["Ethogram"];dock.show();dock.raise_()
    def scope_clear(self):
        self.remembered=None;self.quick_info.setText("Select identity to use quick behaviour buttons");self.invalidate();self.clear_palette()
        if self.window.workspace.state.scope is not None:
            self.window.guarded(self.load_palette);self.window.guarded(self.reload_drafts)
        else:self.drafts.clear();self.render_drafts()
    def reload_drafts(self):
        scope=self.window.workspace.state.scope
        self.drafts={}
        if scope:
            try:actor=self.window.scope_panel.actor()
            except ValueError:self.render_drafts();return
            with self.window.db()() as s:
                self.drafts={d.key:d for d in DurationDraftService(s).list(scope.project_id,scope.video_id,actor)}
        self.render_drafts()
    def persist_start(self,draft):
        with self.window.db().begin() as s:DurationDraftService(s).start(draft)
        self.drafts[draft.key]=draft;self.render_drafts()
    def invalidate(self):
        self.context=None;self.selection.set_catalog(None);self.editor.set_selection(None)
        self.editor.status.setText("Frame or data changed. Load current frame before saving. Open duration drafts are recoverable, not saved events.")
        self.render_drafts()
    def clear_palette(self):
        for shortcut in self.quick_shortcuts:shortcut.setEnabled(False);shortcut.deleteLater()
        self.quick_shortcuts=[]
        self.palette_rows=()
        while self.quick_layout.count():
            item=self.quick_layout.takeAt(0)
            if item.widget():item.widget().deleteLater()
    def load_palette(self):
        from src.services.batch_annotation_service import EditableEthogramService
        scope=self.window.workspace.state.scope
        self.clear_palette()
        if scope is None:return
        with self.window.db()() as s:self.palette_rows=tuple(r for r in EditableEthogramService(s).rows(scope.project_id) if r.is_active and r.category.operational_profile is None)
        from src.gui.features.shortcuts import command_conflicts
        commands={k.toString(QKeySequence.PortableText) for a in self.window.command_actions for k in a.shortcuts()}
        for row in self.palette_rows:
            keys=tuple(k for k in (row.shortcut,*row.alternate_shortcuts) if k)
            button=QPushButton(row.category.code+(f" [{', '.join(keys)}]" if keys else ""))
            def kind_for(r):
                return EventKind.INSTANTANEOUS if r.event_kind=="point" else EventKind.DURATION if r.event_kind=="state" else self.quick_kind.currentData()
            for key in keys:
                if command_conflicts(key,commands):
                    button.setToolTip(f"Shortcut {key} conflicts with a global command; change in Edit or Ethogram.")
                    continue
                shortcut=QShortcut(QKeySequence(key),self.window.viewer.surface)
                shortcut.setContext(Qt.WidgetWithChildrenShortcut);shortcut.setAutoRepeat(False)
                shortcut.activated.connect(lambda r=row:self.window.guarded(lambda:self.quick(r.category,kind_for(r))))
                self.quick_shortcuts.append(shortcut)
            button.setStyleSheet(f"QPushButton {{ border-left: 6px solid {row.color}; padding: 5px; }}")
            button.clicked.connect(lambda _,r=row:self.window.guarded(lambda:self.quick(r.category,kind_for(r))))
            self.quick_layout.addWidget(button)
    def forget_selection(self):
        self.remembered=None;self.quick_info.setText("Select identity to use quick behaviour buttons")
    def select_explicit(self,token):
        self.remembered=token
        self.quick_info.setText(f"Quick identity: {token.track_id or token.subject_id or token.participant_ids}")
    def fresh_token(self,selection,ctx):
        with self.window.db()() as s:
            cat=AnnotationSelectionService(s).catalog(ctx.annotation_context,video_only=True)
        if selection.context.project_id!=ctx.scope.project_id or selection.context.video_id!=ctx.scope.video_id:
            raise ValueError("Selection belongs to another video")
        token=(cat.select_track(selection.track_id) if selection.track_id is not None else
               cat.select_participants(selection.participant_ids) if selection.participant_ids else cat.select_subject(selection.subject_id))
        if identity(token)!=identity(selection) or token.subjects!=selection.subjects:
            raise ValueError("Identity or subject revision changed; select again")
        return token
    def quick(self,category,kind):
        kind=EventKind(kind)
        if self.remembered is None:raise ValueError("Choose and apply an identity first")
        ctx=self.window.workspace.capture_context();token=self.fresh_token(self.remembered,ctx)
        actor=self.window.scope_panel.actor();time=ctx.annotation_context.timestamp
        proposed=DurationDraft(token,category,time,actor)
        d=self.drafts.get(proposed.key)
        if kind==EventKind.DURATION and d is None:
            self.persist_start(proposed);return
        a,b=d.finish(token,category,time,actor) if kind==EventKind.DURATION else (time,time)
        self.window.viewer.pause()
        reason,ok=QInputDialog.getText(self,"Confirm pending annotation",f"{category.code}: {a:g}–{b:g}s. Observation reason")
        if not ok:return
        self.window.workspace.require_current(ctx)
        with self.window.db().begin() as s:
            ManualEventService(s).save(ManualEventRequest(token,category,kind,a,b,actor,reason))
            if kind==EventKind.DURATION:DurationDraftService(s).consume(d)
        if kind==EventKind.DURATION:del self.drafts[proposed.key]
        self.window.workspace.invalidate_research_snapshot();self.window.research_changed.emit();self.render_drafts()
        self.editor.status.setText("Quick event saved pending review.")
    def stop_all(self):
        # Same actual frame, independently revalidate every draft. All or none.
        ctx=self.window.workspace.capture_context();actor=self.window.scope_panel.actor()
        time=ctx.annotation_context.timestamp;matching=[d for d in self.drafts.values() if d.key[:2]==(ctx.scope.project_id,ctx.scope.video_id)]
        if not matching:raise ValueError("No current-video drafts")
        prepared=[]
        for d in matching:
            token=self.fresh_token(d.selection,ctx);a,b=d.finish(token,d.category,time,actor);prepared.append((token,d.category,a,b))
        self.window.viewer.pause()
        reason,ok=QInputDialog.getText(self,"Stop all",f"Save {len(prepared)} pending durations ending at {time:g}s. Reason")
        if not ok:return
        self.window.workspace.require_current(ctx)
        from src.annotation import BatchDraft
        from src.services.batch_annotation_service import BatchAnnotationService
        requests=tuple(ManualEventRequest(token,cat,EventKind.DURATION,a,b,actor,reason) for token,cat,a,b in prepared)
        with self.window.db().begin() as s:
            BatchAnnotationService(s).save(BatchDraft(ctx.scope.project_id,ctx.scope.video_id,requests))
            for d in matching:DurationDraftService(s).consume(d)
        for d in matching:self.drafts.pop(d.key,None)
        self.window.workspace.invalidate_research_snapshot();self.window.research_changed.emit();self.render_drafts()
    def close_track_drafts(self):
        self.window.viewer.pause()
        scope=self.window.workspace.state.scope
        record=self.window.tracks.selected();track=record.track
        if scope is None or record.end_frame is None or record.capture_revision is None or (track.project_id,track.video_id)!=(scope.project_id,scope.video_id):
            raise ValueError("Select a finished capture in this video")
        if record.end_frame!=record.last_observed_frame:raise ValueError("No visible final box; individually close behaviours at verified frames")
        actor=self.window.scope_panel.actor()
        drafts=[d for d in self.drafts.values() if d.key[:2]==(scope.project_id,scope.video_id) and d.selection.track_id==track.track_id and d.actor==actor]
        if not drafts:raise ValueError("No open durations for this track")
        detail="\n".join(f"{d.category.code}: {d.start:g}–{track.end_time:g}s" for d in drafts)
        reason,ok=QInputDialog.getText(self,"Close at confirmed track boundary",detail+"\nConfirm each behaviour continued until this boundary. Scientific reason:")
        if not ok:return
        if self.window.workspace.state.scope!=scope:raise ValueError("Video changed")
        with self.window.db().begin() as s:
            saved=DurationDraftService(s).close_at_capture_end(scope.project_id,scope.video_id,track.track_id,drafts,
                expected_capture_revision=record.capture_revision,actor=actor,reason=reason,confirmed=True)
        for d in drafts:self.drafts.pop(d.key,None)
        self.window.workspace.invalidate_research_snapshot();self.window.research_changed.emit();self.render_drafts()
        self.editor.status.setText(f"{len(saved)} durations saved pending review at confirmed capture end.")

    def render_drafts(self):
        scope=self.window.workspace.state.scope
        selected=self.open_drafts.currentData()
        self.open_drafts.clear()
        for d in self.drafts.values():
            if scope is not None and d.key[:2]==(scope.project_id,scope.video_id):
                current=scope.timestamp(self.window.workspace.state.frame_index) if self.window.workspace.state.frame_ready else d.start
                self.open_drafts.addItem(f"{d.category.code} · {d.selection.track_id or d.selection.subject_id or d.selection.participant_ids} · start {d.start:g}s · elapsed {max(0,current-d.start):g}s",d.key)
                if d.key==selected:self.open_drafts.setCurrentIndex(self.open_drafts.count()-1)
    def reload(self):
        self.window.viewer.pause();ctx=self.window.workspace.capture_context()
        with self.window.db()() as s:
            service=ManualEventService(s)
            cat=service.selection.catalog(ctx.annotation_context,video_only=True)
            categories=service.categories(ctx.annotation_context);segments=service.segments(ctx.annotation_context)
            events=service.events(ctx.scope.project_id,ctx.scope.video_id)
        self.editor.set_context(ctx.annotation_context,categories,segments)
        self.editor.actor.setText(self.window.scope_panel.reviewer.text())
        self.selection.set_catalog(cat);self.context=ctx
        remembered=self.remembered
        if remembered is not None:
            try:
                fresh=(cat.select_track(remembered.track_id) if remembered.track_id is not None else cat.select_participants(remembered.participant_ids) if remembered.participant_ids else cat.select_subject(remembered.subject_id))
                if identity(fresh)!=identity(remembered) or fresh.subjects!=remembered.subjects or (fresh.track and fresh.track!=remembered.track):
                    raise ValueError("Identity changed")
                self.selection.restore_explicit(fresh)
            except ValueError:
                self.editor.status.setText("Previous selection unavailable or changed. Select again.")
        self.events.clear()
        for e in events:self.events.addItem(f"Event #{e.event_id} · {e.after['start_time']:g}–{e.after['end_time']:g}s",e)
        self.reload_drafts();self.load_palette()
    def select(self,token):
        if token is not None:
            self.window.workspace.require_current(self.context)
            self.select_explicit(token)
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
        self.persist_start(draft)
        self.editor.status.setText("Duration started (recoverable draft). You can start other behaviours independently.")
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
        if key in self.drafts:
            d=self.drafts[key]
            if d.actor!=self.window.scope_panel.actor():raise ValueError("Researcher changed")
            if QMessageBox.question(self,"Discard persisted draft","Discard this unsaved duration? No event will be recorded.")!=QMessageBox.Yes:return
            with self.window.db().begin() as s:DurationDraftService(s).consume(d)
            del self.drafts[key];self.render_drafts()
    def edit(self):
        self.window.workspace.require_current(self.context);entry=self.events.currentData()
        if entry is None:raise ValueError("Choose event")
        self.editor.load_event(entry);self.selection.clear_selection()
    def stage_interval(self):
        """Explicit two-way handoff for an existing event, time-only."""
        target=self.editor.target
        if target is None:raise ValueError("Load a saved event first")
        timeline=self.window.timeline
        if timeline.panel.snapshot is None:timeline.reload()
        e=timeline.panel.snapshot.event(target.event_id)
        if e.target!=target:raise ValueError("Event changed; reload")
        start=float(self.editor.start.text())
        end=start if e.kind is EventKind.INSTANTANEOUS else float(self.editor.end.text())
        timeline.panel.stage_interval(target,start,end)
        self.window.docks["Timeline"].show()
        self.editor.status.setText("Interval staged without a database write. Apply from timeline. Other form fields are not staged.")

    def save(self,request):
        try:
            self.window.workspace.require_current(self.context)
            if request.target is not None and hasattr(self.window,"timeline"):
                timeline_panel=self.window.timeline.panel
                timeline_panel._stage_field();ledger=timeline_panel.drafts
                if request.target.event_id in ledger.items:
                    raise ValueError("Apply or discard this event's timeline draft before saving the full form.")
            if request.actor.strip()!=self.window.scope_panel.actor() or request.selection!=self.editor.selection:raise ValueError("Researcher or selection changed")
            key=(request.selection.context.project_id,request.selection.context.video_id,identity(request.selection),request.category.category_id)
            draft=self.drafts.get(key) if request.target is None and request.kind==EventKind.DURATION else None
            if draft is not None and draft.start!=request.start_time:draft=None
            if draft is not None:draft.finish(request.selection,request.category,request.end_time,request.actor)
            with self.window.db().begin() as s:
                entry=ManualEventService(s).save(request)
                if draft is not None:DurationDraftService(s).consume(draft)
            if draft is not None:self.drafts.pop(key,None)
            self.editor.saved(entry);self.window.workspace.invalidate_research_snapshot();self.window.research_changed.emit();self.reload()
            self.editor.status.setText(f"Saved pending event {entry.event_id} (revision {entry.revision})")
        except Exception as exc:
            from src.services.exceptions import InvalidAnnotationError
            detail=str(exc) if isinstance(exc,(InvalidAnnotationError,ValueError)) else type(exc).__name__
            scope=self.window.workspace.state.scope
            if scope is not None and isinstance(exc,InvalidAnnotationError):
                detail+=f" · Attempted frames ≈ {round(request.start_time*scope.fps)}–{round(request.end_time*scope.fps)}"
            self.editor.save_failed(f"Not saved: {detail}")

def install(window):
    window.annotations=AnnotationPanel(window)
    scroll=QScrollArea();scroll.setWidgetResizable(True);scroll.setWidget(window.annotations)
    window.add_panel("Annotation","Behaviour annotation",scroll)
    window.add_action(window.research_menu,"Load annotation at displayed frame",window.annotations.reload)
