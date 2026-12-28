"""One timeline for the registered video, with audited time-only corrections."""
from PySide6.QtCore import Qt,QTimer
from sqlalchemy import select
from src.database.models import Track,ResearchBoundingBox
from src.analysis.coverage_samples import sample_ranges
from src.annotation.timeline_batch import preview_batch
from src.annotation.timeline import TimelineOperation
import json
from src.gui.timeline_editor import TimelineEditorPanel,NewLane
from PySide6.QtWidgets import QInputDialog,QMenu,QMessageBox
from src.services.manual_review_service import ReviewDecision
from src.annotation import SelectionContext,EventKind,ManualEventRequest
from src.services.manual_event_service import ManualEventService
from src.services.batch_annotation_service import EditableEthogramService
from src.services.timeline_service import TimelineService

class TimelineBinding:
    def __init__(self,window):
        self.window=window;self.panel=TimelineEditorPanel();self.panel.group_behaviours.setChecked(True)
        self._pending=None;self._timer=QTimer(self.panel);self._timer.setSingleShot(True)
        self._timer.setInterval(35);self._timer.timeout.connect(self.flush_seek)
        self.panel.live_seek_requested.connect(self.queue_seek)
        self.panel.final_seek_requested.connect(self.finish_seek)
        self.panel.reload_requested.connect(lambda:window.guarded(self.reload))
        self.panel.seek_requested.connect(lambda t:window.guarded(lambda:self.seek(t)))
        self.panel.save_requested.connect(self.save)
        self.panel.add_lane_requested.connect(lambda:window.guarded(self.add_lane))
        self.panel.create_requested.connect(self.create)
        self.panel.canvas.event_menu_requested.connect(self.event_menu)
        self.panel.canvas.observed_frame_requested.connect(lambda tid,frame:window.guarded(lambda:self.open_observed_frame(tid,frame)))
        self.panel.canvas.event_edit_requested.connect(lambda e:window.guarded(lambda:self.open_editor(e)))
        self._layout_scope=None;self.panel.layout_changed.connect(self.save_layout)
        self.sync_time_display()
        self.panel.creation_lanes_changed.connect(self.save_creation_lanes)
        self.panel.drafts_changed.connect(window.overlays.refresh)
        window.scope_changed.connect(self.scope_reload)
        window.research_changed.connect(self.refresh_if_open)
        window.frame_changed.connect(self.playhead)
    def sync_time_display(self):
        try:precision=int(self.window.settings.value("time_precision",3))
        except (ValueError,TypeError):precision=3
        self.panel.canvas.time_precision=precision if 0<=precision<=6 else 3
        self.panel.canvas.time_clock=str(self.window.settings.value("time_format","seconds"))=="clock"
        self.panel.canvas.update()
    def clear(self):
        self._timer.stop();self._pending=None;self.panel.set_coverage({},None);self.panel.set_snapshot(None);self._layout_scope=None;self.panel.lane_preferences=()
    def scope_reload(self):
        self.clear()
        if self.window.workspace.state.scope is not None:self.window.guarded(self.reload)
    def refresh_if_open(self):
        if self.window.workspace.state.scope is not None and self.panel.snapshot is not None:
            self.window.guarded(self.reload)
        else:self.clear()
    def queue_seek(self,time):
        self.window.viewer.pause();self._pending=time
        if not self._timer.isActive():self._timer.start()
    def flush_seek(self):
        time=self._pending;self._pending=None
        if time is not None:self.window.guarded(lambda:self.seek(time))
    def finish_seek(self,time):
        self._timer.stop();self._pending=None;self.window.guarded(lambda:self.seek(time))
    def reload(self):
        scope=self.window.workspace.state.scope
        if scope is None:self.clear();return
        self._timer.stop();self._pending=None
        with self.window.db()() as s:
            snap=TimelineService(s).snapshot(scope.project_id,scope.video_id)
            tracks=tuple(s.scalars(select(Track).where(Track.video_id==scope.video_id,Track.is_active.is_(True))))
            bounds={t.id:(t.start_time,t.end_time) for t in tracks};subjects={t.id:t.subject_id for t in tracks};observed={}
            for tid,frame in s.execute(select(ResearchBoundingBox.track_id,ResearchBoundingBox.frame_number).join(Track).where(Track.video_id==scope.video_id,Track.is_active.is_(True),ResearchBoundingBox.is_active.is_(True))):
                observed.setdefault(tid,[]).append(frame)
        self.panel.set_coverage(bounds,scope.fps,{k:sample_ranges(v) for k,v in observed.items()},subjects)
        self.panel.set_snapshot(snap,preserve_view=True);self.load_layout(scope);self.restore_creation_lanes(scope);self.panel.actor.setText(self.window.scope_panel.reviewer.text());self.playhead()
    def save_layout(self,prefs):
        scope=self.window.workspace.state.scope
        if scope:self.window.settings.setValue(f"timeline_layout/{scope.project_id}/{scope.video_id}",json.dumps(prefs))
    def load_layout(self,scope):
        key=scope.project_id,scope.video_id
        if key==self._layout_scope:return
        try:self.panel.set_lane_preferences(json.loads(str(self.window.settings.value(f"timeline_layout/{key[0]}/{key[1]}","[]"))))
        except (ValueError,TypeError):self.panel.set_lane_preferences([])
        self._layout_scope=key
    def _creation_key(self,scope):
        return f"timeline_creation_lanes/{scope.project_id}/{scope.video_id}"
    def save_creation_lanes(self,lanes):
        from src.annotation.creation_lanes import LaneSpec,encode_lanes
        scope=self.window.workspace.state.scope
        if not scope:return
        specs=[LaneSpec(x.track_id,x.subject_id,x.assigned_subject_id,x.category.category_id,x.category.definition_version,x.kind.value) for x in lanes]
        self.window.settings.setValue(self._creation_key(scope),json.dumps(encode_lanes(specs)))
    def restore_creation_lanes(self,scope):
        from src.annotation.creation_lanes import decode_lanes
        try:specs=decode_lanes(json.loads(str(self.window.settings.value(self._creation_key(scope),"[]"))))
        except (ValueError,TypeError):
            self.panel.lanes=[];self.panel._render();self.panel.info.setText("Invalid saved creation lane layout; add lanes again.");return
        restored=[];omitted=0
        if not specs:
            self.panel.lanes=[];self.panel._render();return
        with self.window.db()() as s:
            service=ManualEventService(s)
            rows={r.category.category_id:r for r in EditableEthogramService(s).rows(scope.project_id) if r.is_active and r.category.operational_profile is None}
            for spec in specs:
                row=rows.get(spec.category_id);kind=EventKind(spec.kind)
                if row is None or row.category.definition_version!=spec.definition_version or (row.event_kind=="point" and kind!=EventKind.INSTANTANEOUS) or (row.event_kind=="state" and kind!=EventKind.DURATION):
                    omitted+=1;continue
                try:
                    if spec.track_id is not None:
                        track=s.scalar(select(Track).where(Track.id==spec.track_id,Track.video_id==scope.video_id,Track.is_active.is_(True)))
                        if track is None or track.subject_id!=spec.assigned_subject_id:raise ValueError("Track changed")
                        token=service.selection.catalog(SelectionContext(scope.project_id,scope.video_id,track.start_time),video_only=True).select_track(spec.track_id)
                        rev=token.track.revision;bounds=(track.start_time,track.end_time);identity=f"T{track.id}"
                    else:
                        token=service.selection.catalog(SelectionContext(scope.project_id,scope.video_id,0),video_only=True).select_subject(spec.subject_id)
                        rev=token.subjects[0].revision;bounds=(0,scope.timestamp(scope.frame_count-1));identity=f"S{spec.subject_id}"
                except ValueError:
                    omitted+=1;continue
                restored.append(NewLane((spec.track_id,spec.subject_id,row.category.category_id,kind),f"{identity} · {row.category.code}",row.color,kind,bounds,row.category,spec.track_id,spec.subject_id,rev,spec.assigned_subject_id))
        self.panel.lanes=restored;self.panel._render()
        if omitted:self.panel.info.setText(f"{omitted} creation lanes unavailable or changed. Re-add them explicitly; no events changed.")

    def playhead(self):
        state=self.window.workspace.state
        if state.frame_ready:self.panel.set_playhead(state.scope.timestamp(state.frame_index))
    def seek(self,time):
        scope=self.window.workspace.state.scope
        if scope is None:raise ValueError("No current video")
        self.window.viewer.pause();self.window.viewer.seek(max(0,min(scope.frame_count-1,round(time*scope.fps))))
    def open_observed_frame(self,tid,frame):
        self.window.viewer.pause();self.window.viewer.seek(frame);self.window.tracks.pick(tid)
        dock=self.window.docks["Keyframes"];dock.show();dock.raise_()
        self.window.keyframes.load()
    def target_frame(self):
        from src.annotation.time_display import frame_time
        scope=self.window.workspace.state.scope
        if scope is None or self.panel.selected is None:raise ValueError("Choose timeline event")
        e=self.panel.drafts.effective(self.panel.selected)
        default=round((e.end if self.panel.operation.currentData()==TimelineOperation.RESIZE_END.value else e.start)*scope.fps)
        frame,ok=QInputDialog.getInt(self.panel,"Target frame","Frame index (zero based)",max(0,min(default,scope.frame_count-1)),0,scope.frame_count-1)
        if ok:
            time=frame_time(frame,scope.fps,scope.frame_count)
            self.panel.timestamp.setText(repr(time));self.seek(time)
    def fit_video(self):
        if self.panel.snapshot is None:raise ValueError("Open timeline")
        self.panel.fixed_view=None;self.panel.zoom.setValue(1);self.panel.pan.setValue(0);self.panel._render()

    def fit_track(self):
        t=self.window.tracks.selected().track;self.panel.fit_range(t.start_time,t.end_time)
    def loop_event(self,e=None):
        e=e or self.panel.selected
        if e is None or e.start==e.end:raise ValueError("Choose duration event")
        scope=self.window.workspace.state.scope
        self.window.viewer.loop_range=(max(0,round(e.start*scope.fps)),min(scope.frame_count-1,round(e.end*scope.fps)))
        self.window.viewer.loop=True;self.seek(e.start);self.window.viewer.play()
    def open_editor(self,e):
        if e.target.event_id in self.panel.canvas.locked_ids:raise ValueError("Lane locked")
        self.panel._stage_field()
        source=self.panel.snapshot.event(e.target.event_id)
        e=self.panel.drafts.effective(source)
        self.seek(e.start)
        panel=self.window.annotations;panel.reload()
        idx=next((i for i in range(panel.events.count()) if panel.events.itemData(i).event_id==e.target.event_id),-1)
        if idx<0:raise ValueError("Event changed; reload")
        panel.events.setCurrentIndex(idx);panel.edit()
        if e.target.event_id in self.panel.drafts.items:
            panel.editor.start.setText(str(e.start));panel.editor.end.setText(str(e.end))
            panel.editor.status.setText("Unsaved timeline interval loaded. Use Stage interval in timeline to keep editing without saving; reselect identity before saving the full form.")
        self.window.docks["Annotation"].show();self.window.docks["Annotation"].raise_()
    def event_menu(self,e,pos):
        menu=QMenu(self.panel)
        commands=[("Edit in annotation form",lambda:self.open_editor(e)),("Fit event",lambda:self.panel.fit_range(e.start,e.end)),
            ("Loop event",lambda:self.loop_event(e)),("Split duration at playhead…",lambda:self.split_event(e)),("Merge compatible pending durations…",lambda:self.merge_events(e))]
        if e.status.value=="pending":
            commands.extend((("Approve reviewed event",lambda:self.window.review.decide_target(e.target,ReviewDecision.APPROVE)),
                             ("Reject reviewed event",lambda:self.window.review.decide_target(e.target,ReviewDecision.REJECT))))
        if e.status.value in ("approved","rejected"):
            commands.append(("Reopen reviewed event (pending)",lambda:self.window.review.decide_target(e.target,ReviewDecision.REOPEN)))
        commands.append(("Revision history",lambda:self.event_history(e)))
        commands.append(("Compare revisions",lambda:self.compare(e)))
        for title,fn in commands:
            action=menu.addAction(title);action.triggered.connect(lambda _,f=fn:self.window.guarded(f))
        menu.exec(pos)
    def split_event(self,e=None):
        self.panel._stage_field()
        if self.panel.drafts.items:raise ValueError("Apply or discard timeline drafts before this persisted operation")
        e=e or self.panel.selected
        if e is None or e.target.event_id in self.panel.canvas.locked_ids:raise ValueError("Choose an unlocked duration event")
        ctx=self.window.workspace.capture_context()
        from src.annotation.event_partition import split_interval
        at=ctx.annotation_context.timestamp
        left,right=split_interval(e,at)
        self.window.viewer.pause()
        reason,ok=QInputDialog.getText(self.panel,"Split duration",f"#{e.target.event_id}: {left[0]:g}–{left[1]:g}s and {right[0]:g}–{right[1]:g}s. Both pending; enter evidence/reason.")
        if not ok:return
        if QMessageBox.question(self.panel,"Confirm partition","Keep the source ID for the first interval and create one linked pending event for the second?")!=QMessageBox.Yes:return
        self.window.workspace.require_current(ctx)
        with self.window.db().begin() as s:
            TimelineService(s).split(e.target,at,actor=self.window.scope_panel.actor(),reason=reason,confirmed=True)
        self.window.workspace.invalidate_research_snapshot();self.window.research_changed.emit();self.reload()

    def merge_events(self,e=None):
        self.panel._stage_field()
        if self.panel.drafts.items:raise ValueError("Apply or discard timeline drafts before this persisted operation")
        from src.annotation.event_partition import merge_interval
        e=e or self.panel.selected
        if e is None or e.target.event_id in self.panel.canvas.locked_ids:raise ValueError("Choose an unlocked pending duration")
        visible={x.target.event_id:x for row in self.panel._rows() if not row.locked and not row.collapsed for x in row.events}
        options=[]
        for other in visible.values():
            if other.target.event_id in self.panel.canvas.locked_ids:continue
            try:
                span=merge_interval(e,other)
                if span!=(e.start,e.end):options.append((other,span))
            except ValueError:continue
        if not options:raise ValueError("No compatible visible event expands this duration without a gap")
        labels=[f"#{x.target.event_id} · {x.start:g}–{x.end:g}s → {a:g}–{b:g}s" for x,(a,b) in options]
        label,ok=QInputDialog.getItem(self.panel,"Merge durations","Second pending event (it will be marked rejected/superseded)",labels,editable=False)
        if not ok:return
        other,span=options[labels.index(label)]
        scope=self.window.workspace.state.scope
        self.window.viewer.pause()
        reason,ok=QInputDialog.getText(self.panel,"Confirm merge",f"Keep #{e.target.event_id}; retain #{other.target.event_id} as rejected with history; resulting {span[0]:g}–{span[1]:g}s. Evidence/reason")
        if not ok:return
        if self.window.workspace.state.scope!=scope:raise ValueError("Scope changed")
        with self.window.db().begin() as s:TimelineService(s).merge(e.target,other.target,actor=self.window.scope_panel.actor(),reason=reason,confirmed=True)
        self.window.workspace.invalidate_research_snapshot();self.window.research_changed.emit();self.reload()

    def event_history(self,e):
        self.window.review.reload()
        panel=self.window.review.panel;panel.status.setCurrentText("all")
        idx=next((i for i in range(1,panel.picker.count()) if panel.picker.itemData(i).target.event_id==e.target.event_id),-1)
        if idx<0:raise ValueError("Event filtered out or unavailable")
        panel.picker.setCurrentIndex(idx);self.window.docks["History"].show();self.window.docks["History"].raise_()

    def compare(self,e=None):
        e=e or self.panel.selected
        if e is None:raise ValueError("Select event")
        from src.services.manual_history_service import ManualHistoryService
        from src.gui.revision_compare import RevisionComparison
        with self.window.db()() as s:rows=ManualHistoryService(s).history(e.target)
        if len(rows)<2:raise ValueError("At least two revisions required")
        RevisionComparison(rows,self.panel.snapshot.duration,self.seek,self.panel).exec()
    def batch_edit(self):
        self.panel._stage_field()
        if self.panel.drafts.items:raise ValueError("Apply or discard timeline drafts before this persisted operation")
        from PySide6.QtWidgets import QDialog,QVBoxLayout,QListWidget,QListWidgetItem,QDialogButtonBox,QComboBox,QLabel,QLineEdit,QPushButton,QPlainTextEdit
        scope=self.window.workspace.state.scope;snap=self.panel.snapshot
        if scope is None or snap is None:raise ValueError("Open timeline")
        events={e.target.event_id:e for r in self.panel._rows() if not r.locked and not r.collapsed for e in r.events if e.target.event_id not in self.panel.canvas.locked_ids}
        if not events:raise ValueError("No visible editable events")
        d=QDialog(self.panel);d.setWindowTitle("Batch timeline correction");d.resize(720,550);layout=QVBoxLayout(d)
        items=QListWidget();layout.addWidget(items)
        for e in sorted(events.values(),key=lambda e:(e.start,e.target.event_id)):
            i=QListWidgetItem(f"#{e.target.event_id} · {e.code} · {e.start:g}–{e.end:g}s");i.setData(Qt.UserRole,e.target.event_id);i.setFlags(i.flags()|Qt.ItemIsUserCheckable);i.setCheckState(Qt.Unchecked);items.addItem(i)
        op=QComboBox()
        for o in TimelineOperation:op.addItem(o.value,o.value)
        layout.addWidget(op);delta=QLineEdit("0");layout.addWidget(QLabel("Signed seconds offset"));layout.addWidget(delta);reason=QLineEdit();reason.setPlaceholderText("Evidence / reason");layout.addWidget(reason)
        report=QPlainTextEdit();report.setReadOnly(True);layout.addWidget(report);selected=[]
        def plan():
            ids=[items.item(i).data(Qt.UserRole) for i in range(items.count()) if items.item(i).checkState()==Qt.Checked]
            return preview_batch(snap,ids,TimelineOperation(op.currentData()),float(delta.text()),self.panel.canvas.coverage,actor=self.window.scope_panel.actor(),reason=reason.text(),fps=scope.fps)
        def preview():
            selected.clear()
            try:
                selected.extend(plan());report.setPlainText("\n".join(f"#{x.edit.target.event_id}: {x.old} → {x.new}s" for x in selected))
            except ValueError as exc:report.setPlainText(str(exc))
        b=QPushButton("Preview batch");layout.addWidget(b);b.clicked.connect(preview)
        buttons=QDialogButtonBox(QDialogButtonBox.Ok|QDialogButtonBox.Cancel);layout.addWidget(buttons);buttons.rejected.connect(d.reject)
        def confirm():
            try:
                if tuple(selected)!=plan():raise ValueError("Preview the current selection first")
                if QMessageBox.question(d,"Confirm batch",f"Commit {len(selected)} pending corrections atomically?")!=QMessageBox.Yes:return
            except ValueError as exc:report.setPlainText(str(exc));return
            d.accept()
        buttons.accepted.connect(confirm)
        if not d.exec():return
        if self.window.workspace.state.scope!=scope:raise ValueError("Scope changed")
        self.window.viewer.pause()
        with self.window.db().begin() as s:TimelineService(s).apply_many(tuple(x.edit for x in selected))
        self.window.workspace.invalidate_research_snapshot();self.window.research_changed.emit();self.reload()

    def add_lane(self):
        scope=self.window.workspace.state.scope
        if scope is None:raise ValueError("Open video")
        if self.panel.snapshot is None:self.reload()
        mode,ok=QInputDialog.getItem(self.panel,"Lane identity","Use selected:",["Track","Subject"],editable=False)
        if not ok:return
        if mode=="Track":
            track=self.window.tracks.selected().track
            tid,sid,rev=track.track_id,None,track.revision;assigned=track.subject_id
            bounds=(track.start_time,track.end_time);identity=f"T{tid}"
        else:
            subject=self.window.subjects.selected()
            tid,sid,rev=None,subject.subject_id,subject.revision;assigned=None
            bounds=(0,scope.timestamp(scope.frame_count-1));identity=f"S{sid}"
        with self.window.db()() as s:
            rows=[r for r in EditableEthogramService(s).rows(scope.project_id) if r.is_active and r.category.operational_profile is None]
        if not rows:raise ValueError("Create a non-operational behaviour definition first")
        labels=[f"{r.category.code} — {r.category.name}" for r in rows]
        label,ok=QInputDialog.getItem(self.panel,"Behaviour lane","Definition",labels,editable=False)
        if not ok:return
        row=rows[labels.index(label)]
        label,ok=QInputDialog.getItem(self.panel,"Event type","Kind",(["Point"] if row.event_kind=="point" else ["Duration"] if row.event_kind=="state" else ["Duration","Point"]),editable=False)
        if not ok:return
        kind=EventKind.DURATION if label=="Duration" else EventKind.INSTANTANEOUS
        if len(self.panel.lanes)>=500 and not any(l.key==(tid,sid,row.category.category_id,kind) for l in self.panel.lanes):raise ValueError("Maximum 500 creation lanes")
        lane=NewLane((tid,sid,row.category.category_id,kind),f"{identity} · {row.category.code}",row.color,kind,bounds,row.category,tid,sid,rev,assigned)
        self.panel.add_creation_lane(lane)

    def handoff_new_draft(self):
        """One-way transfer of an unsaved drawn interval to the full event form."""
        pending=self.panel.new_pending
        if not pending:raise ValueError("Draw a valid interval in a creation lane first")
        lane,a,b=pending;scope=self.window.workspace.state.scope
        if scope is None:raise ValueError("Open video")
        if QMessageBox.question(self.panel,"Transfer unsaved interval","Replace the current full form with this unsaved timeline draft? No event will be written until Save in the form.")!=QMessageBox.Yes:return
        self.seek(a)
        panel=self.window.annotations;panel.reload()
        ctx=panel.context
        if ctx.scope!=scope:raise ValueError("Video changed")
        cat=panel.selection.catalog
        token=cat.select_track(lane.track_id) if lane.track_id is not None else cat.select_subject(lane.subject_id)
        revision=token.track.revision if token.track else token.subjects[0].revision
        if revision!=lane.identity_revision or (token.track is not None and token.subject_id!=lane.assigned_subject_id):
            raise ValueError("Identity changed; add lane again")
        index=panel.editor.category.findData(lane.category)
        if index<1:raise ValueError("Definition changed; add lane again")
        panel.selection.restore_explicit(token)
        panel.editor.category.setCurrentIndex(index);panel.editor.kind.setCurrentIndex(panel.editor.kind.findData(lane.kind.value))
        panel.editor.start.setText(repr(a));panel.editor.end.setText(repr(b));panel.editor.reason.setText(self.panel.reason.text())
        panel.editor.status.setText("Transferred unsaved interval. Add notes/evidence and Save pending event. Timeline draft cleared.")
        self.panel.new_pending=None;self.panel.canvas.new_draft=None;self.panel.create.setEnabled(False);self.panel.canvas.update()
        self.window.docks["Annotation"].show();self.window.docks["Annotation"].raise_()

    def create(self,lane,a,b,actor,reason):
        try:
            scope=self.window.workspace.state.scope
            if scope is None or actor.strip()!=self.window.scope_panel.actor():raise ValueError("Scope or actor changed")
            self.window.viewer.pause()
            with self.window.db().begin() as s:
                service=ManualEventService(s)
                catalog=service.selection.catalog(SelectionContext(scope.project_id,scope.video_id,a),video_only=True)
                token=catalog.select_track(lane.track_id) if lane.track_id else catalog.select_subject(lane.subject_id)
                revision=token.track.revision if token.track else token.subjects[0].revision
                if revision!=lane.identity_revision or (token.track is not None and token.subject_id!=lane.assigned_subject_id):raise ValueError("Identity changed; add lane again")
                service.save(ManualEventRequest(token,lane.category,lane.kind,a,b,actor,reason))
            self.window.workspace.invalidate_research_snapshot();self.window.research_changed.emit()
            self.reload();self.panel.preview.setText("New pending event saved.")
        except Exception as exc:
            from src.services.exceptions import InvalidAnnotationError
            from src.annotation.domain import BehaviourDomainError
            detail=str(exc) if isinstance(exc,(InvalidAnnotationError,BehaviourDomainError)) else type(exc).__name__
            self.panel.save_failed(f"Not saved: {detail}; attempted {a:g}–{b:g}s; lane span {lane.bounds[0]:g}–{lane.bounds[1]:g}s. Reload lane if identity changed.")
    def save(self,request):
        try:
            scope=self.window.workspace.state.scope
            requests=tuple(request) if isinstance(request,tuple) else (request,)
            if not requests:raise ValueError("No timeline edits")
            t=requests[0].target
            if scope is None or any((r.target.project_id,r.target.video_id)!=(scope.project_id,scope.video_id)
                or r.actor.strip()!=self.window.scope_panel.actor() for r in requests):raise ValueError("Scope or actor changed")
            self.window.viewer.pause()
            with self.window.db().begin() as s:
                service=TimelineService(s)
                if len(requests)==1:service.apply(requests[0])
                else:service.apply_many(requests)
                snap=service.snapshot(t.project_id,t.video_id)
            self.panel.saved(snap,preserve_view=True)
            self.window.workspace.invalidate_research_snapshot();self.window.research_changed.emit()
            self.playhead();self.panel.preview.setText(f"Saved {len(requests)} pending correction(s).")
        except Exception as exc:
            from src.services.exceptions import InvalidAnnotationError
            from src.annotation.domain import BehaviourDomainError
            detail=str(exc) if isinstance(exc,(InvalidAnnotationError,BehaviourDomainError,ValueError)) else type(exc).__name__
            self.panel.save_failed(f"Not saved: {detail}")

def install(window):
    binding=TimelineBinding(window);window.timeline=binding
    window.add_panel("Timeline","Behaviour timeline",binding.panel,Qt.BottomDockWidgetArea)
    window.add_action(window.research_menu,"Reload timeline",binding.reload)
    window.add_action(window.edit_menu,"Apply all timeline drafts",binding.panel._save_all)
    window.add_action(window.edit_menu,"Undo timeline draft",lambda:binding.panel._undo_redo(False))
    window.add_action(window.edit_menu,"Redo timeline draft",lambda:binding.panel._undo_redo(True))
    window.add_action(window.edit_menu,"Discard all timeline drafts",binding.panel._discard_all)
    window.add_action(window.research_menu,"Fit selected track in timeline",binding.fit_track)
    window.add_action(window.research_menu,"Fit entire video in timeline",binding.fit_video)
    window.add_action(window.research_menu,"Set timeline target by frame",binding.target_frame)
    window.add_action(window.research_menu,"Transfer timeline draft to annotation form",binding.handoff_new_draft)
    window.add_action(window.research_menu,"Loop selected timeline event",binding.loop_event)
    window.add_action(window.research_menu,"Extend selected track at observed playhead box",window.tracks.extend)
    window.add_action(window.research_menu,"Batch edit visible timeline events",binding.batch_edit)
    window.add_action(window.research_menu,"Compare selected event revisions",binding.compare)
    window.add_action(window.research_menu,"Split selected duration at playhead",binding.split_event)
    window.add_action(window.research_menu,"Merge compatible pending durations",binding.merge_events)
    # Tabify panels by workflow, rather than consuming the entire video surface.
    for area in (Qt.LeftDockWidgetArea,Qt.RightDockWidgetArea):
        docks=[dock for dock in window.docks.values() if window.dockWidgetArea(dock)==area]
        for dock in docks[1:]:window.tabifyDockWidget(docks[0],dock)
        if docks:docks[0].raise_()
    # MainWindow applies initial sizes once after showing; subsequent resizing is user-owned.
