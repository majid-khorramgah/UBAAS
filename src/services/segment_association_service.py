"""Researcher-controlled association, with caller-owned transactions."""
from sqlalchemy import select, func
from src.annotation.segment_association import (
    SegmentWindow, SegmentLinkSnapshot, resolve_segments, validate_interval,
)
from src.annotation.domain import BehaviourDomainError, _id, _number
from src.database.models import BehaviouralEvent, SpatialSegment, Video
from src.database.repositories.spatial_segment_repository import SpatialSegmentRepository, segment_window
from src.database.repositories.behavioural_event_repository import BehaviouralEventRepository
from src.services.exceptions import EntityNotFoundError, InvalidAnnotationError


class SegmentAssociationService:
    def __init__(self, session):
        self.session = session
        self.segments = SpatialSegmentRepository(session)

    def _video(self, project_id, video_id):
        _id(project_id, "project ID")
        _id(video_id, "video ID")
        video = self.session.scalar(select(Video).where(Video.id == video_id,
            Video.project_id == project_id).execution_options(populate_existing=True))
        if video is None:
            raise EntityNotFoundError("Video not found in this project")
        return video

    @staticmethod
    def _within_video(video, start, end, *, positive=False):
        try:
            validate_interval(start, end, positive=positive)
            _number(video.duration, "video duration")
            if end > video.duration:
                raise BehaviourDomainError("Interval exceeds video duration")
        except BehaviourDomainError as exc:
            raise InvalidAnnotationError(str(exc)) from exc

    def list_segments(self, project_id, video_id):
        self._video(project_id, video_id)
        return tuple(segment_window(row) for row in self.segments.list_for_video(video_id))

    def resolve(self, project_id, video_id, start_time, end_time):
        """Read-only suggestion based on the observed catalogue snapshot."""
        video = self._video(project_id, video_id)
        self._within_video(video, start_time, end_time)
        return resolve_segments(video_id, start_time, end_time,
            (segment_window(row) for row in self.segments.list_for_video(video_id)))

    def create_segment(self, project_id, video_id, location_name, start_time, end_time, *,
                       city=None, country=None, description=None, notes=None):
        video = self._video(project_id, video_id)
        self._within_video(video, start_time, end_time, positive=True)
        SegmentWindow(1, video_id, start_time, end_time, location_name, city, country)
        row = SpatialSegment(video_id=video_id, location_name=location_name, start_time=start_time,
                             end_time=end_time, city=city, country=country, description=description, notes=notes)
        self.session.add(row)
        self.session.flush()
        return segment_window(row)

    def update_segment(self, project_id, video_id, segment_id, **fields):
        """Edit catalogue metadata/bounds only if all existing links remain valid."""
        video = self._video(project_id, video_id)
        _id(segment_id, "segment ID")
        allowed = {"location_name", "start_time", "end_time", "city", "country", "description", "notes"}
        if set(fields) - allowed:
            raise InvalidAnnotationError("Invalid segment edit field")
        row = self.segments.lock(segment_id)
        if row is None or row.video_id != video_id:
            raise EntityNotFoundError("Segment not found in this video")
        candidate = {key: fields.get(key, getattr(row, key)) for key in
                     ("location_name", "start_time", "end_time", "city", "country")}
        window = SegmentWindow(row.id, video_id, **candidate)
        self._within_video(video, window.start_time, window.end_time, positive=True)
        # Historical legacy records without captured location cannot be
        # silently reinterpreted as a new location.
        identifying = {"location_name", "city", "country", "start_time", "end_time"}
        if any(key in fields and fields[key] != getattr(row, key) for key in identifying):
            stmt = select(BehaviouralEvent.id).where(BehaviouralEvent.segment_id == row.id,
                BehaviouralEvent.segment_snapshot.is_(None)).limit(1)
            if self.session.scalar(stmt) is not None:
                raise InvalidAnnotationError("Legacy linked events lack segment snapshots; preserve their original segment")
        stmt = select(BehaviouralEvent.id).where(
            BehaviouralEvent.segment_id == row.id,
            (BehaviouralEvent.start_time < window.start_time) | (BehaviouralEvent.end_time > window.end_time)
        ).limit(1)
        if self.session.scalar(stmt) is not None:
            raise InvalidAnnotationError("Segment edit would exclude an existing event")
        for key, value in fields.items():
            setattr(row, key, value)
        self.session.flush()
        return segment_window(row)

    def delete_segment(self, project_id, video_id, segment_id):
        self._video(project_id, video_id)
        _id(segment_id, "segment ID")
        row = self.segments.lock(segment_id)
        if row is None or row.video_id != video_id:
            raise EntityNotFoundError("Segment not found in this video")
        if self.session.scalar(select(func.count()).select_from(BehaviouralEvent).where(
                BehaviouralEvent.segment_id == row.id)):
            raise InvalidAnnotationError("Cannot delete a segment linked to behavioural events")
        self.session.delete(row)
        self.session.flush()

    @staticmethod
    def _snapshot(event):
        value = event.segment_snapshot
        recorded = SegmentWindow(**value) if value is not None else None
        return SegmentLinkSnapshot(event.id, event.project_id, event.video_id, event.segment_id, recorded)

    def get_link(self, project_id, video_id, event_id):
        self._video(project_id, video_id)
        _id(event_id, "event ID")
        row = self.session.scalar(select(BehaviouralEvent).where(BehaviouralEvent.id == event_id,
            BehaviouralEvent.project_id == project_id, BehaviouralEvent.video_id == video_id)
            .execution_options(populate_existing=True))
        if row is None:
            raise EntityNotFoundError("Event not found in this project/video")
        return self._snapshot(row)

    def associate(self, project_id, video_id, event_id, segment_id):
        """Set or clear one pending link, including shared events; no retiming."""
        self._video(project_id, video_id)
        _id(event_id, "event ID")
        _id(segment_id, "segment ID", optional=True)
        event = BehaviouralEventRepository(self.session)._lock_event_for_change(event_id)
        if event is None or (event.project_id, event.video_id) != (project_id, video_id):
            raise EntityNotFoundError("Event not found in this project/video")
        if event.segment_id == segment_id:
            return self._snapshot(event)
        if event.validation_status != "pending":
            raise InvalidAnnotationError("Reviewed event segment is immutable; revision required")
        try:
            self.segments.validate_link(segment_id, video_id, project_id, event.start_time, event.end_time)
        except LookupError as exc:
            raise EntityNotFoundError(str(exc)) from exc
        except BehaviourDomainError as exc:
            raise InvalidAnnotationError(str(exc)) from exc
        event.segment_id = segment_id
        self.session.flush()
        self.session.refresh(event, attribute_names=["segment_snapshot"])
        return self._snapshot(event)

    def list_event_links(self, project_id, video_id, segment_id=None):
        """None lists unassigned events; explicit segment lists its linked events."""
        self._video(project_id, video_id)
        if segment_id is not None:
            _id(segment_id, "segment ID")
            row = self.session.get(SpatialSegment, segment_id)
            if row is None or row.video_id != video_id:
                raise EntityNotFoundError("Segment not found in this video")
        rows = BehaviouralEventRepository(self.session).get_by_segment(project_id, video_id, segment_id)
        return tuple(self._snapshot(event) for event in rows)
