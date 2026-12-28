"""Read-only historical interval comparison and source seeks."""
from PySide6.QtCore import Qt,QRectF
from PySide6.QtGui import QPainter,QColor
from PySide6.QtWidgets import QDialog,QVBoxLayout,QHBoxLayout,QComboBox,QLabel,QPushButton,QPlainTextEdit,QWidget
from src.services.manual_history_service import compare_states
class IntervalComparison(QWidget):
    def __init__(self,parent=None):
        super().__init__(parent);self.states=();self.duration=1;self.setMinimumHeight(140)
    def paintEvent(self,_):
        p=QPainter(self);p.fillRect(self.rect(),self.palette().base())
        for i,state in enumerate(self.states):
            a,b=state["start_time"],state["end_time"];y=25+i*50;w=max(1,self.width()-120)
            p.setPen(self.palette().text().color());p.drawText(QRectF(5,y,95,30),Qt.AlignVCenter,"Revision A" if i==0 else "Revision B")
            p.setBrush(QColor("#4488d8" if i==0 else "#29a384"));p.drawRoundedRect(QRectF(100+a/self.duration*w,y,max(5,(b-a)/self.duration*w),30),4,4)
        p.end()
class RevisionComparison(QDialog):
    def __init__(self,rows,duration,seek,parent=None):
        super().__init__(parent);self.setWindowTitle("Compare event revisions");self.resize(750,500);self.rows=tuple(rows);self.seek=seek
        layout=QVBoxLayout(self);self.a=QComboBox();self.b=QComboBox()
        for r in rows:
            for c in (self.a,self.b):c.addItem(f"Revision {r.revision}: {r.action} — {r.actor}",r.revision)
        self.a.setCurrentIndex(len(rows)-2);self.b.setCurrentIndex(len(rows)-1);layout.addWidget(self.a);layout.addWidget(self.b)
        self.chart=IntervalComparison();self.chart.duration=max(duration,1e-9);layout.addWidget(self.chart)
        self.details=QPlainTextEdit();self.details.setReadOnly(True);layout.addWidget(self.details)
        btns=QHBoxLayout();layout.addLayout(btns)
        for label,which,edge in (("A start",0,"start_time"),("A end",0,"end_time"),("B start",1,"start_time"),("B end",1,"end_time")):
            b=QPushButton(label);btns.addWidget(b);b.clicked.connect(lambda _,i=which,k=edge:self.seek(self.states()[i][k]))
        layout.addWidget(QLabel("Historical intervals are read-only; seek original source frames."))
        self.a.currentIndexChanged.connect(self.refresh);self.b.currentIndexChanged.connect(self.refresh);self.refresh()
    def states(self):return tuple(next(r.after for r in self.rows if r.revision==c.currentData()) for c in (self.a,self.b))
    def refresh(self,*_):
        a,b=self.states();self.chart.states=(a,b);self.chart.update();self.details.setPlainText("\n".join(f"{k}: {old} → {new}" for k,(old,new) in compare_states(a,b).items()) or "No differences")
