"""Standalone review panel. Host owns persistence; no implicit approval."""
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QComboBox, QLabel, QLineEdit,
    QPlainTextEdit, QPushButton, QMessageBox, QCheckBox)
from PySide6.QtCore import Signal
from src.annotation import ValidationStatus, ConfidenceFilter, filter_confidence
from src.services.manual_review_service import ReviewRequest, ReviewDecision

class ManualReviewPanel(QWidget):
    review_requested = Signal(object)
    inspect_requested = Signal(object)
    reload_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.events = (); self.busy = False
        layout = QVBoxLayout(self)
        self.status = QComboBox(); self.status.addItems(['pending','approved','rejected','all'])
        self.mode = QComboBox(); self.mode.addItems([x.value for x in ConfidenceFilter])
        self.threshold = QLineEdit('0.5'); self.picker = QComboBox()
        self.details = QPlainTextEdit(); self.details.setReadOnly(True)
        self.actor = QLineEdit(); self.reason = QPlainTextEdit()
        self.confirm = QCheckBox('I have reviewed the observation and confirm this decision')
        for label, widget in [('Status',self.status),('Confidence filter',self.mode),('Threshold',self.threshold),('Event',self.picker),('Validation / notes',self.details),('Researcher',self.actor),('Reason',self.reason)]:
            layout.addWidget(QLabel(label)); layout.addWidget(widget)
        layout.addWidget(self.confirm)
        self.feedback = QLabel(); self.feedback.setWordWrap(True); layout.addWidget(self.feedback)
        self.buttons = {}
        for decision in ReviewDecision:
            button = QPushButton(decision.name.title()); layout.addWidget(button)
            button.clicked.connect(lambda checked=False,d=decision:self.submit(d)); self.buttons[decision]=button
        reload = QPushButton('Reload'); layout.addWidget(reload); reload.clicked.connect(self.reload_requested)
        for widget in (self.status,self.mode): widget.currentIndexChanged.connect(self.refresh)
        self.threshold.textChanged.connect(self.refresh); self.picker.currentIndexChanged.connect(self.selected)
        self.refresh()

    def set_events(self, events):
        self.events = tuple(events); self.busy=False; self.refresh()

    def refresh(self,*_):
        self.picker.blockSignals(True); self.picker.clear(); self.picker.addItem('Select event',None)
        try:
            for e in filter_confidence(self.events,ConfidenceFilter(self.mode.currentText()),float(self.threshold.text())):
                if self.status.currentText() in ('all',e.status.value):
                    self.picker.addItem(f'#{e.target.event_id} | {e.code} | {e.start:g}–{e.end:g}s | {e.status.value}',e)
            self.feedback.clear()
        except ValueError as exc: self.feedback.setText(str(exc))
        self.picker.blockSignals(False); self.selected()

    def selected(self,*_):
        e=self.picker.currentData(); self.confirm.setChecked(False); self.reason.clear()
        self.details.setPlainText('' if e is None else f'Confidence: {e.confidence}\nNotes: {e.notes or ""}')
        for d,b in self.buttons.items():
            b.setEnabled(e is not None and not self.busy and ((e.status is ValidationStatus.PENDING) == (d is not ReviewDecision.REOPEN)))
        if e is not None: self.inspect_requested.emit(e.target)

    def show_findings(self, report):
        self.details.appendPlainText('\nValidation preview (approval rechecks on save):')
        for f in report.findings: self.details.appendPlainText(f'{f.severity.value}: {f.code} ({f.related_event_id})')

    def submit(self, decision):
        e=self.picker.currentData()
        if self.busy or e is None:return
        try: request=ReviewRequest(e.target,decision,self.actor.text(),self.reason.toPlainText(),self.confirm.isChecked())
        except ValueError as exc: self.feedback.setText(str(exc));return
        except Exception as exc: self.feedback.setText(str(exc));return
        self.busy=True
        for b in self.buttons.values(): b.setEnabled(False)
        self.review_requested.emit(request)

    def failed(self,message):
        self.busy=False; self.selected(); self.feedback.setText(message)
