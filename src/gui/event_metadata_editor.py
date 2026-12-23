"""Reusable notes/confidence editor with explicit keep/set/clear commands."""
from PySide6.QtCore import Signal
from PySide6.QtWidgets import (QWidget,QVBoxLayout,QHBoxLayout,QFormLayout,QLabel,QLineEdit,
                               QComboBox,QPlainTextEdit,QPushButton)
from src.annotation import (EventMetadataSnapshot,FieldOperation,ConfidenceFilter,NotesPatch,
    ConfidencePatch,MetadataEdit,changed_values,filter_confidence,MAX_NOTE_LENGTH)
from src.annotation.domain import _id


class EventMetadataEditorPanel(QWidget):
    save_requested=Signal(object)
    reload_requested=Signal()

    def __init__(self,parent=None):
        super().__init__(parent)
        self.scope=None;self.events=();self.selected=None;self.busy=False
        layout=QVBoxLayout(self)
        filters=QHBoxLayout();layout.addLayout(filters)
        self.filter=QComboBox()
        for label,mode in (("All",ConfidenceFilter.ALL),("Unrated",ConfidenceFilter.UNRATED),
                           ("Below threshold",ConfidenceFilter.BELOW),("At / above threshold",ConfidenceFilter.AT_OR_ABOVE)):
            self.filter.addItem(label,mode.value)
        self.threshold=QLineEdit("0.5")
        filters.addWidget(QLabel("Confidence filter"));filters.addWidget(self.filter,1)
        filters.addWidget(QLabel("Threshold (0–1)"));filters.addWidget(self.threshold)
        self.reload=QPushButton("Reload / discard");filters.addWidget(self.reload)
        self.count=QLabel();layout.addWidget(self.count)
        self.picker=QComboBox();layout.addWidget(self.picker)
        self.info=QLabel("Select event");self.info.setWordWrap(True);layout.addWidget(self.info)
        form=QFormLayout();layout.addLayout(form)
        self.notes_op=QComboBox();self.confidence_op=QComboBox()
        for combo in (self.notes_op,self.confidence_op):
            for op in FieldOperation:combo.addItem(op.value.title(),op.value)
        self.notes=QPlainTextEdit();self.notes.setMaximumHeight(210)
        self.note_count=QLabel()
        form.addRow("Notes operation",self.notes_op);form.addRow("Notes",self.notes)
        form.addRow("",self.note_count)
        self.confidence=QLineEdit();self.confidence.setPlaceholderText("0 to 1 (e.g. 0.75)")
        form.addRow("Confidence operation",self.confidence_op);form.addRow("Confidence",self.confidence)
        self.actor=QLineEdit();self.reason=QLineEdit()
        form.addRow("Researcher",self.actor);form.addRow("Reason",self.reason)
        self.feedback=QLabel();self.feedback.setWordWrap(True);layout.addWidget(self.feedback)
        self.save_button=QPushButton("Save pending correction");layout.addWidget(self.save_button);layout.addStretch(1)
        self.filter.currentIndexChanged.connect(self._refresh)
        self.threshold.textChanged.connect(self._refresh)
        self.picker.currentIndexChanged.connect(self._load)
        self.notes_op.currentIndexChanged.connect(self._preview)
        self.confidence_op.currentIndexChanged.connect(self._preview)
        self.notes.textChanged.connect(self._preview);self.confidence.textChanged.connect(self._preview)
        self.actor.textChanged.connect(self._preview);self.reason.textChanged.connect(self._preview)
        self.reload.clicked.connect(self.reload_requested);self.save_button.clicked.connect(self._save)
        self.set_snapshots(None,())

    def set_snapshots(self,scope,events):
        """Scope is (project_id, video_id), or None to clear. Host owns commits."""
        items=tuple(events)
        if scope is not None:
            if not isinstance(scope,tuple) or len(scope)!=2:raise ValueError("Invalid metadata scope")
            _id(scope[0],"Project");_id(scope[1],"Video")
        for item in items:
            if not isinstance(item,EventMetadataSnapshot) or (item.target.project_id,item.target.video_id)!=scope:
                raise ValueError("Mixed or invalid metadata scope")
        if len({item.target.event_id for item in items})!=len(items):raise ValueError("Duplicate event")
        if self.scope!=scope:self.actor.clear()
        self.scope=scope;self.events=items
        self._set_busy(False);self._refresh()

    def _refresh(self,*_):
        if self.busy:return
        self.picker.blockSignals(True);self.picker.clear();self.picker.addItem("Select event",None)
        warning=None
        try:
            visible=filter_confidence(self.events,ConfidenceFilter(self.filter.currentData()),float(self.threshold.text()))
            for item in visible:
                c="Unrated" if item.confidence is None else f"{item.confidence:.12g}"
                self.picker.addItem(f"#{item.target.event_id} · {item.code} · {item.start:g}–{item.end:g}s · {c} · {item.status.value}",item)
            self.count.setText(f"{len(visible)} / {len(self.events)} events")
        except ValueError as exc:
            self.count.setText("Invalid threshold");warning=str(exc)
        self.picker.blockSignals(False);self._load()
        if warning:self.feedback.setText(warning)

    def _load(self,*_):
        self.selected=self.picker.currentData()
        e=self.selected
        for widget in (self.notes_op,self.confidence_op,self.notes,self.confidence,self.reason):widget.blockSignals(True)
        try:
            self.notes_op.setCurrentIndex(0);self.confidence_op.setCurrentIndex(0)
            self.notes.setPlainText(e.notes or "" if e else "")
            self.confidence.setText("" if e is None or e.confidence is None else str(e.confidence))
            self.reason.clear()
        finally:
            for widget in (self.notes_op,self.confidence_op,self.notes,self.confidence,self.reason):widget.blockSignals(False)
        self.info.setText(f"#{e.target.event_id} · {e.code} · rev {e.target.expected_revision} · {e.status.value}" if e else "Select an event; filtering or changing selection discards unsaved edits.")
        self._preview()

    def request(self):
        if self.selected is None:raise ValueError("Select an event")
        no=FieldOperation(self.notes_op.currentData());co=FieldOperation(self.confidence_op.currentData())
        n=NotesPatch(no,self.notes.toPlainText() if no is FieldOperation.SET else None)
        c=ConfidencePatch(co,float(self.confidence.text()) if co is FieldOperation.SET else None)
        edit=MetadataEdit(self.selected.target,self.actor.text(),self.reason.text(),n,c)
        changed_values(edit,self.selected.notes,self.selected.confidence)
        return edit

    def _preview(self,*_):
        self.save_button.setEnabled(False)
        selected=self.selected is not None and not self.busy
        for w in (self.notes_op,self.confidence_op,self.actor,self.reason):w.setEnabled(selected)
        self.notes.setReadOnly(not selected or self.notes_op.currentData()!=FieldOperation.SET.value)
        self.confidence.setReadOnly(not selected or self.confidence_op.currentData()!=FieldOperation.SET.value)
        self.note_count.setText(f"{len(self.notes.toPlainText())} characters · maximum {MAX_NOTE_LENGTH} for new notes")
        if self.selected is None:self.feedback.setText("Select an event to edit.");return
        if self.busy:return
        try:self.request()
        except ValueError as exc:self.feedback.setText(str(exc));return
        self.feedback.setText("Save records a new pending revision. Other event fields are unchanged.")
        self.save_button.setEnabled(True)

    def _set_busy(self,value):
        self.busy=value
        for w in (self.filter,self.threshold,self.picker,self.reload):
            w.setEnabled(not value)
        self._preview()

    def _save(self):
        if self.busy:return
        try:r=self.request()
        except ValueError as exc:self.feedback.setText(str(exc));return
        self._set_busy(True);self.save_requested.emit(r)

    def save_failed(self,message):
        self._set_busy(False);self.feedback.setText(message)

    def saved(self,events):
        """Host confirms outer commit; refresh all current revisions."""
        self.set_snapshots(self.scope,events);self.feedback.setText("Saved pending metadata correction")
