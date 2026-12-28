"""Video-local catalogue with deliberate reuse of project-level identities."""
from sqlalchemy import select,or_
from src.database.models import Subject,Video,Track,Project,BehaviouralEvent,EventSubject,SubjectVideoMembership
from src.services.subject_service import SubjectService,_snapshot
from src.services.desktop_track_capture import BorrowedSession
from src.services.track_edit_service import _approval

def subject_membership(video_id,project_id):
    """Include explicit membership and historical evidence, even before migration."""
    return or_(
        select(SubjectVideoMembership.subject_id).where(
            SubjectVideoMembership.subject_id==Subject.id,
            SubjectVideoMembership.video_id==video_id,
            SubjectVideoMembership.project_id==project_id).exists(),
        select(Track.id).where(Track.subject_id==Subject.id,Track.video_id==video_id).exists(),
        select(BehaviouralEvent.id).where(BehaviouralEvent.subject_id==Subject.id,
            BehaviouralEvent.video_id==video_id,BehaviouralEvent.project_id==project_id).exists(),
        select(EventSubject.subject_id).join(BehaviouralEvent,BehaviouralEvent.id==EventSubject.event_id).where(
            EventSubject.subject_id==Subject.id,EventSubject.project_id==project_id,
            BehaviouralEvent.video_id==video_id).exists())

class SubjectVideoService:
    def __init__(self,factory):self.factory=factory
    def list(self,pid,vid=None,*,include_archived=False):
        with self.factory() as s:
            q=select(Subject).where(Subject.project_id==pid)
            if vid is not None:q=q.where(subject_membership(vid,pid))
            if not include_archived:q=q.where(Subject.is_active.is_(True))
            return tuple(_snapshot(x) for x in s.scalars(q.order_by(Subject.subject_code,Subject.id)))
    @staticmethod
    def _lock(s,pid,vid):
        row=s.scalar(select(Video).join(Project).where(Video.id==vid,Video.project_id==pid,
            Project.archived_at.is_(None),Video.archived_at.is_(None)).with_for_update(of=(Project,Video)))
        if row is None:raise ValueError("Video outside active project")
    def link(self,pid,vid,sid,*,actor,reason,confirmed):
        actor,reason=_approval(confirmed,actor,reason)
        with self.factory.begin() as s:
            self._lock(s,pid,vid)
            row=s.scalar(select(Subject).where(Subject.id==sid,Subject.project_id==pid,Subject.is_active.is_(True)).with_for_update())
            if row is None:raise ValueError("Subject unavailable")
            if s.get(SubjectVideoMembership,(sid,vid)) is None:
                s.add(SubjectVideoMembership(subject_id=sid,video_id=vid,project_id=pid,reviewer_id=actor,reason=reason))
            return _snapshot(row)
    def create(self,pid,vid,code,actor):
        actor,reason=_approval(True,actor,"Created subject for active video")
        with self.factory.begin() as s:
            self._lock(s,pid,vid)
            row=SubjectService(lambda:BorrowedSession(s)).create(pid,code)
            s.add(SubjectVideoMembership(subject_id=row.subject_id,video_id=vid,project_id=pid,reviewer_id=actor,reason=reason))
            return row
