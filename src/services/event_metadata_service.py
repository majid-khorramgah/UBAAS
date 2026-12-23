"""Detached current metadata catalogue and audited metadata-only correction."""
from src.annotation import (EventMetadataSnapshot, EventEditTarget, MetadataEdit,
                            ValidationStatus, filter_confidence, ConfidenceFilter)
from src.services.manual_event_service import ManualEventService
from src.services.exceptions import InvalidAnnotationError


def metadata_snapshot(entry):
    s=entry.after
    return EventMetadataSnapshot(EventEditTarget(s["project_id"],s["video_id"],entry.event_id,entry.revision),
        (s["ethogram_snapshot"] or {}).get("code") or "UNKNOWN",s["start_time"],s["end_time"],
        ValidationStatus(s["validation_status"]),s["notes"],s["confidence"])


class EventMetadataService:
    def __init__(self,session):
        self.manual=ManualEventService(session)

    def list(self,project_id,video_id,*,mode=ConfidenceFilter.ALL,threshold=.5):
        return filter_confidence(tuple(metadata_snapshot(e) for e in self.manual.events(project_id,video_id)),mode,threshold)

    def current(self,project_id,video_id,event_id):
        return metadata_snapshot(self.manual.revisions.current(project_id,video_id,event_id))

    def history(self,project_id,video_id,event_id):
        """Append-only full journal; metadata-only edits use existing correct action."""
        return self.manual.revisions.history(project_id,video_id,event_id)

    def save(self,edit):
        if not isinstance(edit,MetadataEdit):raise InvalidAnnotationError("Expected metadata edit")
        return self.manual.revisions.correct_metadata(edit)
