"""Persistent per-box undo/redo, using compensating audit revisions."""
from sqlalchemy import select
from src.database.models import ResearchBoundingBox, BoundingBoxRevision
from src.services.bounding_box_service import BoundingBoxService, validate_geometry, _snapshot
from src.services.track_service import TrackService, _integer, _REVISION_MAX
from src.services.track_edit_service import _approval
from src.services.exceptions import ValidationError, EntityNotFoundError


def replay_history(rows):
    """Return current state and undo/redo stacks; reject inconsistent journals."""
    undo, redo = [], []
    current = None
    for number, row in enumerate(rows, 1):
        state = ((row.x1, row.y1, row.x2, row.y2), row.is_active)
        if row.revision != number:
            raise ValidationError('Non-contiguous box history.')
        if number == 1:
            if row.operation != 'create' or not row.is_active:
                raise ValidationError('Invalid initial revision.')
            current = (state[0], False)
        if row.operation in ('create', 'correct', 'delete', 'restore'):
            if number > 1 and row.operation == 'create':
                raise ValidationError('Duplicate creation.')
            undo.append(current)
            redo.clear()
        elif row.operation == 'undo':
            if not undo or undo[-1] != state:
                raise ValidationError('Invalid undo history.')
            redo.append(current)
            undo.pop()
        elif row.operation == 'redo':
            if not redo or redo[-1] != state:
                raise ValidationError('Invalid redo history.')
            undo.append(current)
            redo.pop()
        else:
            raise ValidationError('Unknown revision operation.')
        current = state
    if current is None:
        raise ValidationError('Missing box history.')
    return current, undo, redo


class RevisionService(BoundingBoxService):
    def apply(self, project_id, video_id, track_id, box_id, *, operation,
              expected_revision, confirmed, reviewer_id, reason):
        actor, reason = _approval(confirmed, reviewer_id, reason)
        _integer(box_id, 'box ID', maximum=_REVISION_MAX)
        _integer(expected_revision, 'box revision', maximum=_REVISION_MAX)
        if operation not in ('undo', 'redo'):
            raise ValidationError('Expected undo or redo.')
        with self._session_factory() as session, session.begin():
            video, track = self._track(session, project_id, video_id, track_id, True)
            row = session.scalar(select(ResearchBoundingBox).where(
                ResearchBoundingBox.id == box_id, ResearchBoundingBox.track_id == track_id).with_for_update())
            if row is None:
                raise EntityNotFoundError('Box not found in Track.')
            if row.revision != expected_revision or row.revision >= _REVISION_MAX:
                raise ValidationError('Stale or exhausted box revision.')
            history = list(session.scalars(select(BoundingBoxRevision).where(
                BoundingBoxRevision.box_id == box_id).order_by(BoundingBoxRevision.revision)))
            current, undo, redo = replay_history(history)
            if len(history) != row.revision or current != ((row.x1,row.y1,row.x2,row.y2),row.is_active):
                raise ValidationError('Box differs from journal.')
            stack = undo if operation == 'undo' else redo
            if not stack:
                raise ValidationError('No revision available for ' + operation)
            coords, active = stack[-1]
            timestamp, coords = validate_geometry(video, track, row.frame_number, coords)
            if timestamp != row.timestamp:
                raise ValidationError('Video frame timing changed.')
            row.x1,row.y1,row.x2,row.y2 = coords
            row.is_active = active
            row.revision += 1
            TrackService._advance(track)
            self._journal(session, row, operation, actor, reason)
            return _snapshot(row)
