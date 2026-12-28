"""Caller-owned transactions; consume draft in same transaction as its event."""
from sqlalchemy import select
from src.database.models import DesktopDurationDraft,Video,Project,BehaviourCategory
from src.annotation.duration_draft import DurationDraft
from src.services.manual_event_service import ManualEventService,_choice
from src.services.track_edit_service import _approval

class DurationDraftService:
    def __init__(self,session):
        self.s=session

    def list(self,pid,vid,actor):
        rows=self.s.scalars(select(DesktopDurationDraft).where(
            DesktopDurationDraft.project_id==pid,DesktopDurationDraft.video_id==vid,
            DesktopDurationDraft.actor==actor).order_by(DesktopDurationDraft.created_at,DesktopDurationDraft.draft_id))
        output=[]
        for row in rows:
            d=DurationDraft.decode(row.payload)
            if (d.draft_id,*d.key[:2],d.actor)!=(row.draft_id,row.project_id,row.video_id,row.actor):
                raise ValueError("Stored draft scope differs from its payload")
            output.append(d)
        return tuple(output)

    def start(self,draft):
        if not isinstance(draft,DurationDraft):raise ValueError("Expected duration draft")
        if self.s.scalar(select(Video.id).join(Project).where(Video.id==draft.key[1],Video.project_id==draft.key[0],
            Video.archived_at.is_(None),Project.archived_at.is_(None))) is None:raise ValueError("Draft scope unavailable")
        service=ManualEventService(self.s)
        service.revisions._serialize(draft.key[1])
        service.selection.resolve(draft.selection,start_time=draft.start,end_time=draft.start,for_write=True)
        _approval(True,draft.actor,"Start duration draft")
        definition=self.s.scalar(select(BehaviourCategory).where(
            BehaviourCategory.id==draft.category.category_id,
            BehaviourCategory.project_id==draft.key[0]).with_for_update().execution_options(populate_existing=True))
        if definition is None or not definition.is_active or _choice(definition)!=draft.category:raise ValueError("Definition changed")
        if definition.event_kind=="point":raise ValueError("This definition permits Point Events only")
        if self.s.get(DesktopDurationDraft,draft.draft_id) is not None:raise ValueError("Draft already exists; reload drafts")
        self.s.add(DesktopDurationDraft(draft_id=draft.draft_id,project_id=draft.key[0],video_id=draft.key[1],actor=draft.actor,payload=draft.encode()))
        self.s.flush()

    def consume(self,draft):
        """Refuse duplicate consumption, changed payload, or a stale draft."""
        row=self.s.scalar(select(DesktopDurationDraft).where(DesktopDurationDraft.draft_id==draft.draft_id).with_for_update().execution_options(populate_existing=True))
        if row is None or row.payload!=draft.encode() or (row.project_id,row.video_id,row.actor)!=(*draft.key[:2],draft.actor):
            raise ValueError("Draft changed or already saved; reload drafts")
        self.s.delete(row);self.s.flush()

    def close_at_capture_end(self,pid,vid,tid,drafts,*,expected_capture_revision,actor,reason,confirmed):
        """Close selected open durations at a confirmed capture boundary, atomically.
        No inference or approval: caller explicitly reviews the endpoint and drafts.
        """
        from src.database.models import Track,DesktopTrackCapture
        from src.annotation import SelectionContext,EventKind,ManualEventRequest
        actor,reason=_approval(confirmed,actor,reason)
        drafts=tuple(drafts)
        if not drafts or len(drafts)>100 or not all(isinstance(d,DurationDraft) and d.key[:2]==(pid,vid) and d.selection.track_id==tid and d.actor==actor for d in drafts):
            raise ValueError("Select 1–100 drafts for one captured track/researcher")
        if len({d.draft_id for d in drafts})!=len(drafts):raise ValueError("Duplicate draft")
        service=ManualEventService(self.s)
        with self.s.begin_nested():
            service.revisions._serialize(vid)
            track=self.s.scalar(select(Track).where(Track.id==tid,Track.video_id==vid,Track.is_active.is_(True)).with_for_update().execution_options(populate_existing=True))
            capture=self.s.scalar(select(DesktopTrackCapture).where(DesktopTrackCapture.track_id==tid).with_for_update().execution_options(populate_existing=True))
            if track is None or capture is None or capture.end_frame is None or capture.capture_revision!=expected_capture_revision:
                raise ValueError("Track is not finished or its boundary changed; reload")
            if capture.end_frame!=capture.last_observed_frame:
                raise ValueError("End is unobserved; review and close individual behaviours at verified frames instead")
            end=track.end_time
            token=service.selection.catalog(SelectionContext(pid,vid,end),video_only=True).select_track(tid)
            result=[]
            for draft in drafts:
                start,finish=draft.finish(token,draft.category,end,actor)
                if start<track.start_time:raise ValueError("Draft starts before corrected track")
                result.append(service.save(ManualEventRequest(token,draft.category,EventKind.DURATION,start,finish,actor,
                    reason+f" [Confirmed track capture boundary: frame {capture.end_frame}, {capture.end_reason}.]")))
                self.consume(draft)
            return tuple(result)
