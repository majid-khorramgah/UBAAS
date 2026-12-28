"""Reusable manual event editor; host owns all database transactions."""
from src.gui.compact_controls import CompactControls
from PySide6.QtCore import Signal
from PySide6.QtWidgets import (QWidget,QVBoxLayout,QFormLayout,QLabel,QLineEdit,QComboBox,
                               QPushButton,QListWidget,QAbstractItemView,QHBoxLayout,QPlainTextEdit)
from src.annotation import (ManualEventRequest, EventEditTarget, EventKind, OperationalEvidence,
                            operational_rule, BehaviourDomainError)


class EventEditorPanel(QWidget):
    save_requested = Signal(object)
    new_requested = Signal()

    def __init__(self,parent=None):
        super().__init__(parent)
        self.selection = None
        self.context = None
        self.target = None
        self._busy = False
        layout=QVBoxLayout(self)
        self.heading=QLabel("New event");layout.addWidget(self.heading)
        self.identity=QLabel("Select identity explicitly");layout.addWidget(self.identity)
        form=QFormLayout();self.form=form;layout.addLayout(form)
        self.category=QComboBox();form.addRow("Behaviour",self.category)
        self.definition=QLabel();self.definition.setWordWrap(True);form.addRow("Definition",self.definition)
        self.kind=QComboBox()
        for kind in EventKind:self.kind.addItem(kind.value.title(),kind.value)
        form.addRow("Event type",self.kind)
        self.start=QLineEdit("0");self.end=QLineEdit("0")
        form.addRow("Start (s)",self.start);form.addRow("End (s)",self.end)
        self.segment=QComboBox();form.addRow("Location",self.segment)
        self.confidence=QLineEdit();form.addRow("Confidence (0–1, optional)",self.confidence)
        self.notes=QPlainTextEdit();self.notes.setMaximumHeight(70);form.addRow("Notes",self.notes)
        self.cues=QListWidget();self.cues.setSelectionMode(QAbstractItemView.SelectionMode.MultiSelection)
        self.cues.setMaximumHeight(100);form.addRow("Observed cues",self.cues)
        self.observation=QPlainTextEdit();self.observation.setMaximumHeight(70);form.addRow("Observation",self.observation)
        self.actor=QLineEdit();self.reason=QLineEdit()
        form.addRow("Researcher",self.actor);form.addRow("Reason",self.reason)
        row=CompactControls();layout.addLayout(row)
        self.new_button=QPushButton("New event");row.addWidget(self.new_button)
        self.save_button=QPushButton("Save pending event");row.addWidget(self.save_button)
        self.status=QLabel();self.status.setWordWrap(True);layout.addWidget(self.status);layout.addStretch(1)
        self.category.currentIndexChanged.connect(self._category_changed)
        self.kind.currentIndexChanged.connect(self._kind_changed)
        self.save_button.clicked.connect(self._save)
        self.new_button.clicked.connect(self.new_requested)
        self.set_context(None,(),())
        self._kind_changed()

    def set_context(self,context,categories,segments):
        """Clear draft/target on scope or playhead reload; host controls discard."""
        self.context=context
        self.target=None
        self.set_selection(None)
        self.category.clear();self.category.addItem("Select behaviour",None)
        for c in categories:self.category.addItem(f"{c.code} — {c.name}",c)
        self.segment.clear();self.segment.addItem("Automatic", "auto");self.segment.addItem("Unassigned",None)
        for sid,label in segments:self.segment.addItem(label,sid)
        self.start.setText(str(context.timestamp if context else 0))
        self.end.setText(self.start.text())
        self.kind.setCurrentIndex(0)
        self.confidence.clear();self.notes.clear();self.reason.clear()
        self.heading.setText("New event")
        self.status.clear()
        self._category_changed()
        self._kind_changed()

    def set_selection(self,token):
        self.selection=token if token is not None and token.context==self.context else None
        t=self.selection
        self.identity.setText(f"Subject {t.subject_id} · Track {t.track_id} · Participants {t.participant_ids}" if t else "Select identity explicitly")
        self.save_button.setEnabled(t is not None and not self._busy)

    def _kind_changed(self,*_):
        self.end.setEnabled(self.kind.currentData()==EventKind.DURATION.value)

    def _category_changed(self,*_):
        c=self.category.currentData()
        self.definition.setText(c.definition or "No definition provided" if c else "")
        self.cues.clear();self.observation.clear()
        enabled=bool(c and c.operational_profile)
        self.cues.setEnabled(enabled);self.observation.setEnabled(enabled)
        self.form.setRowVisible(self.cues,enabled);self.form.setRowVisible(self.observation,enabled)
        if enabled:
            for cue in operational_rule(c.operational_profile).included_cues:self.cues.addItem(cue.value)

    def load_event(self,entry):
        state=entry.after
        if self.context is None or (state["project_id"],state["video_id"])!=(self.context.project_id,self.context.video_id):
            raise BehaviourDomainError("Event outside editor scope")
        self.target=EventEditTarget(state["project_id"],state["video_id"],entry.event_id,entry.revision)
        self.set_selection(None)
        self.heading.setText(f"Edit event {entry.event_id} · rev {entry.revision} · {state['validation_status']}")
        self.start.setText(str(state["start_time"]));self.end.setText(str(state["end_time"]))
        self.kind.setCurrentIndex(int(state["start_time"]!=state["end_time"]))
        self.notes.setPlainText(state["notes"] or "")
        self.confidence.setText("" if state["confidence"] is None else str(state["confidence"]))
        self.reason.clear()
        self.segment.setCurrentIndex(next((i for i in range(1,self.segment.count()) if self.segment.itemData(i)==state["segment_id"]),-1))
        snap=state["ethogram_snapshot"] or {}
        self.category.setCurrentIndex(next((i for i in range(1,self.category.count())
            if self.category.itemData(i).category_id==state["behaviour_category_id"] and
            self.category.itemData(i).definition_version==snap.get("definition_version")),0))
        self._category_changed()
        record=snap.get("operational_evidence")
        if record and self.category.currentData() is not None:
            self.observation.setPlainText(record["observation"])
            for i in range(self.cues.count()):
                item=self.cues.item(i);item.setSelected(item.text() in record["cues"])
        self.status.setText(f"Previous identity: subject {state['subject_id']}, track {state['track_id']}, participants {state['participant_ids']}. Re-select explicitly. Editing reopens as pending.")

    def request(self):
        c=self.category.currentData()
        if self.selection is None or c is None or self.segment.currentIndex()<0:
            raise BehaviourDomainError("Select identity, behaviour and segment option")
        kind=EventKind(self.kind.currentData())
        start=float(self.start.text());end=start if kind is EventKind.INSTANTANEOUS else float(self.end.text())
        evidence=None
        if c.operational_profile:
            evidence=OperationalEvidence(c.operational_profile,tuple(i.text() for i in self.cues.selectedItems()),self.observation.toPlainText())
        segment=self.segment.currentData()
        return ManualEventRequest(self.selection,c,kind,start,end,self.actor.text(),self.reason.text(),
            segment_id=None if segment=="auto" else segment, auto_associate_segment=segment=="auto",
            confidence=float(self.confidence.text()) if self.confidence.text().strip() else None,
            notes=self.notes.toPlainText() or None,evidence=evidence,target=self.target)

    def _save(self):
        if self._busy:return
        try: request=self.request()
        except (ValueError,TypeError) as exc:
            self.status.setText(str(exc));return
        self._busy=True;self.save_button.setEnabled(False);self.new_button.setEnabled(False)
        self.save_requested.emit(request)

    def save_failed(self,message):
        self._busy=False;self.new_button.setEnabled(True);self.save_button.setEnabled(self.selection is not None)
        self.status.setText(message)

    def saved(self,entry):
        """Host calls only after successful outer commit; clear identity."""
        self._busy=False;self.new_button.setEnabled(True)
        self.load_event(entry)
        self.status.setText(f"Saved event {entry.event_id}, revision {entry.revision}; pending review. Re-select identity before another edit.")
