"""Adapter to the existing annotation service; caller owns transaction."""
from src.annotation import BehaviourEventDraft, BehaviourEventSnapshot, ValidationStatus
from src.database.models import Video
from src.services.annotation_service import AnnotationService
from src.services.exceptions import EntityNotFoundError, InvalidAnnotationError


class BehaviourDomainService:
    def __init__(self, session):
        self.session = session
        self.annotations = AnnotationService(session)

    def submit(self, draft: BehaviourEventDraft, *, auto_associate_segment=True) -> BehaviourEventSnapshot:
        fields = {} if auto_associate_segment is True else {"auto_associate_segment": auto_associate_segment}
        return self._submit(draft, **fields)

    def _submit_shared(self, draft: BehaviourEventDraft, evidence, *, auto_associate_segment=True) -> BehaviourEventSnapshot:
        return self._submit(draft, _shared_event=True, _operational_evidence=evidence,
                            auto_associate_segment=auto_associate_segment)

    def _submit(self, draft: BehaviourEventDraft, **shared_fields) -> BehaviourEventSnapshot:
        if not isinstance(draft, BehaviourEventDraft):
            raise InvalidAnnotationError('Expected BehaviourEventDraft')
        video = self.session.get(Video, draft.video_id)
        if video is None:
            raise EntityNotFoundError('Video not found')
        if video.project_id != draft.project_id:
            raise InvalidAnnotationError('Video outside project')
        event = self.annotations.create_event(
            video_id=draft.video_id, behaviour_category_id=draft.behaviour_category_id,
            start_time=draft.start_time, end_time=draft.end_time,
            subject_id=draft.subject_id, track_id=draft.track_id,
            segment_id=draft.segment_id, confidence=draft.confidence, notes=draft.notes, **shared_fields)
        return snapshot_event(event)


def snapshot_event(event) -> BehaviourEventSnapshot:
    return BehaviourEventSnapshot(event.id, BehaviourEventDraft(
        project_id=event.project_id, video_id=event.video_id,
        behaviour_category_id=event.behaviour_category_id,
        start_time=event.start_time, end_time=event.end_time,
        subject_id=event.subject_id, track_id=event.track_id,
        segment_id=event.segment_id, confidence=event.confidence, notes=event.notes),
        ValidationStatus(event.validation_status))
