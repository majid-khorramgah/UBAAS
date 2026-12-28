"""One scoped, paginated history and explicit domain-specific Undo/Redo gateway.

The original journals remain the source of truth. This is a read projection,
not a new audit writer or a global chronological undo stack.
"""
from dataclasses import dataclass
from datetime import datetime
from types import MappingProxyType
from collections.abc import Mapping

from sqlalchemy import BigInteger, String, cast, func, literal, or_, select, tuple_, union_all, case
from sqlalchemy.dialects.postgresql import JSONB, array

from src.database.models import Track, ResearchBoundingBox, BoundingBoxRevision
from src.database.track_state_models import ResearchTrackState, TrackStateRevision
from src.database.track_assignment_models import TrackAssignmentDecision, TrackAssignmentRevision
from src.database.track_edit_models import TrackEditOperation
from src.database.track_revision_models import TrackLifecycleRevision, TrackTopologyRevision
from src.database.repositories.track_repository import TrackRepository
from src.services.exceptions import EntityNotFoundError, ValidationError
from src.services.track_service import _integer, _video, _REVISION_MAX, MAX_PAGE
from src.services.track_edit_service import _approval
from src.services.revision_service import RevisionService
from src.services.track_state_revision_service import TrackStateRevisionService
from src.services.track_assignment_revision_service import TrackAssignmentRevisionService
from src.services.track_lifecycle_revision_service import TrackLifecycleRevisionService
from src.services.track_topology_revision_service import TrackTopologyRevisionService


DOMAINS = ("box", "state", "assignment", "lifecycle", "topology")
JOURNALS = ("box_revision", "state_decision", "state_compensation",
            "assignment_decision", "assignment_compensation", "lifecycle_revision",
            "topology_decision", "topology_compensation")


def _freeze(value):
    if isinstance(value, dict):
        return MappingProxyType({k: _freeze(v) for k, v in value.items()})
    if isinstance(value, list):
        return tuple(_freeze(v) for v in value)
    return value


def _thaw(value):
    if isinstance(value, Mapping):
        return {k: _thaw(v) for k, v in value.items()}
    if isinstance(value, tuple):
        return [_thaw(v) for v in value]
    return value


@dataclass(frozen=True)
class RevisionCursor:
    created_at: datetime
    journal: str
    row_id: int
    order_time: datetime | None = None
    domain: str | None = None
    entity_id: int | None = None
    order_sequence: int | None = None


@dataclass(frozen=True)
class UnifiedRevisionEntry:
    project_id: int
    video_id: int
    domain: str
    journal: str
    row_id: int
    track_ids: tuple[int, ...]
    operation: str
    created_at: datetime
    reviewer_id: str | None
    reason: str
    track_revision: int | None
    entity_id: int  # box ID, Track ID, or original topology operation ID
    entity_revision: int | None  # only the box-local revision
    target_id: int | None  # original row in domain journal; absent for box undo
    details: Mapping
    order_time: datetime
    order_sequence: int

    @property
    def cursor(self):
        return RevisionCursor(self.created_at, self.journal, self.row_id, self.order_time, self.domain, self.entity_id, self.order_sequence)

    def to_dict(self):
        result = {key: _thaw(getattr(self, key)) for key in self.__dataclass_fields__}
        result["created_at"] = self.created_at.isoformat()
        result["order_time"] = self.order_time.isoformat()
        return result


@dataclass(frozen=True)
class UnifiedRevisionPage:
    entries: tuple[UnifiedRevisionEntry, ...]
    next_cursor: RevisionCursor | None


def _json(**fields):
    args = [item for key, value in fields.items() for item in (literal(key), value)]
    return cast(func.jsonb_build_object(*args), JSONB)


def _entry_select(model, domain, journal, tids, entity, *, operation=None,
                  track_revision=None, entity_revision=None, target=None, details):
    """Align the projection's SQL types across all original tables."""
    return select(
        literal(domain, String).label("domain"),
        literal(journal, String).label("journal"),
        cast(model.id, BigInteger).label("row_id"),
        func.array_remove(array(tids), None).label("track_ids"),
        (model.operation if operation is None else operation).label("operation"),
        model.created_at.label("created_at"),
        model.reviewer_id.label("reviewer_id"),
        model.reason.label("reason"),
        cast(track_revision, BigInteger).label("track_revision"),
        cast(entity, BigInteger).label("entity_id"),
        cast(entity_revision, BigInteger).label("entity_revision"),
        cast(target, BigInteger).label("target_id"),
        details.label("details"),
    ).select_from(model)


def _scoped_track(query, model, video_id, track_id):
    query = query.join(Track, Track.id == model.track_id).where(Track.video_id == video_id)
    if track_id is not None:
        query = query.where(model.track_id == track_id)
    return query


def _topology_scope(query, original, tids, video_id, track_id):
    query = query.where(original.video_id == video_id)
    # Do not expose participant IDs from corrupt cross-video administrative rows.
    for tid in tids:
        query = query.where(or_(tid.is_(None), select(Track.id).where(
            Track.id == tid, Track.video_id == video_id).exists()))
    if track_id is not None:
        query = query.where(or_(*(tid == track_id for tid in tids)))
    return query


def _history_statements(video_id, track_id, domain):
    def enabled(name):
        return domain is None or domain == name

    if enabled("box"):
        r, box = BoundingBoxRevision, ResearchBoundingBox
        q = _entry_select(r, "box", "box_revision", [box.track_id], box.id,
            entity_revision=r.revision,
            details=_json(frame_number=box.frame_number, timestamp=box.timestamp,
                          coordinates=func.jsonb_build_array(r.x1, r.y1, r.x2, r.y2),
                          is_active=r.is_active)).join(box, box.id == r.box_id)
        yield _scoped_track(q, box, video_id, track_id)
    if enabled("state"):
        r = ResearchTrackState
        q = _entry_select(r, "state", "state_decision", [r.track_id], r.track_id,
            operation=literal("record"), track_revision=r.track_revision,
            details=_json(dimension=r.dimension, state=r.state,
                          start_time=r.start_time, end_time=r.end_time))
        yield _scoped_track(q, r, video_id, track_id)
        r, original = TrackStateRevision, ResearchTrackState
        q = _entry_select(r, "state", "state_compensation", [r.track_id], r.track_id,
            track_revision=r.track_revision, target=r.target_id,
            details=_json(dimension=original.dimension, state=original.state,
                          start_time=original.start_time, end_time=original.end_time)).join(
                              original, (original.id == r.target_id) & (original.track_id == r.track_id))
        yield _scoped_track(q, r, video_id, track_id)
    if enabled("assignment"):
        for r, journal in ((TrackAssignmentDecision, "assignment_decision"),
                           (TrackAssignmentRevision, "assignment_compensation")):
            q = _entry_select(r, "assignment", journal, [r.track_id], r.track_id,
                track_revision=r.track_revision, target=getattr(r, "target_id", None),
                details=_json(previous_subject_id=r.previous_subject_id, new_subject_id=r.new_subject_id))
            yield _scoped_track(q, r, video_id, track_id)
    if enabled("lifecycle"):
        r = TrackLifecycleRevision
        q = _entry_select(r, "lifecycle", "lifecycle_revision", [r.track_id], r.track_id,
            track_revision=r.track_revision, target=r.target_id,
            details=_json(before=r.before, after=r.after))
        yield _scoped_track(q, r, video_id, track_id)
    if enabled("topology"):
        o = TrackEditOperation
        tids = [o.source_first_id, o.source_second_id, o.result_first_id, o.result_second_id]
        common = dict(
            topology_operation=o.operation,
            source_track_ids=func.array_remove(array(tids[:2]), None),
            result_track_ids=func.array_remove(array(tids[2:]), None),
            source_archived_revisions=func.array_remove(array([o.source_first_revision, o.source_second_revision]), None),
            result_track_codes=func.array_remove(array([o.result_first_code, o.result_second_code]), None),
            subject_id=o.subject_id, start_time=o.start_time, end_time=o.end_time,
            split_time=o.split_time, merge_gap=o.merge_gap, max_gap_seconds=o.max_gap_seconds,
            moved_event_count=o.moved_event_count,
        )
        q = _entry_select(o, "topology", "topology_decision", tids, o.id,
                          details=_json(**common))
        yield _topology_scope(q, o, tids, video_id, track_id)
        r = TrackTopologyRevision
        q = _entry_select(r, "topology", "topology_compensation", tids, o.id,
            target=r.target_id, details=_json(**common, before_revisions=r.before_revisions,
                                             after_revisions=r.after_revisions)).join(o, o.id == r.target_id)
        yield _topology_scope(q, o, tids, video_id, track_id)


def _validate_cursor(after, domain):
    if after is None:
        return
    if not isinstance(after, RevisionCursor) or not isinstance(after.created_at, datetime):
        raise ValidationError("Invalid history cursor.")
    if after.created_at.tzinfo is None or after.created_at.utcoffset() is None:
        raise ValidationError("History cursor requires a timezone-aware timestamp.")
    if after.journal not in JOURNALS:
        raise ValidationError("Unknown cursor journal.")
    _integer(after.row_id, "cursor row ID", maximum=_REVISION_MAX)
    if domain and not after.journal.startswith(domain + "_"):
        raise ValidationError("Cursor journal does not match domain filter.")


class UnifiedRevisionService:
    """Read history and delegate a single explicit user-approved compensation."""

    def __init__(self, session_factory):
        if not callable(session_factory):
            raise TypeError("session_factory must create a fresh Session")
        self._session_factory = session_factory

    def history(self, project_id, video_id, *, track_id=None, domain=None, after=None, limit=100):
        """Ascending causal display keyset page; independent journals use recorded time when possible.

        This is display ordering, not commit ordering or a global undo stack.
        Each page is one SQL statement; cursor reuse is for the same scope/filter.
        """
        _integer(limit, "page limit", maximum=MAX_PAGE)
        if domain is not None and domain not in DOMAINS:
            raise ValidationError("Unknown revision domain.")
        if track_id is not None:
            _integer(track_id, "Track ID")
        _validate_cursor(after, domain)
        with self._session_factory() as session, session.begin():
            _video(session, project_id, video_id)
            if track_id is not None and TrackRepository(session).get_scoped(video_id, track_id) is None:
                raise EntityNotFoundError("Track not found in video.")
            statements = list(_history_statements(video_id, track_id, domain))
            stream = (union_all(*statements) if len(statements) > 1 else statements[0]).subquery()
            # Journal clocks may tie or move backwards (VM wall clock changes;
            # transaction-start timestamps). Preserve actual recorded stamps while
            # projecting a monotone causal display timestamp per domain/entity.
            seq = case((stream.c.journal == "topology_decision", literal(0)),
                       else_=func.coalesce(stream.c.entity_revision,stream.c.track_revision,stream.c.row_id))
            ordered = select(stream,seq.label("order_sequence"),
                func.max(stream.c.created_at).over(
                    partition_by=(stream.c.domain,stream.c.entity_id),
                    order_by=(seq,stream.c.journal,stream.c.row_id),
                    rows=(None,0)).label("order_time")).subquery()
            columns=(ordered.c.order_time,ordered.c.domain,ordered.c.entity_id,
                     ordered.c.order_sequence,ordered.c.journal,ordered.c.row_id)
            key=tuple_(*columns)
            q=select(ordered)
            if after is not None:
                # Resolve against the scoped projection, including old three-field cursors.
                anchor=session.execute(select(*columns).where(ordered.c.created_at==after.created_at,
                    ordered.c.journal==after.journal,ordered.c.row_id==after.row_id)).one_or_none()
                if anchor is None:raise ValidationError("History cursor no longer matches scope.")
                q=q.where(key>tuple_(*anchor))
            rows=session.execute(q.order_by(*columns).limit(limit+1)).mappings().all()
            entries = tuple(UnifiedRevisionEntry(
                project_id=project_id, video_id=video_id, **{
                    **dict(row), "track_ids": tuple(row["track_ids"]), "details": _freeze(row["details"])
                }) for row in rows[:limit])
            return UnifiedRevisionPage(entries, entries[-1].cursor if len(rows) > limit else None)

    def apply(self, project_id, video_id, *, domain, operation, confirmed, reviewer_id, reason,
              track_id=None, box_id=None, topology_operation_id=None, expected_revision=None,
              expected_revisions=None):
        """Explicit dispatch: revision token is box-local for box, Track for others.

        Topology needs all participant tokens. Every underlying service owns its
        atomic transaction and revalidates the live state; no nested transaction
        or automatic retry/rebase is performed here.
        """
        if domain not in DOMAINS or operation not in ("undo", "redo"):
            raise ValidationError("Unknown domain or compensation operation.")
        actor, reason = _approval(confirmed, reviewer_id, reason)
        args = dict(operation=operation, confirmed=True, reviewer_id=actor, reason=reason)
        if domain == "topology":
            if track_id is not None or box_id is not None or expected_revision is not None or not isinstance(expected_revisions, dict):
                raise ValidationError("Topology requires only operation ID and participant revision mapping.")
            _integer(topology_operation_id, "topology operation ID", maximum=_REVISION_MAX)
            return TrackTopologyRevisionService(self._session_factory).apply(
                project_id, video_id, topology_operation_id, expected_revisions=expected_revisions, **args)
        if topology_operation_id is not None or expected_revisions is not None:
            raise ValidationError("Topology arguments are not valid for this domain.")
        _integer(track_id, "Track ID")
        _integer(expected_revision, "expected revision", maximum=_REVISION_MAX)
        if domain == "box":
            _integer(box_id, "box ID", maximum=_REVISION_MAX)
            return RevisionService(self._session_factory).apply(
                project_id, video_id, track_id, box_id, expected_revision=expected_revision, **args)
        if box_id is not None:
            raise ValidationError("Box ID is not valid for this domain.")
        service = {"state": TrackStateRevisionService, "assignment": TrackAssignmentRevisionService,
                   "lifecycle": TrackLifecycleRevisionService}[domain]
        return service(self._session_factory).apply(project_id, video_id, track_id,
                                                   expected_revision=expected_revision, **args)
