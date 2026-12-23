"""Managed timeline reads and audited time-only corrections."""
from sqlalchemy import select
from src.annotation import (TimelineEvent, TimelineSnapshot, TimelineEdit, TimelineSegmentPolicy,
    edited_interval, EventEditTarget, SelectionContext, ValidationStatus, ManualEventRequest,
    OperationalEvidence)
from src.database.models import BehaviourCategory
from src.services.manual_event_service import ManualEventService, _choice, StaleEventCategory
from src.services.behaviour_revision_service import StaleBehaviourRevision
from src.services.exceptions import InvalidAnnotationError


def _projection(entry):
    s=entry.after
    definition=s["ethogram_snapshot"] or {}
    return TimelineEvent(EventEditTarget(s["project_id"],s["video_id"],entry.event_id,entry.revision),
        s["start_time"],s["end_time"],definition.get("code") or "UNKNOWN",
        ValidationStatus(s["validation_status"]),s["subject_id"],s["track_id"],
        tuple(s["participant_ids"]),definition.get("color") or "#527a9a",
        bool(definition.get("operational_profile")))


class TimelineService:
    def __init__(self,session):
        self.session=session
        self.manual=ManualEventService(session)

    def snapshot(self,project_id,video_id):
        video=self.manual.selection._video(SelectionContext(project_id,video_id,0))
        return TimelineSnapshot(project_id,video_id,video.duration,
            tuple(_projection(e) for e in self.manual.events(project_id,video_id)))

    def apply(self,request):
        """One atomic pending correction, preserving identity and category semantics.
        Caller commits; a changed definition or assignment requires full editor review."""
        if not isinstance(request,TimelineEdit):
            raise InvalidAnnotationError("Expected timeline edit")
        t=request.target
        revisions=self.manual.revisions
        with self.session.begin_nested():
            revisions._serialize(t.video_id)
            entry=revisions.current(t.project_id,t.video_id,t.event_id)
            if entry.revision!=t.expected_revision:
                raise StaleBehaviourRevision("Stale timeline revision; reload")
            state=entry.after
            event=_projection(entry)
            video=self.manual.selection._video(SelectionContext(t.project_id,t.video_id,0))
            a,b=edited_interval(event,request.operation,request.timestamp,video.duration)
            if event.operational and not request.evidence_reconfirmed:
                raise InvalidAnnotationError("Reconfirm observed operational evidence for the revised interval")
            catalog=self.manual.selection.catalog(SelectionContext(t.project_id,t.video_id,a))
            if event.participants:
                token=catalog.select_participants(event.participants)
            elif event.track_id is not None:
                token=catalog.select_track(event.track_id)
                if token.subject_id!=event.subject_id:
                    raise InvalidAnnotationError("Track assignment changed; use full event editor")
            elif event.subject_id is not None:
                token=catalog.select_subject(event.subject_id)
            else:
                raise InvalidAnnotationError("Unassigned managed event requires the full event editor")
            # Selection -> category locks, matching the manual writer's order.
            self.manual.selection.resolve(token,start_time=a,end_time=b,for_write=True)
            row=self.session.scalar(select(BehaviourCategory).where(
                BehaviourCategory.id==state["behaviour_category_id"],
                BehaviourCategory.project_id==t.project_id).with_for_update().execution_options(populate_existing=True))
            saved_definition=dict(state["ethogram_snapshot"] or {})
            record=saved_definition.pop("operational_evidence",None)
            if row is None or not row.is_active:
                raise StaleEventCategory("Category unavailable; use full event editor")
            current_definition=revisions.repo._ethogram_snapshot(row.id,t.project_id)
            if current_definition!=saved_definition:
                raise StaleEventCategory("Definition changed; use full event editor")
            evidence=OperationalEvidence.from_record(record) if record is not None else None
            reason=request.reason
            if event.operational:
                reason=reason.strip()+" [Researcher reconfirmed existing operational evidence for revised interval.]"
            result=self.manual.save(ManualEventRequest(token,_choice(row),event.kind,a,b,
                request.actor,reason,segment_id=state["segment_id"] if request.segment_policy is TimelineSegmentPolicy.KEEP else None,
                auto_associate_segment=request.segment_policy is TimelineSegmentPolicy.AUTOMATIC,
                confidence=state["confidence"],notes=state["notes"],evidence=evidence,target=t))
            return result
