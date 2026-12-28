"""Read-only scoped data browser; no research entity deletion."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QWidget,QVBoxLayout,QTreeWidget,QTreeWidgetItem,QPushButton,QLineEdit
from sqlalchemy import select
from src.services.subject_video_service import subject_membership
from src.database.models import Subject,Track,BehaviouralEvent,BehaviourCategory,SpatialSegment

def rows(factory,pid,vid):
    with factory() as s:
        subject_q=select(Subject).where(Subject.project_id==pid,Subject.is_active.is_(True))
        if vid is not None:subject_q=subject_q.where(subject_membership(vid,pid))
        groups={
            "Subjects": tuple((str(x.id),x.subject_code) for x in s.scalars(subject_q.order_by(Subject.id).limit(1000))),
            "Ethogram": tuple((str(x.id),x.name) for x in s.scalars(select(BehaviourCategory).where(BehaviourCategory.project_id==pid,BehaviourCategory.is_active.is_(True)).order_by(BehaviourCategory.id).limit(1000))),
        }
        if vid is not None:
            groups["Tracks"]=tuple((str(x.id),x.track_code) for x in s.scalars(select(Track).where(Track.video_id==vid,Track.is_active.is_(True)).order_by(Track.id).limit(1000)))
            groups["Events"]=tuple((str(x.id),f"{x.start_time:.2f}–{x.end_time:.2f} s") for x in s.scalars(select(BehaviouralEvent).where(BehaviouralEvent.project_id==pid,BehaviouralEvent.video_id==vid).order_by(BehaviouralEvent.id).limit(1000)))
            groups["Segments"]=tuple((str(x.id),x.location_name) for x in s.scalars(select(SpatialSegment).where(SpatialSegment.video_id==vid).order_by(SpatialSegment.id).limit(1000)))
        return groups

class Browser(QWidget):
    def __init__(self,window):
        super().__init__();self.window=window;self.groups={}
        l=QVBoxLayout(self);self.filter=QLineEdit(placeholderText="Filter research data")
        self.tree=QTreeWidget();self.tree.setHeaderLabels(["Data (up to 1,000 per group)","ID"])
        button=QPushButton("Reload research data")
        l.addWidget(self.filter);l.addWidget(self.tree);l.addWidget(button)
        button.clicked.connect(lambda:window.guarded(self.reload))
        self.filter.textChanged.connect(self.render)
        window.scope_changed.connect(self.clear)
        window.research_changed.connect(self.clear)
    def clear(self):self.groups={};self.render()
    def reload(self):
        state=self.window.workspace.state
        if state.project_id is None:self.clear();return
        self.groups=rows(self.window.db(),state.project_id,state.scope.video_id if state.scope else None)
        self.render()
    def render(self):
        self.tree.clear();needle=self.filter.text().casefold()
        for name,rows_ in self.groups.items():
            parent=QTreeWidgetItem([name,""])
            self.tree.addTopLevelItem(parent)
            for identity,label in rows_:
                if needle not in label.casefold() and needle not in identity:continue
                parent.addChild(QTreeWidgetItem([label,identity]))
        self.tree.expandAll()

def install(window):
    window.browser=Browser(window)
    window.add_panel("DataBrowser","Research data",window.browser,Qt.LeftDockWidgetArea)
