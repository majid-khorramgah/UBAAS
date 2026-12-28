
import math

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from src.annotation.operational import validate_operational_event
from src.annotation.domain import BehaviourDomainError
from src.database.models import BehaviouralEvent, BehaviourCategory, EventSubject, Subject, Video
from src.database.repositories.track_repository import TrackRepository
from src.database.repositories.spatial_segment_repository import SpatialSegmentRepository


class BehaviouralEventRepository:
    """Database operations for behavioural events."""

    def __init__(self, session: Session):
        self.session = session

    def _validate_track_interval(self, track_id, video_id, start_time, end_time, *, project_id, subject_id):
        if track_id is None:
            return
        track = TrackRepository(self.session).lock_track(track_id)
        if track is None:
            # Preserve existing FK error behavior for nonexistent Track IDs.
            return
        if not track.is_active:
            raise ValueError("Archived tracks cannot be used for new or changed event links.")
        if track.video_id != video_id:
            raise ValueError("Event and track must belong to the same video.")
        if self.session.scalar(select(Video.project_id).where(Video.id == video_id)) != project_id:
            raise ValueError("Event and track must belong to the same project.")
        if subject_id is not None:
            if track.subject_id is not None and track.subject_id != subject_id:
                raise ValueError("Event subject conflicts with the assigned track subject.")
            subject_project = self.session.scalar(select(Subject.project_id).where(Subject.id == subject_id))
            if subject_project is not None and subject_project != project_id:
                raise ValueError("Event subject must belong to the same project.")
        try:
            valid = all(type(x) in (int, float) and math.isfinite(x)
                        for x in (start_time, end_time, track.start_time, track.end_time))
        except (OverflowError, ValueError):
            valid = False
        if (not valid or start_time < 0 or end_time < start_time
                or start_time < track.start_time or end_time > track.end_time):
            raise ValueError("Event must be within the finite track interval.")

    def _ethogram_snapshot(self, category_id, project_id):
        category = self.session.scalar(select(BehaviourCategory).where(
            BehaviourCategory.id == category_id).with_for_update().execution_options(populate_existing=True))
        if category is None:
            return None  # Existing FK validation remains authoritative.
        if category.project_id != project_id or not category.is_active:
            raise ValueError("Invalid or inactive behaviour category")
        snapshot = {key: getattr(category, key) for key in (
            "code", "name", "definition", "dimension", "exclusive_group", "color",
            "shortcut", "is_active", "definition_version")}
        for name,default in (("parent_code",None),("event_kind","any"),("alternate_shortcuts",[]),("custom_fields",{})):
            value=getattr(category,name)
            if value!=default:snapshot[name]=value
        if category.operational_profile is not None:
            snapshot["operational_profile"] = category.operational_profile
        return snapshot

    def create(
        self,
        project_id: int,
        video_id: int,
        behaviour_category_id: int,
        start_time: float,
        end_time: float,
        segment_id: int | None = None,
        subject_id: int | None = None,
        track_id: int | None = None,
        confidence: float | None = None,
        validation_status: str = "pending",
        notes: str | None = None,
        *,
        is_multi_subject: bool = False,
        operational_evidence=None,
    ) -> BehaviouralEvent:

        self._validate_track_interval(track_id, video_id, start_time, end_time,
                                      project_id=project_id, subject_id=subject_id)
        SpatialSegmentRepository(self.session).validate_link(segment_id, video_id, project_id, start_time, end_time)
        if type(is_multi_subject) is not bool:
            raise BehaviourDomainError("Invalid shared event marker")
        if is_multi_subject and (subject_id is not None or track_id is not None):
            raise BehaviourDomainError("Shared event cannot have a primary subject or track")
        snapshot = self._ethogram_snapshot(behaviour_category_id, project_id)
        from src.annotation.ethogram_extensions import validate_kind
        validate_kind((snapshot or {}).get("event_kind","any"),start_time,end_time)
        validate_operational_event((snapshot or {}).get("operational_profile"), operational_evidence,
                                   is_multi_subject=is_multi_subject, start_time=start_time, end_time=end_time)
        if operational_evidence is not None:
            snapshot["operational_evidence"] = operational_evidence.to_record()
        event = BehaviouralEvent(
            project_id=project_id,
            video_id=video_id,
            behaviour_category_id=behaviour_category_id,
            ethogram_snapshot=snapshot,
            is_multi_subject=is_multi_subject,
            start_time=start_time,
            end_time=end_time,
            segment_id=segment_id,
            subject_id=subject_id,
            track_id=track_id,
            confidence=confidence,
            validation_status=validation_status,
            notes=notes,
        )

        self.session.add(event)
        self.session.flush()

        return event

    def get_by_id(
        self,
        event_id: int,
    ) -> BehaviouralEvent | None:

        statement = select(BehaviouralEvent).where(
            BehaviouralEvent.id == event_id
        )

        return self.session.scalar(statement)

    def get_by_video(
        self,
        video_id: int,
    ) -> list[BehaviouralEvent]:

        statement = (
            select(BehaviouralEvent)
            .where(BehaviouralEvent.video_id == video_id)
            .order_by(BehaviouralEvent.start_time)
        )

        return list(self.session.scalars(statement).all())

    def get_by_segment(self, project_id: int, video_id: int, segment_id: int | None):
        """One event row each; None selects unassigned events in this scope."""
        statement = (select(BehaviouralEvent).where(
            BehaviouralEvent.project_id == project_id, BehaviouralEvent.video_id == video_id,
            BehaviouralEvent.segment_id == segment_id)
            .order_by(BehaviouralEvent.start_time, BehaviouralEvent.id)
            .execution_options(populate_existing=True))
        return list(self.session.scalars(statement))

    def get_by_subject(
        self,
        subject_id: int,
    ) -> list[BehaviouralEvent]:

        statement = (
            select(BehaviouralEvent)
            .where(or_(
                BehaviouralEvent.subject_id == subject_id,
                BehaviouralEvent.id.in_(select(EventSubject.event_id).where(
                    EventSubject.subject_id == subject_id)),
            ))
            .order_by(BehaviouralEvent.start_time, BehaviouralEvent.id)
        )

        return list(self.session.scalars(statement).all())

    def get_by_status(
        self,
        project_id: int,
        validation_status: str,
    ) -> list[BehaviouralEvent]:

        statement = (
            select(BehaviouralEvent)
            .where(
                BehaviouralEvent.project_id == project_id,
                BehaviouralEvent.validation_status == validation_status,
            )
            .order_by(BehaviouralEvent.start_time)
        )

        return list(self.session.scalars(statement).all())

    def _lock_event_for_change(self, event_id, *, target_track_id=None):
        """Track(s) in ascending ID order, then event; reject stale observed link.

        The split/merge service locks source Tracks before moving their events.
        Re-read the event under lock after acquiring Track locks so a concurrent
        topology change cannot cause an edit to silently target a replacement.
        """
        observed = self.session.execute(select(BehaviouralEvent.track_id).where(
            BehaviouralEvent.id == event_id)).one_or_none()
        if observed is None:
            return None
        old_track_id = observed[0]
        repo = TrackRepository(self.session)
        track_ids = {v for v in (old_track_id, target_track_id) if v is not None}
        for tid in sorted(track_ids):
            repo.lock_track(tid)
        event = self.session.scalar(select(BehaviouralEvent).where(
            BehaviouralEvent.id == event_id
        ).with_for_update().execution_options(populate_existing=True))
        if event is not None and event.track_id != old_track_id:
            raise ValueError("Event track link changed; reload before editing.")
        return event

    def update(
        self,
        event_id: int,
        **fields,
    ) -> BehaviouralEvent | None:

        allowed_fields = {
            "behaviour_category_id",
            "start_time",
            "end_time",
            "segment_id",
            "subject_id",
            "track_id",
            "confidence",
            "validation_status",
            "notes",
        }

        for field in fields:
            if field not in allowed_fields:
                raise ValueError(f"Field '{field}' cannot be updated.")

        event = self._lock_event_for_change(event_id, target_track_id=fields.get("track_id"))
        if event is None:
            return None

        # Membership, category and timing changes need a group-aware revision
        # operation (future stage); legacy review and notes remain available.
        if event.is_multi_subject and any(
            field not in {"validation_status", "notes"}
            and value != getattr(event, field)
            for field, value in fields.items()
        ):
            raise ValueError("Shared event requires a group-aware edit operation.")

        if any(field in fields and fields[field] != getattr(event, field)
               for field in ("track_id", "subject_id", "start_time", "end_time")):
            self._validate_track_interval(
                fields.get("track_id", event.track_id), event.video_id,
                fields.get("start_time", event.start_time), fields.get("end_time", event.end_time),
                project_id=event.project_id, subject_id=fields.get("subject_id", event.subject_id),
            )
        if any(field in fields and fields[field] != getattr(event, field)
               for field in ("segment_id", "start_time", "end_time")):
            new_segment = fields.get("segment_id", event.segment_id)
            if (event.segment_id is not None or new_segment is not None) and event.validation_status != "pending":
                raise ValueError("Reviewed event segment requires a revision")
            SpatialSegmentRepository(self.session).validate_link(
                new_segment, event.video_id, event.project_id,
                fields.get("start_time", event.start_time), fields.get("end_time", event.end_time))
        if "behaviour_category_id" in fields and fields["behaviour_category_id"] != event.behaviour_category_id:
            snapshot = self._ethogram_snapshot(fields["behaviour_category_id"], event.project_id)
            validate_operational_event((snapshot or {}).get("operational_profile"), None,
                                       is_multi_subject=False, start_time=fields.get("start_time", event.start_time),
                                       end_time=fields.get("end_time", event.end_time))
            event.ethogram_snapshot = snapshot
        from src.annotation.ethogram_extensions import validate_kind
        validate_kind((event.ethogram_snapshot or {}).get("event_kind","any"),fields.get("start_time",event.start_time),fields.get("end_time",event.end_time))
        for field, value in fields.items():
            setattr(event, field, value)

        self.session.flush()

        return event

    def delete(self, event_id: int) -> bool:

        event = self._lock_event_for_change(event_id)

        if event is None:
            return False

        self.session.delete(event)
        self.session.flush()

        return True
