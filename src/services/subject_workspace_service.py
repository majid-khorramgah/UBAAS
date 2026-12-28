"""Conservative identity editing: no historical annotation relabeling."""
from sqlalchemy import select
from src.database.models import Project,Video,Subject,Track,BehaviouralEvent,EventSubject,DesktopDurationDraft,SubjectVideoMembership,SubjectWorkspaceDecision
from src.annotation.subject_attributes import validate_attributes,patch_attributes
from src.services.subject_service import SubjectService
from src.services.track_service import TrackService
from src.services.desktop_track_capture import BorrowedSession
from src.services.track_edit_service import _approval
class SubjectWorkspaceService:
    def __init__(self,factory):self.factory=factory
    def _project(self,s,pid):
        if s.scalar(select(Project.id).where(Project.id==pid,Project.archived_at.is_(None)).with_for_update()) is None:raise ValueError("Choose active project")
    def _record(self,s,pid,op,payload,actor,reason):
        s.add(SubjectWorkspaceDecision(project_id=pid,operation=op,payload=payload,reviewer_id=actor,reason=reason))
    def attributes(self,pid,sid):
        with self.factory() as s:
            row=s.scalar(select(Subject).where(Subject.id==sid,Subject.project_id==pid))
            if row is None:raise ValueError("Subject unavailable")
            return dict(row.research_attributes)
    def set_attributes(self,pid,sid,rev,values,*,confirmed,actor,reason):
        actor,reason=_approval(confirmed,actor,reason);values=validate_attributes(values)
        with self.factory.begin() as s:
            self._project(s,pid);svc=SubjectService(lambda:BorrowedSession(s));subject=svc._locked(s,pid,sid,rev)
            if not subject.is_active:raise ValueError("Restore subject first")
            before=dict(subject.research_attributes)
            if before==values:return rev
            subject.research_attributes=values;svc._advance(subject)
            self._record(s,pid,"attributes",dict(subject_id=sid,before=before,after=values,revision=subject.revision),actor,reason)
            return subject.revision
    def bulk_attributes(self,pid,expected,changes,remove=(),*,confirmed,actor,reason):
        """One transaction; each source revision is checked before any field is changed."""
        actor,reason=_approval(confirmed,actor,reason)
        if not isinstance(expected,dict) or not 1<=len(expected)<=100:
            raise ValueError("Choose 1–100 subjects")
        if any(type(x) is not int or x<1 for pair in expected.items() for x in pair):
            raise ValueError("Invalid identity or revision")
        changes=validate_attributes(changes)
        patch_attributes({},changes,remove)
        with self.factory.begin() as s:
            self._project(s,pid);svc=SubjectService(lambda:BorrowedSession(s))
            rows=[svc._locked(s,pid,sid,rev) for sid,rev in sorted(expected.items())]
            if any(not row.is_active for row in rows):raise ValueError("Restore archived subjects first")
            plans=[(row,dict(row.research_attributes),patch_attributes(row.research_attributes,changes,remove)) for row in rows]
            result={}
            for row,before,after in plans:
                if before!=after:
                    row.research_attributes=after;svc._advance(row)
                    self._record(s,pid,"attributes",dict(subject_id=row.id,before=before,after=after,revision=row.revision),actor,reason)
                result[row.id]=row.revision
            return result
    def track_candidates(self,pid,sid):
        with self.factory() as s:
            return tuple(s.execute(select(Track.id,Track.revision,Video.filename,Track.track_code).join(Video,Track.video_id==Video.id).where(Video.project_id==pid,Track.subject_id==sid,Track.is_active.is_(True),Video.archived_at.is_(None)).order_by(Track.id)).all())
    def reorganize(self,pid,source_id,source_rev,tracks,*,target_id=None,target_rev=None,new_code=None,confirmed,actor,reason):
        actor,reason=_approval(confirmed,actor,reason)
        if (target_id is None)==(new_code is None) or target_id==source_id:raise ValueError("Choose distinct destination")
        tracks=tuple(tracks)
        if not tracks or len(tracks)>100 or len({i for i,_ in tracks})!=len(tracks):raise ValueError("Choose 1–100 distinct tracks")
        if any(type(x) is not int or x<1 for pair in tracks for x in pair):raise ValueError("Invalid revision")
        expected=dict(tracks)
        with self.factory.begin() as s:
            self._project(s,pid)
            if s.scalar(select(DesktopDurationDraft.draft_id).where(DesktopDurationDraft.project_id==pid).limit(1)) is not None:raise ValueError("Finish or discard outstanding project drafts")
            svc=SubjectService(lambda:BorrowedSession(s));ts=TrackService(lambda:BorrowedSession(s));revisions={source_id:source_rev}
            if target_id is not None:revisions[target_id]=target_rev
            subjects={sid:svc._locked(s,pid,sid,revisions[sid]) for sid in sorted(revisions)}
            source=subjects[source_id]
            if not all(r.is_active for r in subjects.values()):raise ValueError("Restore identities first")
            rows=s.execute(select(Track,Video).join(Video,Video.id==Track.video_id).where(Video.project_id==pid,Track.subject_id==source_id).order_by(Track.id).with_for_update(of=(Track,Video))).all()
            byid={t.id:(t,v) for t,v in rows}
            if not set(expected)<=set(byid):raise ValueError("Membership changed")
            if target_id is not None and set(expected)!=set(byid):raise ValueError("Merge requires every source track; restore archived tracks first")
            for tid,rev in tracks:
                t,v=byid[tid]
                if not t.is_active or v.archived_at is not None or t.revision!=rev:raise ValueError("Track changed or unavailable")
            if s.scalar(select(BehaviouralEvent.id).where(BehaviouralEvent.project_id==pid,(BehaviouralEvent.subject_id==source_id)|BehaviouralEvent.track_id.in_(tuple(expected))).limit(1)) is not None or s.scalar(select(EventSubject.subject_id).where(EventSubject.project_id==pid,EventSubject.subject_id==source_id).limit(1)) is not None:raise ValueError("Source has annotation evidence; use individually reviewed assignment correction")
            dest=svc.create(pid,new_code).subject_id if target_id is None else target_id
            for tid,rev in sorted(tracks):
                t,v=byid[tid];ts.reassign_subject(pid,v.id,tid,expected_subject_id=source_id,subject_id=dest,expected_revision=rev,confirmed=True,reviewer_id=actor,reason=reason)
                if s.get(SubjectVideoMembership,(dest,v.id)) is None:s.add(SubjectVideoMembership(subject_id=dest,video_id=v.id,project_id=pid,reviewer_id=actor,reason=reason));s.flush()
            if target_id is not None:svc.archive(pid,source_id,expected_revision=source_rev,reason=reason)
            else:svc._advance(source)
            self._record(s,pid,"merge" if target_id is not None else "split",dict(source_id=source_id,destination_id=dest,tracks=list(tracks),source_revision=source_rev),actor,reason)
            return dest
    def history(self,pid,sid):
        with self.factory() as s:
            return tuple((r.operation,r.created_at.isoformat(),r.reviewer_id,r.reason,r.payload) for r in s.scalars(select(SubjectWorkspaceDecision).where(SubjectWorkspaceDecision.project_id==pid).order_by(SubjectWorkspaceDecision.id)) if sid in (r.payload.get("subject_id"),r.payload.get("source_id"),r.payload.get("destination_id")))
