"""Integration of phase 12/13 widgets using their original service contracts."""
from PySide6.QtWidgets import (QWidget,QVBoxLayout,QHBoxLayout,QTabWidget,QPushButton,QComboBox,QLabel,
                               QScrollArea,QMessageBox)
from src.gui.annotation_selection import AnnotationSelectionPanel
from src.gui.event_editor import EventEditorPanel
from src.gui.batch_editor import BatchEditorPanel
from src.gui.ethogram_editor import EthogramEditorPanel
from src.gui.event_metadata_editor import EventMetadataEditorPanel
from src.annotation import SelectionContext
from src.services.manual_event_service import ManualEventService
from src.services.batch_annotation_service import EditableEthogramService,BatchAnnotationService
from src.services.event_metadata_service import EventMetadataService

def scrolling(widget):
    scroll=QScrollArea();scroll.setWidgetResizable(True);scroll.setWidget(widget);return scroll

class AnnotationWorkspace(QWidget):
    def __init__(self,host,factory):
        super().__init__();self.host=host;self.factory=factory;self.scope=None;self.drafts={}
        layout=QVBoxLayout(self)
        self.status=QLabel("Open a research video");self.status.setWordWrap(True);layout.addWidget(self.status)
        refresh=QPushButton("Use current video time / reload annotation catalogue");refresh.clicked.connect(self.reload);layout.addWidget(refresh)
        self.selection=AnnotationSelectionPanel();layout.addWidget(self.selection)
        row=QHBoxLayout();layout.addLayout(row)
        self.events=QComboBox();row.addWidget(self.events,1)
        edit=QPushButton("Load selected event");edit.clicked.connect(self.edit_event);row.addWidget(edit)
        self.tabs=QTabWidget();layout.addWidget(self.tabs,1)
        self.editor=EventEditorPanel();self.batch=BatchEditorPanel();self.ethogram=EthogramEditorPanel();self.metadata=EventMetadataEditorPanel()
        for label,w in (("Event",self.editor),("Batch / keys",self.batch),("Ethogram",self.ethogram),("Notes / confidence",self.metadata)):
            self.tabs.addTab(scrolling(w),label)
        self.selection.selection_changed.connect(self.editor.set_selection)
        self.selection.selection_changed.connect(self.batch.set_selection)
        self.selection.refresh_requested.connect(self.reload)
        self.batch.identity_reset_requested.connect(self.selection.clear_selection)
        self.editor.new_requested.connect(self.reload)
        self.editor.save_requested.connect(self.save_event)
        self.batch.save_requested.connect(self.save_batch)
        self.ethogram.reload_requested.connect(self.reload)
        self.ethogram.save_requested.connect(self.save_definition)
        self.metadata.reload_requested.connect(self.reload_metadata)
        self.metadata.save_requested.connect(self.save_metadata)
        self.set_scope(None)

    def set_scope(self,scope):
        if self.scope==scope and scope is not None:return
        if self.scope and self.batch.batch and self.batch.batch.items:self.drafts[self.scope]=self.batch.batch
        self.scope=scope
        self.batch.batch=self.drafts.pop(scope,None)
        self.clear()
        if scope:self.reload()

    def clear(self):
        self.selection.set_catalog(None);self.editor.set_context(None,(),())
        self.batch.set_context(None);self.ethogram.set_rows(None,());self.metadata.set_snapshots(None,())
        self.events.clear();self.status.setText("Open an imported research video")

    def verify(self):
        if self.scope is None or self.scope!=self.host.active_scope:raise ValueError("Research scope not loaded")
        return self.host.require_scope()

    def reload(self,*_,timestamp=None):
        self.selection.set_catalog(None);self.editor.set_context(None,(),());self.batch.set_context(None)
        self.events.clear();self.ethogram.set_rows(None,());self.metadata.set_snapshots(None,())
        if self.scope is None:return
        try:
            self.verify()
            t=self.host.session.engine.current_time if timestamp is None else timestamp
            context=SelectionContext(*self.scope,t)
            with self.factory() as s:
                manual=ManualEventService(s);eth=EditableEthogramService(s)
                catalog=manual.selection.catalog(context);cats=manual.categories(context);segments=manual.segments(context)
                rows=eth.rows(self.scope[0]);events=manual.events(*self.scope);metadata=EventMetadataService(s).list(*self.scope)
                try:keys=eth.shortcuts(self.scope[0])
                except ValueError:keys=None
            self.batch.set_context(context,cats,segments,keys)
            self.selection.set_catalog(catalog);self.editor.set_context(context,cats,segments)
            self.ethogram.set_rows(self.scope[0],rows);self.metadata.set_snapshots(self.scope,metadata)
            self.events.addItem("Select saved event",None)
            for e in events:
                state=e.after;code=(state["ethogram_snapshot"] or {}).get("code","?")
                self.events.addItem(f"#{e.event_id} {code} · {state['start_time']:g}s · {state['validation_status']}",e)
            self.status.setText(f"Annotation time {t:.3f}s · explicitly select subject(s) or track. Reload after seeking.")
        except Exception as exc:self.status.setText(f"Annotation catalogue: {exc}")

    def edit_event(self):
        entry=self.events.currentData()
        if entry is None:return
        self.host.seek_time(entry.after["start_time"])
        self.reload(timestamp=entry.after["start_time"])
        if self.editor.context is not None:
            self.editor.load_event(entry);self.tabs.setCurrentWidget(self.tabs.widget(0))

    def save_event(self,request):
        try:
            self.verify()
            with self.factory.begin() as s:entry=ManualEventService(s).save(request)
        except Exception as exc:self.editor.save_failed(str(exc));return
        self.reload(timestamp=entry.after["start_time"]);self.editor.saved(entry);self.host.refresh_timeline()

    def save_batch(self,request):
        try:
            self.verify()
            with self.factory.begin() as s:entries=BatchAnnotationService(s).save(request)
        except Exception as exc:self.batch.save_failed(str(exc));return
        self.batch.saved(entries);self.reload();self.host.refresh_timeline()

    def save_definition(self,request):
        try:
            self.verify()
            if request.project_id!=self.scope[0]:raise ValueError("Definition outside selected project")
            with self.factory.begin() as s:EditableEthogramService(s).save(request)
        except Exception as exc:self.ethogram.save_failed(str(exc));return
        self.reload();self.ethogram.status.setText("Definition committed")

    def reload_metadata(self):
        try:
            self.verify()
            with self.factory() as s:rows=EventMetadataService(s).list(*self.scope)
            self.metadata.set_snapshots(self.scope,rows)
        except Exception as exc:self.metadata.save_failed(str(exc))

    def save_metadata(self,request):
        try:
            self.verify()
            with self.factory.begin() as s:EventMetadataService(s).save(request)
        except Exception as exc:self.metadata.save_failed(str(exc));return
        self.reload_metadata();self.host.refresh_timeline()

    def has_unsaved_batch(self):
        return bool(self.batch.batch and self.batch.batch.items or any(b.items for b in self.drafts.values()))
