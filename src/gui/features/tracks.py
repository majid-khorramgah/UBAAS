from src.gui.compact_controls import CompactControls
from PySide6.QtCore import Qt,QSignalBlocker,Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QScrollArea,QWidget,QVBoxLayout,QHBoxLayout,QListWidget,QListWidgetItem,QPushButton,QInputDialog,QMessageBox,QColorDialog,QCheckBox
from src.services.desktop_track_capture import TrackCaptureService
from src.services.annotation_selection_service import AnnotationSelectionService
from src.services.subject_service import SubjectService
from src.services.subject_video_service import SubjectVideoService
from src.services.track_service import TrackService
from src.gui.features.track_colors import track_color,set_track_color,swatch
from sqlalchemy import select
from src.database.models import ResearchBoundingBox

class TrackList(QListWidget):
    swatch_clicked=Signal()
    def mousePressEvent(self,event):
        item=self.itemAt(event.position().toPoint())
        if item and event.button()==Qt.LeftButton and event.position().x()-self.visualItemRect(item).left()<26:
            self.setCurrentItem(item);self.swatch_clicked.emit();event.accept();return
        super().mousePressEvent(event)


class TrackPanel(QWidget):
    def __init__(self,window):
        super().__init__();self.window=window;self.records={}
        layout=QVBoxLayout(self);self.with_point=QCheckBox("Save centre with new box");layout.addWidget(self.with_point)
        self.archived=QCheckBox("Include archived tracks");layout.addWidget(self.archived)
        self.shared_color=QCheckBox("Share colour for tracks of same subject")
        self.shared_color.setChecked(str(window.settings.value("share_subject_colors","false")).lower() in ("true","1"))
        layout.addWidget(self.shared_color);self.shared_color.toggled.connect(lambda _:window.guarded(self.change_color_scope))
        self.archived.toggled.connect(lambda _:window.guarded(self.reload))
        self.items=TrackList();layout.addWidget(self.items)
        self.items.swatch_clicked.connect(lambda:window.guarded(self.color))
        self.items.currentItemChanged.connect(self.selection_changed)
        for commands in ((("Refresh",self.reload),("Select",self.select),("Start Track",self.start)),
                         (("Save keyframe",self.keyframe),("End Track",self.finish)),
                         (("Start ◀",lambda:self.jump("start")),("End ▶",lambda:self.jump("end")),("Loop range",self.loop)),
                         (("Previous box",lambda:self.neighbor(-1)),("Next box",lambda:self.neighbor(1))),
                         (("Colour",self.color),("Reset colour",self.reset_color),("Rename",self.rename),("Track details",self.details)),
                         (("Assign identity",self.assign),("Archive/Restore",self.archive)),(("Reopen ended track",self.reopen),("Split track",self.split),("Merge tracks",self.merge)),(("Extend with observed box",self.extend),("Correct end classification",self.correct_end))):
            row=CompactControls();layout.addLayout(row)
            for title,handler in commands:
                button=QPushButton(title);row.addWidget(button)
                button.clicked.connect(lambda _,f=handler:window.guarded(f))
        window.scope_changed.connect(self.scope_reload)
        self.items.itemDoubleClicked.connect(lambda _:window.guarded(lambda:self.jump("start")))
        window.viewer.surface.track_picked.connect(lambda tid:window.guarded(lambda:self.pick(tid)))
    def service(self):return TrackCaptureService(self.window.db())
    def context(self):return self.window.workspace.capture_context()
    def clear(self):self.records={};self.items.clear()
    def scope_reload(self):
        self.window.viewer.surface.active_track=None
        self.window.viewer.surface.set_draft_color(QColor("#42d9c8"))
        self.clear()
        if self.window.workspace.state.scope is not None:self.window.guarded(self.reload)
    def reload(self):
        scope=self.window.workspace.state.scope
        chosen=self.items.currentItem().data(Qt.UserRole) if self.items.currentItem() else None
        with QSignalBlocker(self.items):
            self.clear()
            if scope is None:return
            records=self.service().list(scope,include_archived=self.archived.isChecked())
        for r in records:
            self.records[r.track.track_id]=r
            state="Open" if r.open else r.end_reason or "existing"
            item=QListWidgetItem(f"{r.track.track_code} [{state}]  {r.track.start_time:.2f}–{r.track.end_time:.2f}s")
            item.setData(Qt.UserRole,r.track.track_id);item.setIcon(swatch(track_color(self.window,r.track.track_id)));self.items.addItem(item)
            if not r.track.is_active:item.setText(item.text()+" [Archived]")
            if chosen==r.track.track_id:self.items.setCurrentItem(item)
    def selected(self):
        item=self.items.currentItem()
        if not item:raise ValueError("Choose a track")
        return self.records[item.data(Qt.UserRole)]
    def selection_changed(self,*_):
        if self.items.currentItem():
            tid=self.items.currentItem().data(Qt.UserRole)
            canvas=self.window.viewer.surface
            # A draft belongs to the previous selection; never reattribute it.
            if hasattr(self.window,"keyframes") and self.window.keyframes.proposal is not None and self.window.keyframes.proposal.track_id!=tid:
                self.window.keyframes.reject()
            if getattr(canvas,"active_track",None)!=tid:
                canvas.clear_draft();canvas.active_track=tid
            canvas.set_draft_color(track_color(self.window,tid))
    def pick(self,tid):
        self.reload()
        for i in range(self.items.count()):
            if self.items.item(i).data(Qt.UserRole)==tid:
                self.items.setCurrentRow(i);self.select();return
        raise ValueError("Track unavailable")
    def change_color_scope(self):
        self.window.settings.setValue("share_subject_colors",self.shared_color.isChecked())
        self.reload();self.window.overlays.refresh();self.selection_changed()
    def color(self):
        r=self.selected();c=QColorDialog.getColor(track_color(self.window,r.track.track_id),self,"Track colour")
        if c.isValid():
            set_track_color(self.window,r.track.track_id,c);self.reload();self.window.overlays.refresh();self.selection_changed()
    def reset_color(self):
        r=self.selected();set_track_color(self.window,r.track.track_id,None);self.reload();self.window.overlays.refresh();self.selection_changed()
    def jump(self,edge):
        r=self.selected();scope=self.context().scope
        frame=(r.first_frame if edge=="start" else r.end_frame if r.end_frame is not None else r.last_observed_frame)
        if frame is None:frame=round((r.track.start_time if edge=="start" else r.track.end_time)*scope.fps)
        self.window.viewer.pause();self.window.viewer.seek(max(0,min(scope.frame_count-1,frame)))
    def loop(self):
        r=self.selected().track;scope=self.context().scope
        self.window.viewer.loop_range=(max(0,round(r.start_time*scope.fps)),min(scope.frame_count-1,round(r.end_time*scope.fps)))
        self.window.viewer.loop=True;self.jump("start");self.window.viewer.play()
    def neighbor(self,direction):
        r=self.selected();ctx=self.context()
        q=select(ResearchBoundingBox.frame_number).where(ResearchBoundingBox.track_id==r.track.track_id,
            ResearchBoundingBox.is_active.is_(True))
        q=q.where(ResearchBoundingBox.frame_number<ctx.frame_index).order_by(ResearchBoundingBox.frame_number.desc()) if direction<0 else q.where(ResearchBoundingBox.frame_number>ctx.frame_index).order_by(ResearchBoundingBox.frame_number)
        with self.window.db()() as s:frame=s.scalar(q.limit(1))
        if frame is not None:self.window.viewer.pause();self.window.viewer.seek(frame)
    def details(self):
        r=self.selected();t=r.track
        QMessageBox.information(self,"Track details",f"Track #{t.track_id} · {t.track_code}\nSubject: {t.subject_id if t.subject_id is not None else 'unassigned'}\nVideo #{t.video_id} · {t.start_time:g}–{t.end_time:g}s\nSource: {t.tracker_name or 'manual / unspecified'}\nRevision: {t.revision}\nFirst observed frame: {r.first_frame}\nLast observed frame: {r.last_observed_frame}\nEnd frame: {r.end_frame}\nEnd evidence: {r.end_reason or 'not recorded'}\nArchive reason: {t.archive_reason or '—'}")
    def rename(self):
        r=self.selected().track
        name,ok=QInputDialog.getText(self,"Rename track","Track code",text=r.track_code)
        if ok:TrackService(self.window.db()).update(r.project_id,r.video_id,r.track_id,expected_revision=r.revision,track_code=name);self.changed(r.track_id)
    def assign(self):
        r=self.selected().track;subjects=SubjectVideoService(self.window.db()).list(r.project_id,r.video_id)
        names=["Unassigned"]+[f"{s.subject_code} (#{s.subject_id})" for s in subjects]
        name,ok=QInputDialog.getItem(self,"Assign identity","Video subjects (link other identities in Subjects first)",names,editable=False)
        if not ok:return
        sid=None if name==names[0] else subjects[names.index(name)-1].subject_id
        if sid==r.subject_id:return
        reason,ok=QInputDialog.getText(self,"Confirm assignment","Reason")
        if not ok:return
        svc=TrackService(self.window.db());args=(r.project_id,r.video_id,r.track_id)
        kw=dict(expected_revision=r.revision,confirmed=True,reviewer_id=self.window.scope_panel.actor(),reason=reason)
        if r.subject_id is None:svc.assign_subject(*args,subject_id=sid,**kw)
        elif sid is None:svc.detach_subject(*args,expected_subject_id=r.subject_id,**kw)
        else:svc.reassign_subject(*args,expected_subject_id=r.subject_id,subject_id=sid,**kw)
        self.changed(r.track_id)
    def reopen(self):
        r=self.selected();scope=self.context().scope
        reason,ok=QInputDialog.getText(self,"Reopen track","Previous end decision remains in history. Evidence/reason for reopening")
        if ok:self.service().reopen(scope,r,actor=self.window.scope_panel.actor(),reason=reason,confirmed=True);self.changed(r.track.track_id)
    def extend(self):
        self.window.viewer.pause();r=self.selected();draft=self.draft();ctx=draft.context
        reason,ok=QInputDialog.getText(self,"Extend observed boundary","Reason for verified new observation outside interval")
        if not ok:return
        point=QMessageBox.question(self,"Paired centre","Store derived centre too?")==QMessageBox.Yes
        self.service().extend_boundary(ctx.scope,r,ctx.frame_index,draft.xyxy,actor=self.window.scope_panel.actor(),reason=reason,confirmed=True,with_point=point)
        self.changed(r.track.track_id)
    def correct_end(self):
        r=self.selected();scope=self.context().scope
        choice,ok=QInputDialog.getItem(self,"Correct endpoint","Classification",["exited","manual_stop","video_ended"],editable=False)
        if not ok:return
        reason,ok=QInputDialog.getText(self,"Confirm endpoint","Reason/evidence")
        if ok:self.service().revise_end_reason(scope,r,choice,actor=self.window.scope_panel.actor(),reason=reason,confirmed=True);self.changed(r.track.track_id)
    def split(self):
        from src.services.track_edit_service import TrackEditService
        r=self.selected().track;ctx=self.context()
        if QMessageBox.question(self,"Split track","Only geometrically unpopulated tracks with compatible events are supported by the audited split service. Original track will be archived. Continue?")!=QMessageBox.Yes:return
        codes,ok=QInputDialog.getText(self,"Split at playhead","Left code,right code",text=f"{r.track_code}_A,{r.track_code}_B")
        if not ok:return
        left,right=(x.strip() for x in codes.split(","))
        reason,ok=QInputDialog.getText(self,"Confirm track split","Research reason")
        if not ok:return
        self.window.workspace.require_current(ctx)
        result=TrackEditService(self.window.db()).split_track(r.project_id,r.video_id,r.track_id,expected_revision=r.revision,split_time=ctx.annotation_context.timestamp,left_code=left,right_code=right,confirmed=True,reviewer_id=self.window.scope_panel.actor(),reason=reason)
        self.changed(result.results[0].track_id)
    def merge(self):
        from src.services.track_edit_service import TrackEditService
        r=self.selected().track;others=[x.track for x in self.records.values() if x.track.track_id!=r.track_id and x.track.is_active]
        if not others:raise ValueError("No second active track")
        labels=[f"{t.track_code} #{t.track_id}" for t in others]
        label,ok=QInputDialog.getItem(self,"Merge compatible tracks","Second track (same identity, no geometry/state/trajectory transfer)",labels,editable=False)
        if not ok:return
        other=others[labels.index(label)]
        code,ok=QInputDialog.getText(self,"Merged track","New code")
        if not ok:return
        gap,ok=QInputDialog.getDouble(self,"Maximum permitted gap","Seconds; no observations will be fabricated",0,0,100000,3)
        if not ok:return
        reason,ok=QInputDialog.getText(self,"Confirm track merge","Source tracks archived; evidence/reason")
        if not ok:return
        result=TrackEditService(self.window.db()).merge_tracks(r.project_id,r.video_id,r.track_id,other.track_id,first_expected_revision=r.revision,second_expected_revision=other.revision,merged_code=code,confirmed=True,reviewer_id=self.window.scope_panel.actor(),reason=reason,max_gap_seconds=gap)
        self.changed(result.results[0].track_id)
    def archive(self):
        r=self.selected().track;svc=TrackService(self.window.db());args=(r.project_id,r.video_id,r.track_id)
        self.window.scope_panel.actor()
        if r.is_active:
            reason,ok=QInputDialog.getText(self,"Archive track (retain research data)","Reason")
            if not ok:return
            svc.archive(*args,expected_revision=r.revision,reason=reason)
        elif QMessageBox.question(self,"Restore track","Restore this track?")==QMessageBox.Yes:
            svc.restore(*args,expected_revision=r.revision)
        self.changed(r.track_id)
    def draft(self):
        canvas=self.window.viewer.surface
        if canvas.draft is None:raise ValueError("Draw the person box first")
        self.window.workspace.require_current(canvas.draft.context)
        return canvas.draft
    def changed(self,track_id):
        self.window.viewer.surface.clear_draft()
        self.window.workspace.invalidate_research_snapshot()
        self.window.research_changed.emit();self.reload();self.window.subjects.reload()
        for i in range(self.items.count()):
            if self.items.item(i).data(Qt.UserRole)==track_id:self.items.setCurrentRow(i)
    def start(self):
        self.window.viewer.pause()
        if self.window.keyframes.proposal is not None:raise ValueError("Accept or reject geometry proposal first")
        draft=self.draft();scope=draft.context.scope
        code,ok=QInputDialog.getText(self,"Start track","Track code")
        if not ok:return
        subjects=SubjectVideoService(self.window.db()).list(scope.project_id,scope.video_id)
        names=["Unassigned","Create new subject…"]+[f"{s.subject_code} (#{s.subject_id})" for s in subjects]
        name,ok=QInputDialog.getItem(self,"Assign subject","Explicit subject choice",names,editable=False)
        if not ok:return
        sid=None;new_code=None
        if name==names[1]:
            new_code,ok=QInputDialog.getText(self,"New subject and track","Subject code")
            if not ok:return
        elif name!=names[0]:sid=subjects[names.index(name)-2].subject_id
        self.window.workspace.require_current(draft.context)
        result=self.service().start(scope,draft.context.frame_index,draft.xyxy,code,self.window.scope_panel.actor(),sid,
            new_subject_code=new_code,with_point=self.with_point.isChecked())
        self.changed(result.track_id)
    def select(self):
        r=self.selected();ctx=self.context()
        with self.window.db()() as s:
            token=AnnotationSelectionService(s).catalog(ctx.annotation_context).select_track(r.track.track_id)
        self.window.workspace.apply_selection(ctx,token)
        if hasattr(self.window,"annotations"):self.window.annotations.select_explicit(token)
        if hasattr(self.window,"timeline"):self.window.timeline.panel.set_identity_filter(("track",r.track.track_id))
        self.window.statusBar().showMessage(f"Selected track: {r.track.track_code}")
    def keyframe(self):
        self.window.viewer.pause()
        if self.window.keyframes.proposal is not None:raise ValueError("Use Accept proposal to preserve provenance")
        draft=self.draft();r=self.selected()
        result=self.service().keyframe(draft.context.scope,r,draft.context.frame_index,draft.xyxy,self.window.scope_panel.actor(),with_point=self.with_point.isChecked())
        self.changed(result.track_id)
    def finish(self):
        self.window.viewer.pause()
        if self.window.keyframes.proposal is not None:raise ValueError("Accept or reject geometry proposal first")
        ctx=self.context();r=self.selected()
        reason,ok=QInputDialog.getItem(self,"End Track","Observed outcome",["exited","lost","video_ended","manual_stop"],editable=False)
        if not ok:return
        self.window.workspace.require_current(ctx)
        open_for_track=[]
        if hasattr(self.window,"annotations"):
            open_for_track=[d for d in self.window.annotations.drafts.values() if d.key[:2]==(ctx.scope.project_id,ctx.scope.video_id) and d.selection.track_id==r.track.track_id]
            if open_for_track and QMessageBox.question(self,"Open duration drafts",f"{len(open_for_track)} open behaviour(s) remain. End track and retain drafts for explicit review? Select No to stop/prepare them first.")!=QMessageBox.Yes:return
        if self.window.viewer.surface.draft is not None and reason!="lost":
            draft=self.draft()
            result=self.service().keyframe(ctx.scope,r,ctx.frame_index,draft.xyxy,self.window.scope_panel.actor(),finish_reason=reason,with_point=self.with_point.isChecked())
        else:
            result=self.service().close_unobserved(ctx.scope,r,ctx.frame_index,self.window.scope_panel.actor(),reason)
        self.changed(result.track_id)
        if open_for_track and self.selected().end_frame==self.selected().last_observed_frame and QMessageBox.question(self,"Review open behaviours","Review and close the open durations at the confirmed Track end now? Only confirm behaviours actually observed until the end.")==QMessageBox.Yes:
            self.window.guarded(self.window.annotations.close_track_drafts)


def install(window):
    window.tracks=TrackPanel(window)
    scroll=QScrollArea();scroll.setWidgetResizable(True);scroll.setWidget(window.tracks)
    window.add_panel("Tracks","Research tracks",scroll,Qt.LeftDockWidgetArea)
    window.add_action(window.research_menu,"Start Track",window.tracks.start,"Ctrl+Shift+T",toolbar=True)
    window.add_action(window.research_menu,"Save keyframe",window.tracks.keyframe,"K",toolbar=True)
    window.add_action(window.research_menu,"End Track",window.tracks.finish,"Ctrl+Shift+E",toolbar=True)
    for title,fn in (("Jump to track start",lambda:window.tracks.jump("start")),
                     ("Jump to track end",lambda:window.tracks.jump("end")),
                     ("Loop track",window.tracks.loop),("Previous tracked box",lambda:window.tracks.neighbor(-1)),
                     ("Next tracked box",lambda:window.tracks.neighbor(1))):
        window.add_action(window.research_menu,title,fn)
