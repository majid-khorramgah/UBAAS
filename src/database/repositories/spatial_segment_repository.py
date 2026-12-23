"""Scoped catalogue and validation for logical temporal/spatial windows."""
from sqlalchemy import select
from src.annotation.segment_association import SegmentWindow, validate_interval
from src.annotation.domain import BehaviourDomainError, _id
from src.database.models import SpatialSegment, Video


def segment_window(row) -> SegmentWindow:
    return SegmentWindow(row.id, row.video_id, row.start_time, row.end_time,
                         row.location_name, row.city, row.country)


class SpatialSegmentRepository:
    def __init__(self, session):
        self.session = session

    def list_for_video(self, video_id):
        return list(self.session.scalars(select(SpatialSegment).where(
            SpatialSegment.video_id == video_id).order_by(
            SpatialSegment.start_time, SpatialSegment.end_time, SpatialSegment.id)
            .execution_options(populate_existing=True)))

    def lock(self, segment_id):
        return self.session.scalar(select(SpatialSegment).where(
            SpatialSegment.id == segment_id).with_for_update().execution_options(populate_existing=True))

    def validate_link(self, segment_id, video_id, project_id, start, end):
        """Explicit links preserve legacy inclusive point endpoints."""
        if segment_id is None:
            return None
        _id(segment_id, "segment ID")
        validate_interval(start, end)
        row = self.lock(segment_id)
        if row is None:
            raise LookupError(f"Spatial segment {segment_id} does not exist.")
        if row.video_id != video_id or self.session.scalar(
                select(Video.project_id).where(Video.id == video_id)) != project_id:
            raise BehaviourDomainError("Spatial segment must belong to the selected project/video.")
        if not segment_window(row).contains(start, end, explicit=True):
            raise BehaviourDomainError("Annotation must be within the spatial segment interval.")
        return row
