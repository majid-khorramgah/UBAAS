"""Read-only, video-scoped research Track integrity inspection.

This inspects persisted relationships and replayable research journals, without
repairing data or asserting scientific validity of any identity/behaviour label.
"""
from collections import defaultdict
from dataclasses import asdict, dataclass
import math

from sqlalchemy import or_, select, text

from src.database.models import Track, Subject, BehaviouralEvent, ResearchBoundingBox, BoundingBoxRevision
from src.database.track_state_models import ResearchTrackState, TrackStateRevision
from src.database.track_assignment_models import TrackAssignmentDecision, TrackAssignmentRevision
from src.database.track_revision_models import TrackLifecycleRevision, TrackTopologyRevision
from src.database.track_edit_models import TrackEditOperation, TrackEditEventMove
from src.services.track_service import _video
from src.services.exceptions import ValidationError
from src.services.track_edit_service import TrackEditConflict
from src.services.bounding_box_service import validate_geometry
from src.services.revision_service import replay_history
from src.services.track_state_service import validate_state
from src.services.track_state_revision_service import replay_states
from src.services.track_assignment_revision_service import replay_assignments
from src.services.track_lifecycle_revision_service import replay as replay_lifecycle, state as lifecycle_state
from src.services.track_topology_revision_service import topology_state


@dataclass(frozen=True)
class TrackIntegrityFinding:
    code: str
    domain: str
    entity_id: int
    message: str
    severity: str = "error"


@dataclass(frozen=True)
class TrackIntegrityReport:
    project_id: int
    video_id: int
    tracks: int
    linked_events: int
    boxes: int
    state_decisions: int
    assignment_decisions: int
    lifecycle_rows: int
    topology_operations: int
    findings: tuple[TrackIntegrityFinding, ...]

    @property
    def passed(self):
        return not any(f.severity == "error" for f in self.findings)

    def to_dict(self):
        result = asdict(self)
        result["findings"] = [asdict(f) for f in self.findings]
        result["passed"] = self.passed
        return result


def _group(rows, field):
    grouped = defaultdict(list)
    for row in rows:
        grouped[getattr(row, field)].append(row)
    return grouped


def _finite_interval(start, end):
    return math.isfinite(start) and math.isfinite(end) and 0 <= start <= end


class TrackIntegrityService:
    """One read-only PostgreSQL repeatable-read inspection per video.

    All returned data are bounded by the selected video (not an arbitrary global
    scan). Use for research QA on a reasonably sized video. This is diagnostic,
    not an authorization check for a later mutation, and not an SQL repair tool.
    """
    def __init__(self, session_factory):
        if not callable(session_factory):
            raise TypeError("session_factory must create a fresh Session")
        self._session_factory = session_factory

    def inspect(self, project_id, video_id):
        findings = []
        def add(code, domain, entity_id, message, severity="error"):
            findings.append(TrackIntegrityFinding(code, domain, entity_id, message, severity))

        with self._session_factory() as session, session.begin():
            # No row locks and no writes. One consistent database snapshot even
            # while other researchers are editing another Track.
            session.connection(execution_options={"isolation_level": "REPEATABLE READ"})
            session.execute(text("SET TRANSACTION READ ONLY"))
            video = _video(session, project_id, video_id)
            tracks = {r.id:r for r in session.scalars(select(Track).where(Track.video_id == video_id))}
            tids = select(Track.id).where(Track.video_id == video_id)
            subjects = set(session.scalars(select(Subject.id).where(Subject.project_id == project_id)))
            events = list(session.scalars(select(BehaviouralEvent).where(
                BehaviouralEvent.video_id == video_id, BehaviouralEvent.track_id.is_not(None))))
            # A foreign video's event linked to a local Track is an error; do
            # not return the foreign event ID, Subject or other contents.
            foreign_links = session.scalars(select(BehaviouralEvent.track_id).where(
                BehaviouralEvent.track_id.in_(tids), BehaviouralEvent.video_id != video_id).distinct())
            for tid in foreign_links:
                add("foreign_event_link", "event", tid, "A foreign-video event links to this Track.")
            known_duration = video.duration is not None and math.isfinite(video.duration) and video.duration >= 0
            if tracks and not known_duration:
                add("unknown_duration", "video", video_id, "Video duration cannot be verified.", "warning")
            for r in tracks.values():
                if not _finite_interval(r.start_time, r.end_time) or (known_duration and r.end_time > video.duration):
                    add("track_interval", "track", r.id, "Track has an invalid or out-of-video interval.")
                if r.subject_id is not None and r.subject_id not in subjects:
                    add("track_subject_scope", "track", r.id, "Track links to a Subject outside this project.")
            for e in events:
                r = tracks.get(e.track_id)
                if r is None or e.project_id != project_id:
                    add("event_scope", "event", e.id, "Event Track/project is outside the selected scope.")
                    continue
                if not _finite_interval(e.start_time,e.end_time) or not r.start_time <= e.start_time <= e.end_time <= r.end_time:
                    add("event_interval", "event", e.id, "Event is outside its current Track interval.")
                if e.subject_id is not None and (e.subject_id not in subjects or
                        (r.subject_id is not None and e.subject_id != r.subject_id)):
                    add("event_subject_scope", "event", e.id, "Event Subject conflicts with Track/project.")
                # Archived historical links, null event Subject and detachments
                # intentionally remain valid.

            def per_track(model):
                return list(session.scalars(select(model).where(model.track_id.in_(tids))))

            boxes = per_track(ResearchBoundingBox)
            rows = list(session.scalars(select(BoundingBoxRevision).join(
                ResearchBoundingBox, ResearchBoundingBox.id == BoundingBoxRevision.box_id
            ).where(ResearchBoundingBox.track_id.in_(tids)).order_by(
                BoundingBoxRevision.box_id, BoundingBoxRevision.revision)))
            history = _group(rows, "box_id")
            for b in boxes:
                try:
                    coords = (b.x1,b.y1,b.x2,b.y2)
                    timestamp, _ = validate_geometry(video, tracks[b.track_id], b.frame_number, coords)
                    if timestamp != b.timestamp:
                        raise ValidationError("Frame timestamp does not match nominal fps.")
                    for old in history[b.id]:
                        validate_geometry(video, tracks[b.track_id], b.frame_number, (old.x1,old.y1,old.x2,old.y2))
                except ValidationError:
                    add("box_geometry", "box", b.id, "Current or historical geometry/frame timing is invalid.")
                try:
                    current, _, _ = replay_history(history[b.id])
                    if len(history[b.id]) != b.revision or current != (coords, b.is_active):
                        raise ValidationError("Box differs from journal.")
                except ValidationError:
                    add("box_history", "box", b.id, "Box revision chain disagrees with current state.")

            states, state_revisions = per_track(ResearchTrackState), per_track(TrackStateRevision)
            decisions, assignment_revisions = per_track(TrackAssignmentDecision), per_track(TrackAssignmentRevision)
            lifecycle = per_track(TrackLifecycleRevision)
            sd, sr = _group(states,"track_id"), _group(state_revisions,"track_id")
            ad, ar = _group(decisions,"track_id"), _group(assignment_revisions,"track_id")
            lf = _group(lifecycle,"track_id")

            # Track revision numbers are shared by these domains. Box rows only
            # have local revisions, so gaps are legitimate and never fabricated.
            known_revisions = defaultdict(dict)
            def claim(tid, revision, owner):
                r = tracks[tid]
                if not isinstance(revision,int) or not 1 <= revision <= r.revision:
                    add("future_revision", "track", tid, "Journal revision exceeds current Track revision or is invalid.")
                elif revision in known_revisions[tid]:
                    add("duplicate_track_revision", "track", tid,
                        "Shared Track revision has multiple journal owners.")
                else:
                    known_revisions[tid][revision] = owner

            for model_rows, domain in ((states,"state"),(state_revisions,"state"),
                                       (decisions,"assignment"),(assignment_revisions,"assignment"),(lifecycle,"lifecycle")):
                for r in model_rows:
                    claim(r.track_id,r.track_revision,domain)

            for r in states:
                try:
                    validate_state(tracks[r.track_id],video,r.dimension,r.state,r.start_time,r.end_time)
                except ValidationError:
                    add("state_interval", "state", r.id, "Historical state interval or value is invalid.")
            for tid, track in tracks.items():
                try:
                    replay_states(sd[tid],sr[tid])
                except ValidationError:
                    add("state_history", "track", tid, "State compensation chain is invalid.")
                try:
                    replay_assignments(ad[tid],ar[tid],track_id=tid,track_revision=track.revision,subject_id=track.subject_id)
                except ValidationError:
                    add("assignment_history", "track", tid, "Assignment history disagrees with live state or is invalid.")
                if any(value is not None and value not in subjects for a in ad[tid]+ar[tid]
                       for value in (a.previous_subject_id,a.new_subject_id)):
                    add("assignment_subject_scope", "track", tid, "Historical assignment Subject is missing or out of project.")
                try:
                    life = sorted(lf[tid],key=lambda row:row.track_revision)
                    replay_lifecycle(life)
                    for row in life:
                        # JSONB snapshots can be corrupted by administrative SQL;
                        # malformed objects must be diagnosed, not treated as valid.
                        required = {"code","start","end","active","archived_at","archive_reason","subject_id"}
                        if not isinstance(row.after,dict) or set(row.after)!=required or (
                            row.before is not None and (not isinstance(row.before,dict) or set(row.before)!=required)):
                            raise ValidationError("Invalid lifecycle snapshot structure.")
                    if life and life[-1].track_revision == track.revision and life[-1].after != lifecycle_state(track):
                        raise ValidationError("Latest lifecycle state differs from Track.")
                except (ValidationError, TypeError, KeyError, AttributeError):
                    add("lifecycle_history", "track", tid, "Lifecycle journal is malformed or disagrees with live state.")

            ops = list(session.scalars(select(TrackEditOperation).where(TrackEditOperation.video_id == video_id)))
            opids = select(TrackEditOperation.id).where(TrackEditOperation.video_id == video_id)
            moves = _group(session.scalars(select(TrackEditEventMove).where(
                TrackEditEventMove.operation_id.in_(opids))), "operation_id")
            compensations = _group(session.scalars(select(TrackTopologyRevision).where(
                TrackTopologyRevision.target_id.in_(opids)).order_by(TrackTopologyRevision.id)), "target_id")
            # A foreign-video operation involving a local Track is diagnosed
            # separately without returning its other participants.
            foreign_ops = session.scalars(select(TrackEditOperation.id).where(
                TrackEditOperation.video_id != video_id, or_(*(
                    col.in_(tids) for col in (TrackEditOperation.source_first_id,TrackEditOperation.source_second_id,
                                            TrackEditOperation.result_first_id,TrackEditOperation.result_second_id)
                ))))
            if next(iter(foreign_ops),None) is not None:
                add("foreign_topology_link", "video", video_id, "A foreign topology operation references a local Track.")
            for o in ops:
                try:
                    sources, outputs, baseline, applied = topology_state(o,compensations[o.id])
                    if set(sources+outputs)-tracks.keys():
                        raise TrackEditConflict("Topology participant scope is invalid.")
                    for tid, revision in zip(sources,(o.source_first_revision,o.source_second_revision)):
                        claim(tid,revision,"topology")
                    for tid in outputs:
                        claim(tid,1,"topology")
                    for comp in compensations[o.id]:
                        for tid, rev in comp.after_revisions.items():
                            claim(int(tid),rev,"topology")
                    suspended = sources if applied else outputs
                    if any(tracks[tid].is_active for tid in suspended):
                        raise TrackEditConflict("Suspended participant is active.")
                    if any(tracks[int(tid)].revision < revision for tid,revision in baseline.items()):
                        raise TrackEditConflict("Participant revisions precede history.")
                    if len(moves[o.id]) != o.moved_event_count or any(
                        m.previous_track_id not in sources or m.new_track_id not in outputs for m in moves[o.id]
                    ):
                        raise TrackEditConflict("Original event move provenance is invalid.")
                    # Later legitimate event moves/deletions and revisions may
                    # make topology non-reversible; not themselves corruption.
                except (TrackEditConflict, ValidationError, TypeError, KeyError, ValueError, AttributeError):
                    add("topology_history", "topology", o.id, "Topology journal, participants or provenance is invalid.")

            return TrackIntegrityReport(project_id,video_id,len(tracks),len(events),len(boxes),
                len(states),len(decisions),len(lifecycle),len(ops),
                tuple(sorted(findings,key=lambda f:(f.domain,f.entity_id,f.code,f.message))))
