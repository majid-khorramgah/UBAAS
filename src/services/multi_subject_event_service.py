"""Atomic researcher-authored shared annotations, with caller-owned transactions."""
from itertools import groupby

from sqlalchemy import select
from sqlalchemy.orm import Session

from src.annotation import MultiSubjectEventDraft, MultiSubjectEventSnapshot, OperationalEvidence
from src.annotation.domain import _id
from src.database.models import BehaviouralEvent, EventSubject, Video
from src.database.repositories.subject_repository import SubjectRepository
from src.services.behaviour_domain_service import BehaviourDomainService, snapshot_event
from src.services.exceptions import EntityNotFoundError, InvalidAnnotationError


class MultiSubjectEventService:
    def __init__(self, session: Session):
        self.session = session
        self.domain = BehaviourDomainService(session)
        self.subjects = SubjectRepository(session)

    def submit(self, draft: MultiSubjectEventDraft, *, auto_associate_segment=True) -> MultiSubjectEventSnapshot:
        """Create one pending event and all member rows, or none.

        Caller owns commit/rollback. The savepoint ensures membership failure
        cannot leave an ordinary, unattributed event if the caller catches it.
        """
        if not isinstance(draft, MultiSubjectEventDraft):
            raise InvalidAnnotationError("Expected MultiSubjectEventDraft")
        event = draft.event
        with self.session.begin_nested():
            # Check scope before locking any participant in an unrelated project.
            video = self.session.get(Video, event.video_id)
            if video is None:
                raise EntityNotFoundError("Video not found")
            if video.project_id != event.project_id:
                raise InvalidAnnotationError("Video outside project")
            # Canonical ID order prevents opposite membership-order lock cycles.
            for subject_id in draft.participant_ids:
                subject = self.subjects.lock_subject(subject_id, project_id=event.project_id)
                if subject is None:
                    raise EntityNotFoundError("Participant not found in this project")
                if not subject.is_active:
                    raise InvalidAnnotationError("Archived subject cannot join a new event")

            created = self.domain._submit_shared(event, draft.operational_evidence,
                                                 auto_associate_segment=auto_associate_segment)
            row = self.session.get(BehaviouralEvent, created.event_id)
            self.session.add_all([
                EventSubject(event_id=row.id, subject_id=sid, project_id=event.project_id)
                for sid in draft.participant_ids
            ])
            self.session.flush()
            return MultiSubjectEventSnapshot(created, draft.participant_ids, draft.operational_evidence)

    @staticmethod
    def _query(project_id, video_id):
        _id(project_id, "project ID")
        _id(video_id, "video ID")
        return (
            select(BehaviouralEvent, EventSubject.subject_id)
            .join(EventSubject, EventSubject.event_id == BehaviouralEvent.id)
            .where(BehaviouralEvent.project_id == project_id,
                   BehaviouralEvent.video_id == video_id,
                   BehaviouralEvent.is_multi_subject.is_(True))
            .execution_options(populate_existing=True)
        )

    @staticmethod
    def _snapshots(rows) -> tuple[MultiSubjectEventSnapshot, ...]:
        # Rows have a deterministic event order and are read in one SQL snapshot.
        result = []
        for _, group in groupby(rows, key=lambda pair: pair[0].id):
            members = list(group)
            event = members[0][0]
            record = (event.ethogram_snapshot or {}).get("operational_evidence")
            evidence = OperationalEvidence.from_record(record) if record is not None else None
            result.append(MultiSubjectEventSnapshot(
                snapshot_event(event), tuple(pair[1] for pair in members), evidence))
        return tuple(result)

    def get(self, project_id: int, video_id: int, event_id: int) -> MultiSubjectEventSnapshot:
        _id(event_id, "event ID")
        statement = (self._query(project_id, video_id)
                     .where(BehaviouralEvent.id == event_id)
                     .order_by(EventSubject.subject_id))
        results = self._snapshots(self.session.execute(statement))
        if not results:
            raise EntityNotFoundError("Multi-subject event not found in this project/video")
        return results[0]

    def list_for_video(self, project_id: int, video_id: int) -> tuple[MultiSubjectEventSnapshot, ...]:
        """Shared events ordered by time and event ID for a video timeline."""
        statement = (self._query(project_id, video_id)
                     .order_by(BehaviouralEvent.start_time, BehaviouralEvent.id,
                               EventSubject.subject_id))
        return self._snapshots(self.session.execute(statement))

    def list_for_segment(self, project_id: int, video_id: int,
                         segment_id: int | None) -> tuple[MultiSubjectEventSnapshot, ...]:
        """Shared events for the selected segment, with complete membership."""
        _id(segment_id, "segment ID", optional=True)
        statement = (self._query(project_id, video_id)
                     .where(BehaviouralEvent.segment_id == segment_id)
                     .order_by(BehaviouralEvent.start_time, BehaviouralEvent.id,
                               EventSubject.subject_id))
        return self._snapshots(self.session.execute(statement))

    def list_for_subject(self, project_id: int, video_id: int,
                         subject_id: int) -> tuple[MultiSubjectEventSnapshot, ...]:
        """Every shared event for the participant, with the full membership."""
        _id(subject_id, "subject ID")
        member_event_ids = select(EventSubject.event_id).where(
            EventSubject.subject_id == subject_id, EventSubject.project_id == project_id)
        statement = (self._query(project_id, video_id)
                     .where(BehaviouralEvent.id.in_(member_event_ids))
                     .order_by(BehaviouralEvent.start_time, BehaviouralEvent.id,
                               EventSubject.subject_id))
        return self._snapshots(self.session.execute(statement))
