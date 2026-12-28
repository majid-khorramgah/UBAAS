from src.gui.compact_controls import CompactControls
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QScrollArea,QWidget,QVBoxLayout,QHBoxLayout,QListWidget,QListWidgetItem,QPushButton,QCheckBox,QInputDialog,QMessageBox
from src.services.subject_service import SubjectService
from src.services.subject_video_service import SubjectVideoService
from src.services.annotation_selection_service import AnnotationSelectionService

class SubjectPanel(QWidget):
    def __init__(self,window):
        super().__init__();self.window=window;self.records={}
        layout=QVBoxLayout(self)
        self.archived=QCheckBox("Include archived subjects");layout.addWidget(self.archived)
        self.all_project=QCheckBox("All project identities (reuse deliberately)");layout.addWidget(self.all_project)
        self.all_project.toggled.connect(lambda _:window.guarded(self.reload))
        self.items=QListWidget();layout.addWidget(self.items)
        self.archived.toggled.connect(lambda _:window.guarded(self.reload))
        for commands in ((("Refresh",self.reload),("New subject",self.create),("Select",self.select)),
                         (("Edit",self.edit),("Archive/Restore",self.archive),("Clear selection",self.clear_selection)), (("Link existing to video",self.link),("Show tracks",self.show_tracks),("New identity from canvas",self.from_canvas)),(("Attributes",self.attributes),("Split identity",lambda:self.reorganize(False)),("Merge into…",lambda:self.reorganize(True))), (("Identity history",self.identity_history),("Bulk attributes",self.bulk_attributes))):
            row=CompactControls();layout.addLayout(row)
            for title,handler in commands:
                button=QPushButton(title);row.addWidget(button)
                button.clicked.connect(lambda _,f=handler:window.guarded(f))
        window.scope_changed.connect(self.scope_reload)
        self.items.itemDoubleClicked.connect(lambda _:window.guarded(self.select))
    def service(self):return SubjectService(self.window.db())
    def pid(self):
        p=self.window.workspace.state.project_id
        if p is None:raise ValueError("Choose project")
        return p
    def clear(self):self.records={};self.items.clear()
    def scope_reload(self):
        self.clear()
        if self.window.workspace.state.project_id is not None:self.window.guarded(self.reload)
    def reload(self):
        self.clear()
        scope=self.window.workspace.state.scope
        vid=scope.video_id if scope and not self.all_project.isChecked() else None
        for r in SubjectVideoService(self.window.db()).list(self.pid(),vid,include_archived=self.archived.isChecked()):
            self.records[r.subject_id]=r
            item=QListWidgetItem(r.subject_code+(" [Archived]" if not r.is_active else ""));item.setData(Qt.UserRole,r.subject_id)
            self.items.addItem(item)
    def selected(self):
        item=self.items.currentItem()
        if item is None:raise ValueError("Choose subject")
        return self.records[item.data(Qt.UserRole)]
    def create(self):
        code,ok=QInputDialog.getText(self,"New subject","Research subject code")
        if ok:
            scope=self.window.workspace.state.scope
            if scope:SubjectVideoService(self.window.db()).create(self.pid(),scope.video_id,code,self.window.scope_panel.actor())
            else:self.service().create(self.pid(),code)
            self.reload();self.changed()
    def from_canvas(self):
        self.window.viewer.pause()
        draft=self.window.tracks.draft()
        if self.window.keyframes.proposal is not None:raise ValueError("Accept or reject the proposed box first")
        code,ok=QInputDialog.getText(self,"New identity from canvas","Subject code (identity only; box is not saved until Start Track)")
        if not ok:return
        self.window.workspace.require_current(draft.context)
        scope=draft.context.scope
        subject=SubjectVideoService(self.window.db()).create(scope.project_id,scope.video_id,code,self.window.scope_panel.actor())
        self.reload();self.changed()
        for i in range(self.items.count()):
            if self.items.item(i).data(Qt.UserRole)==subject.subject_id:self.items.setCurrentRow(i);break
    def link(self):
        scope=self.window.workspace.state.scope
        if scope is None:raise ValueError("Open video")
        r=self.selected()
        reason,ok=QInputDialog.getText(self,"Reuse identity","Reason for linking this identity to current video")
        if ok:
            SubjectVideoService(self.window.db()).link(self.pid(),scope.video_id,r.subject_id,actor=self.window.scope_panel.actor(),reason=reason,confirmed=True)
            self.reload();self.changed()
    def show_tracks(self):
        r=self.selected()
        from sqlalchemy import select
        from src.database.models import Track,Video
        with self.window.db()() as s:
            rows=s.execute(select(Video.filename,Track.track_code,Track.start_time,Track.end_time).join(Video).where(
                Video.project_id==self.pid(),Track.subject_id==r.subject_id,Track.is_active.is_(True)).order_by(Video.id,Track.start_time)).all()
        QMessageBox.information(self,"Tracks belonging to subject","\n".join(f"{v}: {t} · {a:g}–{b:g}s" for v,t,a,b in rows) or "No linked tracks")
    def workspace_service(self):
        from src.services.subject_workspace_service import SubjectWorkspaceService
        return SubjectWorkspaceService(self.window.db())
    def attributes(self):
        from src.gui.subject_attribute_editor import SubjectAttributeEditor
        r=self.selected();pid=self.pid();svc=self.workspace_service()
        d=SubjectAttributeEditor(self,svc.attributes(pid,r.subject_id))
        if not d.exec():return
        if self.pid()!=pid:raise ValueError("Project changed")
        values,_,reason=d.result_values
        svc.set_attributes(pid,r.subject_id,r.revision,values,confirmed=True,actor=self.window.scope_panel.actor(),reason=reason)
        self.reload();self.changed()
    def bulk_attributes(self):
        from src.gui.subject_attribute_editor import SubjectAttributeEditor
        from PySide6.QtWidgets import QDialog,QDialogButtonBox,QLabel
        pid=self.pid();scope=self.window.workspace.state.scope
        d=QDialog(self);d.setWindowTitle("Choose subjects for bulk field edits");layout=QVBoxLayout(d)
        layout.addWidget(QLabel("Only active identities in the currently displayed catalogue."))
        items=QListWidget();layout.addWidget(items)
        for r in self.records.values():
            if not r.is_active:continue
            item=QListWidgetItem(r.subject_code);item.setFlags(item.flags()|Qt.ItemIsUserCheckable);item.setCheckState(Qt.Unchecked);item.setData(Qt.UserRole,(r.subject_id,r.revision));items.addItem(item)
        buttons=QDialogButtonBox(QDialogButtonBox.Ok|QDialogButtonBox.Cancel);layout.addWidget(buttons);buttons.accepted.connect(d.accept);buttons.rejected.connect(d.reject)
        if not d.exec():return
        expected=dict(items.item(i).data(Qt.UserRole) for i in range(items.count()) if items.item(i).checkState()==Qt.Checked)
        if not expected:return
        editor=SubjectAttributeEditor(self,bulk=True)
        if not editor.exec():return
        values,remove,reason=editor.result_values
        if not values and not remove:return
        if QMessageBox.question(self,"Confirm field patch",f"Apply this field patch to {len(expected)} subjects? All other fields are retained.")!=QMessageBox.Yes:return
        if self.pid()!=pid or self.window.workspace.state.scope!=scope:raise ValueError("Scope changed")
        self.workspace_service().bulk_attributes(pid,expected,values,remove,confirmed=True,actor=self.window.scope_panel.actor(),reason=reason)
        self.reload();self.changed()
    def reorganize(self,merge):
        from PySide6.QtWidgets import QDialog,QDialogButtonBox
        r=self.selected();svc=self.workspace_service();rows=svc.track_candidates(self.pid(),r.subject_id)
        if not rows:raise ValueError("No active source tracks")
        target=None;new_code=None
        if merge:
            records=[x for x in SubjectVideoService(self.window.db()).list(self.pid()) if x.subject_id!=r.subject_id]
            labels=[f"{x.subject_code} (#{x.subject_id})" for x in records]
            if not labels:raise ValueError("No other active identity")
            label,ok=QInputDialog.getItem(self,"Merge identity","Destination; source will be archived",labels,0,False)
            if not ok:return
            target=records[labels.index(label)];chosen=[(i,rev) for i,rev,_,_ in rows]
        else:
            d=QDialog(self);d.setWindowTitle("Choose tracks for new identity");layout=QVBoxLayout(d);items=QListWidget();layout.addWidget(items)
            for tid,rev,video,code in rows:
                item=QListWidgetItem(f"{video} · {code}");item.setData(Qt.UserRole,(tid,rev));item.setFlags(item.flags()|Qt.ItemIsUserCheckable);item.setCheckState(Qt.Unchecked);items.addItem(item)
            b=QDialogButtonBox(QDialogButtonBox.Ok|QDialogButtonBox.Cancel);layout.addWidget(b);b.accepted.connect(d.accept);b.rejected.connect(d.reject)
            if not d.exec():return
            chosen=[items.item(i).data(Qt.UserRole) for i in range(items.count()) if items.item(i).checkState()==Qt.Checked]
            new_code,ok=QInputDialog.getText(self,"New identity","Code")
            if not ok:return
        reason,ok=QInputDialog.getText(self,"Confirm identity reorganization","Reason; historical events are never relabeled")
        if not ok:return
        if QMessageBox.question(self,"Confirm explicit assignment",f"Reassign {len(chosen)} tracks?")!=QMessageBox.Yes:return
        svc.reorganize(self.pid(),r.subject_id,r.revision,chosen,target_id=target.subject_id if target else None,target_rev=target.revision if target else None,new_code=new_code,confirmed=True,actor=self.window.scope_panel.actor(),reason=reason)
        self.reload();self.changed()
    def identity_history(self):
        import json
        rows=self.workspace_service().history(self.pid(),self.selected().subject_id)
        QMessageBox.information(self,"Identity workspace history","\n".join(f"{op} · {date} · {actor} · {reason}\n{json.dumps(payload)}" for op,date,actor,reason,payload in rows) or "No decisions")
    def edit(self):
        r=self.selected();code,ok=QInputDialog.getText(self,"Edit subject","Code",text=r.subject_code)
        if not ok:return
        notes,ok=QInputDialog.getMultiLineText(self,"Edit subject","Notes",r.notes or "")
        if ok:self.service().update(self.pid(),r.subject_id,expected_revision=r.revision,subject_code=code,notes=notes or None);self.reload();self.changed()
    def archive(self):
        r=self.selected()
        if r.is_active:
            reason,ok=QInputDialog.getText(self,"Archive subject","Reason")
            if not ok:return
            self.service().archive(self.pid(),r.subject_id,expected_revision=r.revision,reason=reason)
        else:
            if QMessageBox.question(self,"Restore subject","Restore subject?")!=QMessageBox.Yes:return
            self.service().restore(self.pid(),r.subject_id,expected_revision=r.revision)
        self.reload();self.changed()
    def changed(self):
        self.window.workspace.invalidate_research_snapshot();self.window.research_changed.emit()
    def select(self):
        r=self.selected();ctx=self.window.workspace.capture_context()
        with self.window.db()() as s:
            catalogue=AnnotationSelectionService(s).catalog(ctx.annotation_context,video_only=True)
            token=catalogue.select_subject(r.subject_id)
        self.window.workspace.apply_selection(ctx,token)
        if hasattr(self.window,"annotations"):self.window.annotations.select_explicit(token)
        if hasattr(self.window,"timeline"):self.window.timeline.panel.set_identity_filter(("subject",r.subject_id))
        self.window.statusBar().showMessage(f"Selected subject: {r.subject_code}")
    def clear_selection(self):
        self.window.workspace.clear_selection()
        if hasattr(self.window,"annotations"):self.window.annotations.remembered=None
        if hasattr(self.window,"timeline"):self.window.timeline.panel.set_identity_filter(None)
        self.window.research_changed.emit()

def install(window):
    window.subjects=SubjectPanel(window)
    scroll=QScrollArea();scroll.setWidgetResizable(True);scroll.setWidget(window.subjects)
    window.add_panel("Subjects","Subjects",scroll,Qt.LeftDockWidgetArea)
