"""Transactional researcher-approved geometry for constant-frame-rate video."""
from dataclasses import dataclass
from sqlalchemy import select
from src.database.models import ResearchBoundingBox, BoundingBoxRevision
from src.services.track_service import _integer, _seconds, _video, _REVISION_MAX, TrackService
from src.services.track_edit_service import _approval
from src.database.repositories.track_repository import TrackRepository
from src.services.exceptions import ValidationError, EntityNotFoundError


def validate_geometry(video, track, frame_number, coordinates):
    frame = _integer(frame_number, 'frame number', minimum=0, maximum=_REVISION_MAX)
    fps = _seconds(video.fps, 'video fps')
    duration = _seconds(video.duration, 'video duration')
    if fps <= 0 or not video.width or not video.height:
        raise ValidationError('Known positive video dimensions and fps required.')
    timestamp = frame / fps
    if not (track.start_time <= timestamp <= track.end_time and timestamp < duration):
        raise ValidationError('Frame outside video or Track interval.')
    if not isinstance(coordinates, (tuple, list)) or len(coordinates) != 4:
        raise ValidationError('Expected four XYXY coordinates.')
    x1,y1,x2,y2 = (_seconds(v, 'coordinate') for v in coordinates)
    if not (x1 < x2 <= video.width and y1 < y2 <= video.height):
        raise ValidationError('Invalid box geometry.')
    return timestamp, (x1,y1,x2,y2)


@dataclass(frozen=True)
class BoundingBoxSnapshot:
    box_id: int
    track_id: int
    frame_number: int
    timestamp: float
    coordinates: tuple
    is_active: bool
    revision: int


def _snapshot(row):
    return BoundingBoxSnapshot(row.id,row.track_id,row.frame_number,row.timestamp,
                               (row.x1,row.y1,row.x2,row.y2),row.is_active,row.revision)


class BoundingBoxService:
    def __init__(self, session_factory):
        self._session_factory = session_factory

    @staticmethod
    def _track(session, project_id, video_id, track_id, write=False):
        video = _video(session, project_id, video_id)
        _integer(track_id, 'track ID')
        repo = TrackRepository(session)
        track = repo.lock_track(track_id, video_id=video_id)
        if track is None:
            raise EntityNotFoundError('Track not found in video.')
        if write and (not track.is_active or repo.is_consumed(track_id)):
            raise ValidationError('Track is archived or consumed.')
        return video, track

    @staticmethod
    def _journal(session, row, operation, actor, reason):
        session.add(BoundingBoxRevision(box_id=row.id, revision=row.revision, operation=operation,
                    x1=row.x1,y1=row.y1,x2=row.x2,y2=row.y2,is_active=row.is_active,
                    reviewer_id=actor,reason=reason))
        session.flush()

    def create(self, project_id, video_id, track_id, *, frame_number, coordinates,
               confirmed, reviewer_id, reason):
        actor, reason = _approval(confirmed, reviewer_id, reason)
        with self._session_factory() as session, session.begin():
            video, track = self._track(session, project_id, video_id, track_id, True)
            timestamp, coords = validate_geometry(video, track, frame_number, coordinates)
            if session.scalar(select(ResearchBoundingBox.id).where(ResearchBoundingBox.track_id==track_id,
                              ResearchBoundingBox.frame_number==frame_number)) is not None:
                raise ValidationError('Frame already reserved; correct or restore existing box.')
            row = ResearchBoundingBox(track_id=track_id,frame_number=frame_number,timestamp=timestamp,
                x1=coords[0],y1=coords[1],x2=coords[2],y2=coords[3],is_active=True,revision=1)
            session.add(row)
            TrackService._advance(track)
            session.flush()
            self._journal(session,row,'create',actor,reason)
            return _snapshot(row)

    def change(self, project_id, video_id, track_id, box_id, *, operation, expected_revision,
               confirmed, reviewer_id, reason, coordinates=None):
        actor, reason = _approval(confirmed, reviewer_id, reason)
        _integer(box_id,'box ID',maximum=_REVISION_MAX)
        _integer(expected_revision,'box revision',maximum=_REVISION_MAX)
        if operation not in ('correct','delete','restore') or (operation != 'correct' and coordinates is not None):
            raise ValidationError('Invalid operation or coordinates.')
        with self._session_factory() as session, session.begin():
            video, track = self._track(session,project_id,video_id,track_id,True)
            row = session.scalar(select(ResearchBoundingBox).where(ResearchBoundingBox.id==box_id,
                                 ResearchBoundingBox.track_id==track_id).with_for_update())
            if row is None:
                raise EntityNotFoundError('Box not found in Track.')
            if row.revision != expected_revision or row.revision == _REVISION_MAX:
                raise ValidationError('Stale or exhausted box revision.')
            if row.is_active != (operation != 'restore'):
                raise ValidationError('Invalid box state transition.')
            if operation != 'delete':
                timestamp, coords = validate_geometry(video,track,row.frame_number,
                    coordinates if operation=='correct' else (row.x1,row.y1,row.x2,row.y2))
                if timestamp != row.timestamp:
                    raise ValidationError('Video frame timing changed.')
                row.x1,row.y1,row.x2,row.y2 = coords
            row.is_active = operation != 'delete'
            row.revision += 1
            TrackService._advance(track)
            self._journal(session,row,operation,actor,reason)
            return _snapshot(row)

    def list_boxes(self, project_id, video_id, track_id, *, include_deleted=False, after_frame=-1, limit=100):
        _integer(after_frame,'after frame',minimum=-1,maximum=_REVISION_MAX)
        _integer(limit,'limit',maximum=1000)
        with self._session_factory() as session, session.begin():
            self._track(session,project_id,video_id,track_id)
            query = select(ResearchBoundingBox).where(ResearchBoundingBox.track_id==track_id,
                                                     ResearchBoundingBox.frame_number>after_frame)
            if not include_deleted:
                query=query.where(ResearchBoundingBox.is_active.is_(True))
            return tuple(_snapshot(r) for r in session.scalars(query.order_by(ResearchBoundingBox.frame_number).limit(limit)))

    def history(self, project_id, video_id, track_id, box_id, *, after_revision=0, limit=100):
        _integer(box_id,'box ID',maximum=_REVISION_MAX)
        _integer(after_revision,'after revision',minimum=0,maximum=_REVISION_MAX)
        _integer(limit,'limit',maximum=1000)
        with self._session_factory() as session, session.begin():
            self._track(session,project_id,video_id,track_id)
            if session.scalar(select(ResearchBoundingBox.id).where(ResearchBoundingBox.id==box_id,ResearchBoundingBox.track_id==track_id)) is None:
                raise EntityNotFoundError('Box not found in Track.')
            return tuple(dict(revision=r.revision,operation=r.operation,coordinates=(r.x1,r.y1,r.x2,r.y2),
                              is_active=r.is_active,reviewer_id=r.reviewer_id,reason=r.reason,created_at=r.created_at)
                         for r in session.scalars(select(BoundingBoxRevision).where(BoundingBoxRevision.box_id==box_id,
                             BoundingBoxRevision.revision>after_revision).order_by(BoundingBoxRevision.revision).limit(limit)))
