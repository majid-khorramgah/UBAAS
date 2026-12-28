"""Managed timeline reads and audited time-only corrections."""
from sqlalchemy import select
from src.annotation import (TimelineEvent, TimelineSnapshot, TimelineEdit, TimelineSegmentPolicy,
    edited_interval, EventEditTarget, SelectionContext, ValidationStatus, ManualEventRequest,
    OperationalEvidence)
from src.annotation.timeline_drafts import FinalIntervalEdit, validate_final
from src.database.models import BehaviourCategory,Track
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
            if isinstance(request,FinalIntervalEdit):
                a,b=validate_final(event,request.final_start,request.final_end,video.duration)
            else:
                a,b=edited_interval(event,request.operation,request.timestamp,video.duration)
            if event.track_id is not None:
                track=self.session.scalar(select(Track).where(Track.id==event.track_id,Track.video_id==t.video_id,Track.is_active.is_(True)))
                if track is None:raise InvalidAnnotationError("Track unavailable; reload")
                if not track.start_time<=a<=b<=track.end_time:
                    raise InvalidAnnotationError(f"Attempted {a:g}–{b:g}s outside track {track.start_time:g}–{track.end_time:g}s")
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

    def split(self,target,at,*,actor,reason,confirmed):
        """One original-ID correction + one pending child, atomic and linked by journal reason."""
        from src.annotation.event_partition import split_interval
        from src.annotation import TimelineOperation
        from src.services.behaviour_revision_service import _metadata
        if confirmed is not True:raise InvalidAnnotationError("Explicit partition confirmation required")
        actor,reason=_metadata(actor,reason)
        if not isinstance(target,EventEditTarget):raise InvalidAnnotationError("Choose a managed event")
        if len(reason)>9500:raise InvalidAnnotationError("Reason too long for lineage record")
        with self.session.begin_nested():
            self.manual.revisions._serialize(target.video_id)
            before=self.manual.revisions.current(target.project_id,target.video_id,target.event_id)
            if before.revision!=target.expected_revision:raise StaleBehaviourRevision("Event changed; reload")
            event=_projection(before);left,right=split_interval(event,at)
            state=before.after
            # Existing apply() verifies active definition, track assignment and segment bounds.
            # Both resulting records remain pending; old reviewed history is retained.
            lineage=f" [Partition source event #{target.event_id} revision {target.expected_revision} at {at:.17g}s.]"
            original=self.apply(TimelineEdit(target,TimelineOperation.RESIZE_END,left[1],actor,reason+lineage))
            catalog=self.manual.selection.catalog(SelectionContext(target.project_id,target.video_id,right[0]))
            if event.track_id is not None:
                token=catalog.select_track(event.track_id)
                if token.subject_id!=event.subject_id:raise InvalidAnnotationError("Track assignment changed")
            elif event.subject_id is not None:token=catalog.select_subject(event.subject_id)
            else:raise InvalidAnnotationError("Explicit identity required")
            category=self.session.scalar(select(BehaviourCategory).where(BehaviourCategory.id==state["behaviour_category_id"],BehaviourCategory.project_id==target.project_id))
            if category is None:raise StaleEventCategory("Category unavailable")
            child=self.manual.save(ManualEventRequest(token,_choice(category),event.kind,*right,actor,reason+lineage,
                segment_id=state["segment_id"],auto_associate_segment=False,confidence=state["confidence"],notes=state["notes"]))
            return original,child

    def merge(self,first,second,*,actor,reason,confirmed):
        """Keep first event, mark second as rejected/superseded, retain both histories.
        No inference across gaps or metadata differences; both inputs must be pending.
        """
        from src.annotation.event_partition import merge_interval
        from src.annotation import TimelineOperation
        from src.services.behaviour_revision_service import _metadata
        actor,reason=_metadata(actor,reason)
        if confirmed is not True:raise InvalidAnnotationError("Explicit merge confirmation required")
        if not isinstance(first,EventEditTarget) or not isinstance(second,EventEditTarget) or (first.project_id,first.video_id)!=(second.project_id,second.video_id):
            raise InvalidAnnotationError("Choose two managed events from one video")
        with self.session.begin_nested():
            rev=self.manual.revisions;rev._serialize(first.video_id)
            a,b=(rev.current(t.project_id,t.video_id,t.event_id) for t in (first,second))
            if a.revision!=first.expected_revision or b.revision!=second.expected_revision:
                raise StaleBehaviourRevision("Stale merge preview")
            left,right=merge_interval(_projection(a),_projection(b))
            if (left,right)==(a.after["start_time"],a.after["end_time"]):
                raise InvalidAnnotationError("Choose the contained event as the first event to expand")
            for key in ("behaviour_category_id","ethogram_snapshot","segment_id","confidence","notes"):
                if a.after[key]!=b.after[key]:
                    raise InvalidAnnotationError(f"Different {key}; correct explicitly before merge")
            lineage=f" [Merged #{second.event_id} r{second.expected_revision} into #{first.event_id} r{first.expected_revision}; superseded, not deleted.]"
            reason+=lineage
            # Reuse managed correction semantics and preserve both events' history.
            retired=rev.review(second.project_id,second.video_id,second.event_id,expected_revision=second.expected_revision,decision="rejected",actor=actor,reason=reason)
            current=first;result=a
            if left<a.after["start_time"]:
                result=self.apply(TimelineEdit(current,TimelineOperation.RESIZE_START,left,actor,reason))
                current=EventEditTarget(first.project_id,first.video_id,first.event_id,result.revision)
            if right>a.after["end_time"]:
                result=self.apply(TimelineEdit(current,TimelineOperation.RESIZE_END,right,actor,reason))
            return result,retired

    def apply_many(self,requests):
        """One outer savepoint: stale or invalid second edit rolls back earlier edits."""
        requests=tuple(requests)
        if not requests or len(requests)>100 or not all(isinstance(r,TimelineEdit) for r in requests):
            raise InvalidAnnotationError("Select 1–100 explicit timeline edits")
        first=requests[0]
        if len({r.target.event_id for r in requests})!=len(requests) or any(
            (r.target.project_id,r.target.video_id,r.actor)!=(first.target.project_id,first.target.video_id,first.actor) for r in requests):
            raise InvalidAnnotationError("Batch requires one scope/researcher and distinct events")
        with self.session.begin_nested():
            self.manual.revisions._serialize(first.target.video_id)
            for request in requests:
                t=request.target
                current=self.manual.revisions.current(t.project_id,t.video_id,t.event_id)
                if current.revision!=t.expected_revision:raise StaleBehaviourRevision("Stale batch; reload")
            return tuple(self.apply(r) for r in sorted(requests,key=lambda r:r.target.event_id))
