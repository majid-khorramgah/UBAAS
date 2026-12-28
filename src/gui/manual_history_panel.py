"""Read-only history and explicit recovery requests; host owns transactions."""
import json
from PySide6.QtCore import Signal
from PySide6.QtWidgets import QWidget,QVBoxLayout,QComboBox,QPlainTextEdit,QLineEdit,QCheckBox,QPushButton,QLabel
from src.services.manual_history_service import HistoryRequest, compare_states

class ManualHistoryPanel(QWidget):
    restore_requested = Signal(object)
    undo_requested = Signal(object)
    redo_requested = Signal(object)
    reload_requested = Signal()
    def __init__(self,parent=None):
        super().__init__(parent)
        self.target=None; self.rows=(); self.busy=False
        layout=QVBoxLayout(self)
        self.picker=QComboBox(); self.details=QPlainTextEdit(); self.details.setReadOnly(True)
        self.actor=QLineEdit(); self.reason=QLineEdit(); self.confirm=QCheckBox('Confirm recovery as a new pending revision')
        for label,w in [('Historical revision',self.picker),('Historical differences (not a prediction of restored catalogue)',self.details),('Researcher',self.actor),('Reason',self.reason)]:
            layout.addWidget(QLabel(label));layout.addWidget(w)
        layout.addWidget(self.confirm);self.feedback=QLabel();self.feedback.setWordWrap(True);layout.addWidget(self.feedback)
        self.buttons=[]
        for label,mode in [('Restore selected','restore'),('Undo latest correction','undo'),('Redo previous recovery','redo')]:
            b=QPushButton(label);layout.addWidget(b);self.buttons.append(b);b.clicked.connect(lambda checked=False,m=mode:self.submit(m))
        b=QPushButton('Reload');layout.addWidget(b);b.clicked.connect(self.reload_requested)
        self.picker.currentIndexChanged.connect(self.preview);self.preview()
    def set_history(self,target,rows):
        self.target=target;self.rows=tuple(rows);self.busy=False
        self.picker.blockSignals(True);self.picker.clear()
        for r in reversed(self.rows[:-1]):self.picker.addItem(f'{r.revision}: {r.action} — {r.actor}',r.revision)
        self.picker.blockSignals(False);self.preview()
    def preview(self,*_):
        self.confirm.setChecked(False);self.reason.clear()
        source=next((r for r in self.rows if r.revision==self.picker.currentData()),None)
        lines=[f"Revision {r.revision} · {r.action} · {r.actor} · {r.recorded_at}\n  {r.reason}" for r in self.rows]
        if source:
            lines.append(f"\nCurrent → revision {source.revision} (historical comparison)")
            for field,(before,after) in compare_states(self.rows[-1].after,source.after).items():
                lines.append(f"{field.replace('_',' ').title()}: {before} → {after}")
        self.details.setPlainText("\n".join(lines))
        for b in self.buttons:b.setEnabled(bool(source) and not self.busy)
    def submit(self,mode):
        if self.busy or self.target is None:return
        try:
            request=HistoryRequest(self.target,self.picker.currentData(),self.actor.text(),self.reason.text(),self.confirm.isChecked())
        except Exception as exc:self.feedback.setText(str(exc));return
        self.busy=True
        for b in self.buttons:b.setEnabled(False)
        getattr(self,mode+'_requested').emit(request)
    def failed(self,message):
        self.busy=False;self.preview();self.feedback.setText(message)
