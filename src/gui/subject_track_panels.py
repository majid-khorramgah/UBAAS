"""Database-scoped tables, deliberately independent of local video preview."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QWidget,QVBoxLayout,QHBoxLayout,QLabel,QLineEdit,QPushButton,QTableWidget,QTableWidgetItem,QAbstractItemView,QInputDialog,QMessageBox)
from src.gui.subject_track_controller import SubjectTrackController

class EntityTable(QWidget):
    def __init__(self, kind, owner):
        super().__init__(); self.kind=kind; self.owner=owner; self.rows=()
        layout=QVBoxLayout(self); self.search=QLineEdit(); self.search.setPlaceholderText('Filter loaded rows'); layout.addWidget(self.search)
        self.table=QTableWidget(); self.table.setColumnCount(5 if kind=='subject' else 7)
        self.table.setHorizontalHeaderLabels(['ID','Code','State','Revision','Notes'] if kind=='subject' else ['ID','Code','Subject','Start (s)','End (s)','State','Revision'])
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers); self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows); self.table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.table.setSortingEnabled(True); layout.addWidget(self.table); self.search.textChanged.connect(self.filter)
        for ops in [('Create','Edit','Archive','Restore'), ('Assign','Detach') if kind=='track' else ()]:
            bar=QHBoxLayout(); layout.addLayout(bar)
            for op in ops:
                b=QPushButton(op); b.clicked.connect(lambda checked=False,o=op: owner.action(self,o)); bar.addWidget(b)
    def populate(self, rows):
        self.rows=rows; self.table.setSortingEnabled(False); self.table.clearContents(); self.table.setRowCount(len(rows))
        for i,r in enumerate(rows):
            state='Active' if r.is_active else 'Archived'
            values=(r.subject_id,r.subject_code,state,r.revision,r.notes or '') if self.kind=='subject' else (r.track_id,r.track_code,r.subject_id if r.subject_id is not None else 'Unassigned',r.start_time,r.end_time,state,r.revision)
            for j,v in enumerate(values):
                item=QTableWidgetItem(); item.setData(Qt.ItemDataRole.DisplayRole,v); item.setData(Qt.ItemDataRole.UserRole,i); self.table.setItem(i,j,item)
        self.table.setSortingEnabled(True); self.filter()
    def filter(self,*_):
        q=self.search.text().casefold()
        for i in range(self.table.rowCount()):
            self.table.setRowHidden(i,not any(q in self.table.item(i,j).text().casefold() for j in range(self.table.columnCount())))
    def selected(self):
        rows=self.table.selectionModel().selectedRows()
        if len(rows)!=1 or self.table.isRowHidden(rows[0].row()): raise ValueError('Select exactly one visible row')
        return self.rows[self.table.item(rows[0].row(),0).data(Qt.ItemDataRole.UserRole)]

class ResearchPanels(QWidget):
    def __init__(self):
        super().__init__(); self.controller=None
        self.scope=None
        layout=QVBoxLayout(self); layout.addWidget(QLabel('Choose a project and open an imported video in Project Explorer.'))
        self.status=QLabel('Not loaded'); self.status.setWordWrap(True); layout.addWidget(self.status)
        b=QPushButton('Refresh subjects / tracks'); b.clicked.connect(self.load); layout.addWidget(b)
        self.subjects=EntityTable('subject',self); self.tracks=EntityTable('track',self)
    def set_scope(self,scope):
        self.scope=scope;self.clear()
        if scope is not None:self.load()
    def clear(self,*_):
        self.controller=None; self.subjects.populate(()); self.tracks.populate(()); self.status.setText('Scope not loaded')
    def load(self):
        self.clear()
        if self.scope is None:return
        try:
            from src.database.connection import SessionLocal
            from src.services.workspace_catalog import WorkspaceCatalog
            from src.services.subject_service import SubjectService
            from src.services.track_service import TrackService
            WorkspaceCatalog(SessionLocal).scope(*self.scope)
            c=SubjectTrackController(SubjectService(SessionLocal),TrackService(SessionLocal)); c.load(*self.scope)
            self.controller=c; self.subjects.populate(c.subject_rows); self.tracks.populate(c.track_rows)
            self.status.setText(f'Project {c.scope[0]} / Video {c.scope[1]} — first 1000 rows per table; filter applies locally')
        except Exception as exc:self.status.setText(f'Load failed: {type(exc).__name__}')
    def text(self,label,default=''):
        value,ok=QInputDialog.getText(self,label,label,text=str(default))
        if not ok: raise InterruptedError
        return value
    def action(self,table,op):
        try:
            if self.controller is None: raise ValueError('Load a database scope first')
            row=None if op=='Create' else table.selected(); kind=table.kind; kw={}; method=op.lower()
            if op in ('Create','Edit'):
                method='create' if op=='Create' else 'update'
                kw[kind+'_code']=self.text('Research code',getattr(row,kind+'_code',''))
                if kind=='subject': kw['notes']=self.text('Notes',getattr(row,'notes','') or '') or None
                else:
                    kw['start_time']=float(self.text('Start seconds',getattr(row,'start_time',0))); kw['end_time']=float(self.text('End seconds',getattr(row,'end_time',0)))
            elif op=='Archive': kw['reason']=self.text('Archive reason')
            elif op in ('Assign','Detach'):
                method='detach_subject' if op=='Detach' else 'assign_subject' if row.subject_id is None else 'reassign_subject'
                if op=='Assign':
                    choices={f"{r.subject_code} (#{r.subject_id})":r.subject_id for r in self.controller.subject_rows if r.is_active}
                    if not choices:raise ValueError("Create an active subject first")
                    label,ok=QInputDialog.getItem(self,"Assign subject","Research subject",list(choices),0,False)
                    if not ok:return
                    kw["subject_id"]=choices[label]
                kw['reviewer_id']=self.text('Reviewer pseudonym'); kw['reason']=self.text('Reason'); kw['confirmed']=True
            if QMessageBox.question(self,'Confirm research edit',f'{op} {kind} in project/video {self.controller.scope}?') != QMessageBox.StandardButton.Yes: return
            from src.database.connection import SessionLocal
            from src.services.workspace_catalog import WorkspaceCatalog
            WorkspaceCatalog(SessionLocal).scope(*self.scope)
            self.controller.change(kind,method,row,**kw)
        except InterruptedError: return
        except Exception as exc: QMessageBox.warning(self,'Edit failed',str(exc)); return
        self.load()
