"""Atomic explicit recovery across existing research domains."""
from sqlalchemy import select
from src.annotation.recovery_batch import validate_batch
from src.annotation import EventEditTarget
from src.database.models import Video,Project,ResearchBoundingBox,DesktopTrackCapture
from src.services.desktop_track_capture import BorrowedSession
from src.services.track_edit_service import _approval
from src.services.unified_revision_service import UnifiedRevisionService
from src.services.manual_history_service import ManualHistoryService,HistoryRequest
from src.services.trajectory_revision_service import TrajectoryRevisionService

class WorkspaceRecoveryService:
    def __init__(self,factory):self.factory=factory
    def apply(self,pid,vid,commands,*,confirmed,actor,reason):
        actor,reason=_approval(confirmed,actor,reason);commands=validate_batch(commands)
        with self.factory.begin() as s:
            if s.scalar(select(Video.id).join(Project).where(Video.id==vid,Video.project_id==pid,Video.archived_at.is_(None),Project.archived_at.is_(None)).with_for_update(of=(Project,Video))) is None:raise ValueError("Choose active video")
            borrowed=lambda:BorrowedSession(s)
            unified=UnifiedRevisionService(borrowed);history=ManualHistoryService(s)
            result=[]
            for c in commands:
                if c.domain=="behaviour":
                    target=EventEditTarget(pid,vid,c.entity_id,c.revision)
                    if c.operation=="restore":value=history.restore(HistoryRequest(target,c.target_revision,actor,reason,True))
                    else:value=getattr(history,c.operation)(target,actor=actor,reason=reason,confirmed=True)
                elif c.domain=="trajectory":
                    svc=TrajectoryRevisionService(borrowed);h=svc.history(pid,vid,c.track_id)
                    if (h.track_revision,h.trajectory_revision)!=(c.track_revision,c.revision):raise ValueError("Stale trajectory")
                    if not h.entries:raise ValueError("No trajectory history")
                    if c.operation=="restore":target=c.target_revision
                    elif c.operation=="undo":
                        if h.entries[-1].operation=="recover":raise ValueError("Choose explicit restore or redo after recovery")
                        target=c.revision-1
                    else:
                        if h.entries[-1].operation!="recover":raise ValueError("Redo requires immediate recovery")
                        target=c.revision-1
                    value=svc.recover(pid,vid,c.track_id,target_revision=target,expected_track_revision=c.track_revision,expected_trajectory_revision=c.revision,confirmed=True,reviewer_id=actor,reason=reason)
                elif c.domain=="topology":
                    value=unified.apply(pid,vid,domain=c.domain,operation=c.operation,confirmed=True,reviewer_id=actor,reason=reason,topology_operation_id=c.entity_id,expected_revisions=dict(c.topology_revisions))
                else:
                    if c.domain=="box":
                        box=s.get(ResearchBoundingBox,c.entity_id);cap=s.get(DesktopTrackCapture,c.track_id)
                        if box is None or box.track_id!=c.track_id:raise ValueError("Box unavailable")
                        if cap and box.frame_number in (cap.first_frame,cap.last_observed_frame):raise ValueError("Boundary box protected")
                    value=unified.apply(pid,vid,domain=c.domain,operation=c.operation,confirmed=True,reviewer_id=actor,reason=reason,track_id=c.track_id,box_id=c.entity_id if c.domain=="box" else None,expected_revision=c.revision)
                result.append(value)
            return tuple(result)
