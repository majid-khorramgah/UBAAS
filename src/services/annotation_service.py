
import math

from sqlalchemy.orm import Session

from src.database.models import (
    Video,
    Subject,
    Track,
    BehaviourCategory,
    SpatialSegment,
)

from src.database.repositories import (
    BehaviourCategoryRepository,
    BehaviouralEventRepository,
    SubjectRepository,
    TrackRepository,
)

from src.services.exceptions import (
    EntityNotFoundError,
    InvalidAnnotationError,
)


class AnnotationService:
    """
    Business logic for behavioural annotation.

    All database operations are performed through repositories,
    except read-only checks for related entities.
    """

    VALID_STATUSES = {
        "pending",
        "approved",
        "rejected",
    }

    def __init__(self, session: Session):
        self.session = session

        self.category_repository = BehaviourCategoryRepository(session)
        self.event_repository = BehaviouralEventRepository(session)
        self.subject_repository = SubjectRepository(session)
        self.track_repository = TrackRepository(session)

    @staticmethod
    def _validate_time(
        start_time: float,
        end_time: float,
        video_duration: float,
    ) -> None:
        values = (start_time, end_time, video_duration)

        if not all(
            isinstance(value, (int, float))
            and not isinstance(value, bool)
            and math.isfinite(value)
            for value in values
        ):
            raise InvalidAnnotationError(
                "Times must be finite numeric values."
            )

        if start_time < 0:
            raise InvalidAnnotationError(
                "Start time cannot be negative."
            )

        if end_time < start_time:
            raise InvalidAnnotationError(
                "End time cannot be earlier than start time."
            )

        if end_time > video_duration:
            raise InvalidAnnotationError(
                "Annotation exceeds video duration."
            )

    @staticmethod
    def _validate_confidence(
        confidence: float | None,
    ) -> None:
        if confidence is None:
            return

        if (
            isinstance(confidence, bool)
            or not isinstance(confidence, (int, float))
            or not math.isfinite(confidence)
            or not 0 <= confidence <= 1
        ):
            raise InvalidAnnotationError(
                "Confidence must be a number between 0 and 1."
            )

    def create_event(
        self,
        video_id: int,
        behaviour_category_id: int,
        start_time: float,
        end_time: float,
        subject_id: int | None = None,
        track_id: int | None = None,
        segment_id: int | None = None,
        confidence: float | None = None,
        notes: str | None = None,
    ):
        """
        Create a new behavioural event.

        New events always start with 'pending' status.
        Researcher approval must be performed separately.
        """

        # 1. Validate video
        video = self.session.get(Video, video_id)

        if video is None:
            raise EntityNotFoundError(
                f"Video {video_id} does not exist."
            )

        # 2. Validate behaviour category
        category = self.category_repository.get_by_id(
            behaviour_category_id
        )

        if category is None:
            raise EntityNotFoundError(
                f"Behaviour category {behaviour_category_id} "
                "does not exist."
            )

        if category.project_id != video.project_id:
            raise InvalidAnnotationError(
                "Behaviour category and video must belong "
                "to the same project."
            )

        if not category.is_active:
            raise InvalidAnnotationError(
                "Inactive behaviour categories cannot be used "
                "for new annotations."
            )

        # 3. Validate time interval
        self._validate_time(
            start_time,
            end_time,
            video.duration,
        )

        # 4. Validate confidence
        self._validate_confidence(confidence)

        # 5. Validate subject
        subject = None

        if subject_id is not None:
            subject = self.subject_repository.lock_subject(subject_id)

            if subject is None:
                raise EntityNotFoundError(
                    f"Subject {subject_id} does not exist."
                )

            if subject.project_id != video.project_id:
                raise InvalidAnnotationError(
                    "Subject and video must belong "
                    "to the same project."
                )
            if not subject.is_active:
                raise InvalidAnnotationError(
                    "Archived subjects cannot be used for new annotations."
                )

        # 6. Validate track
        track = None

        if track_id is not None:
            track = self.track_repository.get_by_id(track_id)

            if track is None:
                raise EntityNotFoundError(
                    f"Track {track_id} does not exist."
                )

            if track.video_id != video.id:
                raise InvalidAnnotationError(
                    "Track must belong to the selected video."
                )

            # Annotation must be inside the track interval.
            if (
                start_time < track.start_time
                or end_time > track.end_time
            ):
                raise InvalidAnnotationError(
                    "Annotation must be within the track interval."
                )

            # Validate the subject already assigned to this track.
            if track.subject_id is not None:
                if subject_id is not None and track.subject_id != subject_id:
                    raise InvalidAnnotationError(
                        "Track is already assigned to another subject."
                    )
                track_subject = (
                    self.subject_repository.lock_subject(
                        track.subject_id
                    )
                )

                if track_subject is None:
                    raise EntityNotFoundError(
                        "The subject assigned to this track "
                        "does not exist."
                    )

                if track_subject.project_id != video.project_id:
                    raise InvalidAnnotationError(
                        "Track subject and video must belong "
                        "to the same project."
                    )

                if not track_subject.is_active:
                    raise InvalidAnnotationError(
                        "Archived subjects cannot be used for new annotations."
                    )

                if subject_id is None:
                    subject_id = track.subject_id


        # 7. Validate spatial segment
        if segment_id is not None:
            segment = self.session.get(
                SpatialSegment,
                segment_id,
            )

            if segment is None:
                raise EntityNotFoundError(
                    f"Spatial segment {segment_id} does not exist."
                )

            if segment.video_id != video.id:
                raise InvalidAnnotationError(
                    "Spatial segment must belong to the selected video."
                )

            if (
                start_time < segment.start_time
                or end_time > segment.end_time
            ):
                raise InvalidAnnotationError(
                    "Annotation must be within the spatial segment interval."
                )

        # 8. Create event
        return self.event_repository.create(
            project_id=video.project_id,
            video_id=video.id,
            behaviour_category_id=category.id,
            start_time=start_time,
            end_time=end_time,
            subject_id=subject_id,
            track_id=track_id,
            segment_id=segment_id,
            confidence=confidence,
            validation_status="pending",
            notes=notes,
        )

    def review_event(
        self,
        event_id: int,
        decision: str,
        notes: str | None = None,
    ):
        """
        Approve or reject an annotation by researcher decision.
        """

        if decision not in {"approved", "rejected"}:
            raise InvalidAnnotationError(
                "Decision must be 'approved' or 'rejected'."
            )

        event = self.event_repository.get_by_id(event_id)

        if event is None:
            raise EntityNotFoundError(
                f"Behavioural event {event_id} does not exist."
            )

        if event.validation_status != "pending":
            raise InvalidAnnotationError(
                "Only pending annotations can be reviewed."
            )

        return self.event_repository.update(
            event_id,
            validation_status=decision,
            notes=notes if notes is not None else event.notes,
        )

    def get_approved_events(
        self,
        project_id: int,
    ):
        """
        Return only researcher-approved annotations.
        These can later be used as trusted training labels.
        """

        return self.event_repository.get_by_status(
            project_id=project_id,
            validation_status="approved",
        )
