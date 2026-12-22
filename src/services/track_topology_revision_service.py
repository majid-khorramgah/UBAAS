"""Safe, conservative compensation of original split/merge operations."""
from dataclasses import dataclass
from datetime import datetime, timezone
from sqlalchemy import select
from src.database.models import BehaviouralEvent, ResearchBoundingBox, ResearchTrackState, TrackEditEventMove, Trajectory
from src.database.track_revision_models import TrackTopologyRevision
from src.database.repositories.track_repository import TrackRepository
from src.services.track_edit_service import TrackEditService, TrackEditConflict, _approval, MAX_EVENT_MOVES
from src.services.track_service import TrackService, TrackRevisionConflict, _integer, _video, _snapshot, _REVISION_MAX, _interval
from src.services.exceptions import ValidationError, EntityNotFoundError


@dataclass(frozen=True)
class TopologyRevisionSnapshot:
    id: int
    target_id: int
    operation: str
    before_revisions: dict
    after_revisions: dict
    reviewer_id: str
    reason: str
    created_at: datetime


def snapshot(row):
    return TopologyRevisionSnapshot(**{k: getattr(row, k) for k in TopologyRevisionSnapshot.__dataclass_fields__})


def participants(row):
    sources = tuple(x for x in (row.source_first_id, row.source_second_id) if x is not None)
    outputs = tuple(x for x in (row.result_first_id, row.result_second_id) if x is not None)
    if len(set(sources + outputs)) != len(sources + outputs):
        raise TrackEditConflict("Invalid topology participant set.")
    expected = dict(zip(map(str, sources), (row.source_first_revision, row.source_second_revision)))
    expected.update({str(tid): 1 for tid in outputs})
    return sources, outputs, expected


def topology_state(row, changes):
    sources, outputs, expected = participants(row)
    applied = True
    for change in changes:
        if change.operation != ("undo" if applied else "redo") or change.before_revisions != expected:
            raise TrackEditConflict("Invalid topology compensation history.")
        advanced = {key: value + 1 for key, value in expected.items()}
        if change.after_revisions != advanced:
            raise TrackEditConflict("Invalid compensated revisions.")
        expected, applied = advanced, not applied
    return sources, outputs, expected, applied


class TrackTopologyRevisionService(TrackEditService):
    def apply(self, project_id, video_id, operation_id, *, operation, expected_revisions,
              confirmed, reviewer_id, reason):
        actor, reason = _approval(confirmed, reviewer_id, reason)
        _integer(operation_id, "operation ID", maximum=_REVISION_MAX)
        if operation not in ("undo", "redo") or not isinstance(expected_revisions, dict):
            raise ValidationError("Expected undo or redo and participant revision mapping.")
        for tid, rev in expected_revisions.items():
            _integer(tid, "Track ID")
            _integer(rev, "Track revision", maximum=_REVISION_MAX)
        with self._session_factory() as session, session.begin():
            video = _video(session, project_id, video_id)
            original = self._operation(session, video_id, operation_id)
            sources, outputs, _ = participants(original)
            if set(expected_revisions) != set(sources + outputs):
                raise ValidationError("All and only original participant revisions are required.")
            repo = TrackRepository(session)
            tracks = {}
            # Lock every participant in stable ID order before reading compensation history.
            for tid in sorted(expected_revisions):
                track = repo.lock_track(tid, video_id=video_id)
                if track is None:
                    raise EntityNotFoundError("Topology participant not found.")
                if track.revision != expected_revisions[tid]:
                    raise TrackRevisionConflict("Participant revision changed.")
                tracks[tid] = track
            changes = list(session.scalars(select(TrackTopologyRevision).where(
                TrackTopologyRevision.target_id == operation_id).order_by(TrackTopologyRevision.id)))
            _, _, baseline, applied = topology_state(original, changes)
            before = {str(tid): t.revision for tid, t in tracks.items()}
            if before != baseline or operation != ("undo" if applied else "redo"):
                raise TrackEditConflict("Later Track edits or wrong compensation direction.")
            active, suspended = (outputs, sources) if applied else (sources, outputs)
            for tid, track in tracks.items():
                _interval(track.start_time, track.end_time, video.duration)
                if track.is_active != (tid in active) or track.subject_id != original.subject_id:
                    raise TrackEditConflict("Participant state or assignment changed.")
                if any(session.scalar(select(model.id).where(model.track_id == tid).limit(1)) is not None
                       for model in (ResearchBoundingBox, ResearchTrackState, Trajectory)):
                    raise TrackEditConflict("Research geometry/state/trajectory prevents topology compensation.")
            self._validate_subject(session, project_id, list(tracks.values()))
            # Every original move must exist and still link to its expected current Track.
            moves = list(session.scalars(select(TrackEditEventMove).where(
                TrackEditEventMove.operation_id == operation_id)))
            if len(moves) != original.moved_event_count or len(moves) > MAX_EVENT_MOVES:
                raise TrackEditConflict("Incomplete original event provenance.")
            if any(m.previous_track_id not in sources or m.new_track_id not in outputs for m in moves):
                raise TrackEditConflict("Invalid original event provenance.")
            events = self._events(session, project_id, list(tracks.values()))
            if {e.id for e in events} != {m.event_id for m in moves}:
                raise TrackEditConflict("Linked events were added, removed or moved; review manually.")
            by_event = {e.id: e for e in events}
            groups = {tid: [] for tid in suspended}
            for move in moves:
                event = by_event[move.event_id]
                old, new = ((move.new_track_id, move.previous_track_id) if applied
                            else (move.previous_track_id, move.new_track_id))
                if event.track_id != old:
                    raise TrackEditConflict("Event link changed.")
                dest = tracks[new]
                if not dest.start_time <= event.start_time <= event.end_time <= dest.end_time:
                    raise TrackEditConflict("Event no longer fits original destination.")
                # Redo split must obey the original boundary rule, including point events.
                if not applied and original.operation == "split":
                    expected_dest = outputs[1] if event.start_time >= original.split_time else outputs[0]
                    if new != expected_dest:
                        raise TrackEditConflict("Event no longer fits original split partition.")
                groups[new].append(event)
            for group in groups.values():
                self._check_group(group)
            for tid, track in tracks.items():
                TrackService._advance(track)
                track.is_active = tid in suspended
                track.archived_at = None if track.is_active else datetime.now(timezone.utc)
                track.archive_reason = None if track.is_active else reason
            for tid, group in groups.items():
                for event in group:
                    event.track_id = tid
            row = TrackTopologyRevision(target_id=operation_id, operation=operation,
                before_revisions=before, after_revisions={str(tid): t.revision for tid, t in tracks.items()},
                reviewer_id=actor, reason=reason)
            session.add(row)
            session.flush()
            return snapshot(row)

    def history(self, project_id, video_id, operation_id, *, after_id=0, limit=100):
        _integer(operation_id, "operation ID", maximum=_REVISION_MAX)
        _integer(after_id, "after ID", minimum=0, maximum=_REVISION_MAX)
        _integer(limit, "limit", maximum=1000)
        with self._session_factory() as session, session.begin():
            _video(session, project_id, video_id)
            self._operation(session, video_id, operation_id)
            return tuple(snapshot(row) for row in session.scalars(select(TrackTopologyRevision).where(
                TrackTopologyRevision.target_id == operation_id, TrackTopologyRevision.id > after_id
            ).order_by(TrackTopologyRevision.id).limit(limit)))
