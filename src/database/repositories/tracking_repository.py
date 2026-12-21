"""Transactional, append-only raw tracking output tied to stored detections."""
from dataclasses import dataclass, replace
from datetime import datetime, timezone

from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from src.database.models import (
    DetectionFrame, DetectionRun, TrackingRun, TrackingFrame, TrackingProposal,
    TrackingObservationRecord,
)
from src.database.repositories.detection_repository import (
    DetectionRepository, DetectionRepositoryError, _integer, _string, _json_object,
)
from src.detection.models import BoundingBox
from src.tracking.models import (
    ObservationSource, TrackLifecycleTransition, TrackObservation, TrackingResult, TrackState,
)


class TrackingRepositoryError(ValueError):
    """Invalid tracking persistence operation."""


class TrackingRunNotFoundError(TrackingRepositoryError):
    pass


class TrackingRunStateError(TrackingRepositoryError):
    pass


class TrackingEvidenceError(TrackingRepositoryError):
    pass


@dataclass(frozen=True)
class PersistedTransition:
    frame_index: int
    timestamp: float
    transition: TrackLifecycleTransition


def _validated(func_, *args):
    try:
        return func_(*args)
    except DetectionRepositoryError as exc:
        raise TrackingRepositoryError(str(exc)) from exc


class TrackingRepository:
    """Caller owns the Session/outer transaction. All writes serialize by run."""
    def __init__(self, session: Session):
        self.session = session

    def open_run(self, *, detection_run_id: int, tracking_session_id: str,
                 tracker_name: str, backend_version: str, configuration: dict,
                 frame_step: int = 1) -> TrackingRun:
        detection_run_id = _validated(_integer, detection_run_id, "Detection run ID", 1)
        values = dict(
            detection_run_id=detection_run_id,
            tracking_session_id=_validated(_string, tracking_session_id, "Session ID", 128),
            tracker_name=_validated(_string, tracker_name, "Tracker name", 100),
            backend_version=_validated(_string, backend_version, "Backend version", 100),
            configuration=_validated(_json_object, configuration, "Configuration"),
            frame_step=_validated(_integer, frame_step, "Frame step", 1),
        )
        source = self.session.scalar(select(DetectionRun).where(
            DetectionRun.id == detection_run_id).with_for_update().execution_options(populate_existing=True))
        if source is None or source.status != "completed":
            raise TrackingRunStateError("Tracking requires a completed, existing detection run.")
        try:
            with self.session.begin_nested():
                run = TrackingRun(**values, status="running")
                self.session.add(run)
                self.session.flush()
            return run
        except IntegrityError as exc:
            if getattr(getattr(exc.orig, "diag", None), "constraint_name", None) == "uq_tracking_run_session":
                raise TrackingRunStateError("Tracking session already persisted; start a new session.") from exc
            raise

    def get_run(self, run_id: int) -> TrackingRun | None:
        return self.session.get(TrackingRun, _validated(_integer, run_id, "Run ID", 1))

    def lock_run(self, run_id: int) -> TrackingRun:
        run = self.session.scalar(select(TrackingRun).where(
            TrackingRun.id == _validated(_integer, run_id, "Run ID", 1)
        ).with_for_update().execution_options(populate_existing=True))
        if run is None:
            raise TrackingRunNotFoundError(f"Tracking run {run_id} does not exist.")
        return run

    def finish_run(self, run_id: int, status: str) -> TrackingRun:
        run = self.lock_run(run_id)
        if run.status != "running" or status not in ("completed", "failed", "cancelled"):
            raise TrackingRunStateError("Only a running run can enter a terminal status.")
        with self.session.begin_nested():
            run.status = status
            run.finished_at = max(datetime.now(timezone.utc), run.started_at)
            self.session.flush()
        return run

    def _last_source(self, run_id):
        return self.session.scalar(select(DetectionFrame).join(
            TrackingFrame, TrackingFrame.detection_frame_id == DetectionFrame.id
        ).where(TrackingFrame.run_id == run_id).order_by(DetectionFrame.frame_index.desc()).limit(1))

    def save_result(self, run_id: int, result: TrackingResult) -> TrackingFrame:
        """Save exactly one frame or none; preserve caller's prior work on error."""
        run = self.lock_run(run_id)
        if run.status != "running":
            raise TrackingRunStateError("Only a running tracking run accepts results.")
        if not isinstance(result, TrackingResult):
            raise TrackingEvidenceError("Expected TrackingResult.")
        if result.lifecycle_transitions is None:
            raise TrackingEvidenceError("Lifecycle output is required; enable emit_lifecycle.")
        if (result.tracker_name, result.tracking_session_id) != (run.tracker_name, run.tracking_session_id):
            raise TrackingEvidenceError("Tracking result belongs to another execution.")

        raw = DetectionRepository(self.session).get_frame(run.detection_run_id, result.frame_index)
        if raw is None:
            raise TrackingEvidenceError("No matching stored detection frame.")
        if raw.run.status != "completed":
            raise TrackingRunStateError("Source detection run is not completed.")
        original = DetectionRepository._to_result(raw)
        try:
            result = replace(result)
            result.validate_against(original)
        except (ValueError, TypeError) as exc:
            raise TrackingEvidenceError("Tracking result differs from stored detection evidence.") from exc

        last = self._last_source(run.id)
        if last is not None and (
            result.frame_index != last.frame_index + run.frame_step
            or result.timestamp <= last.timestamp_seconds
            or (result.frame_width, result.frame_height) != (last.frame_width, last.frame_height)
        ):
            raise TrackingEvidenceError("Tracking frames must be sequential at the configured step.")

        current = {item.tracker_id: item for item in result.observations}
        transitions = {item.tracker_id: item for item in result.lifecycle_transitions}
        # Query all surviving IDs, and any retired IDs claimed by this frame.
        previous = {item.tracker_id: item for item in self.session.scalars(
            select(TrackingProposal).where(TrackingProposal.run_id == run.id, or_(
                TrackingProposal.state != TrackState.REMOVED.value,
                TrackingProposal.tracker_id.in_(tuple(current)),
            )).execution_options(populate_existing=True)
        )}
        if any(item.state != TrackState.REMOVED.value and key not in current
               for key, item in previous.items()):
            raise TrackingEvidenceError("Every previously live track requires a current observation.")
        for key, item in current.items():
            prior = previous.get(key)
            if prior is not None:
                if prior.state == TrackState.REMOVED.value:
                    raise TrackingEvidenceError("A removed track cannot be reused.")
                if (prior.class_id, prior.class_name) != (item.class_id, item.class_name):
                    raise TrackingEvidenceError("Track class changed within a session.")
            elif item.source != ObservationSource.DETECTION:
                raise TrackingEvidenceError("A new track requires current detector evidence.")
            previous_state = TrackState(prior.state) if prior else None
            expected = None
            if previous_state != item.state:
                try:
                    expected = TrackLifecycleTransition(key, previous_state, item.state)
                except ValueError as exc:
                    raise TrackingEvidenceError("Invalid persisted state transition.") from exc
            if transitions.get(key) != expected:
                raise TrackingEvidenceError("Missing or incorrect lifecycle transition.")

        with self.session.begin_nested():
            frame = TrackingFrame(run_id=run.id, detection_run_id=run.detection_run_id,
                                  detection_frame_id=raw.id, processing_time_ms=result.processing_time_ms)
            self.session.add(frame)
            for key, item in current.items():
                prior = previous.get(key)
                if prior is None:
                    self.session.add(TrackingProposal(
                        run_id=run.id, tracker_id=key, state=item.state.value,
                        class_id=item.class_id, class_name=item.class_name,
                    ))
                else:
                    prior.state = item.state.value
            self.session.flush()
            for item in result.observations:
                transition = transitions.get(item.tracker_id)
                box = item.bbox.to_xyxy() if item.bbox else (None,) * 4
                self.session.add(TrackingObservationRecord(
                    frame_id=frame.id, run_id=run.id, detection_frame_id=raw.id,
                    tracker_id=item.tracker_id, class_id=item.class_id, class_name=item.class_name,
                    state=item.state.value, source=item.source.value, visibility=item.visibility.value,
                    detection_index=item.detection_index, detection_confidence=item.detection_confidence,
                    tracking_confidence=item.tracking_confidence,
                    x1=box[0], y1=box[1], x2=box[2], y2=box[3],
                    is_transition=transition is not None,
                    previous_state=transition.previous_state.value if transition and transition.previous_state else None,
                ))
            self.session.flush()
        return frame

    def get_result(self, run_id: int, frame_index: int) -> TrackingResult | None:
        run = self.get_run(run_id)
        frame_index = _validated(_integer, frame_index, "Frame index")
        if run is None:
            return None
        raw = DetectionRepository(self.session).get_frame(run.detection_run_id, frame_index)
        if raw is None:
            return None
        frame = self.session.scalar(select(TrackingFrame).where(
            TrackingFrame.run_id == run.id, TrackingFrame.detection_frame_id == raw.id))
        if frame is None:
            return None
        observations, transitions = [], []
        for row in self.session.scalars(select(TrackingObservationRecord).where(
                TrackingObservationRecord.frame_id == frame.id).order_by(TrackingObservationRecord.tracker_id)):
            observations.append(TrackObservation(
                tracker_id=row.tracker_id, class_id=row.class_id, class_name=row.class_name,
                bbox=BoundingBox(row.x1, row.y1, row.x2, row.y2) if row.x1 is not None else None,
                state=row.state, source=row.source, visibility=row.visibility,
                detection_index=row.detection_index, detection_confidence=row.detection_confidence,
                tracking_confidence=row.tracking_confidence,
            ))
            if row.is_transition:
                transitions.append(TrackLifecycleTransition(row.tracker_id, row.previous_state, row.state))
        return TrackingResult.from_detection_result(
            DetectionRepository._to_result(raw), tracker_name=run.tracker_name,
            tracking_session_id=run.tracking_session_id, observations=observations,
            processing_time_ms=frame.processing_time_ms, lifecycle_transitions=tuple(transitions),
        )

    def list_transitions(self, run_id: int, tracker_id: int, *, limit=100, offset=0):
        """Paginated immutable transition history for one algorithm ID."""
        stmt = select(TrackingObservationRecord, DetectionFrame).join(
            DetectionFrame, TrackingObservationRecord.detection_frame_id == DetectionFrame.id
        ).where(
            TrackingObservationRecord.run_id == _validated(_integer, run_id, "Run ID", 1),
            TrackingObservationRecord.tracker_id == _validated(_integer, tracker_id, "Tracker ID"),
            TrackingObservationRecord.is_transition.is_(True),
        ).order_by(DetectionFrame.frame_index).limit(
            _validated(_integer, limit, "Limit", 1, 1000)
        ).offset(_validated(_integer, offset, "Offset"))
        return tuple(PersistedTransition(
            raw.frame_index, raw.timestamp_seconds,
            TrackLifecycleTransition(row.tracker_id, row.previous_state, row.state),
        ) for row, raw in self.session.execute(stmt))

    def statistics(self, run_id: int):
        """Consistent counts via scalar subqueries, including processed empty frames."""
        run_id = _validated(_integer, run_id, "Run ID", 1)
        frame = TrackingFrame
        obs = TrackingObservationRecord
        proposal = TrackingProposal
        def count(model, *filters):
            return select(func.count()).select_from(model).where(model.run_id == run_id, *filters).scalar_subquery()
        last = select(func.max(DetectionFrame.frame_index)).join(
            frame, frame.detection_frame_id == DetectionFrame.id
        ).where(frame.run_id == run_id).scalar_subquery()
        return self.session.execute(select(
            TrackingRun, count(frame), count(obs), count(proposal),
            count(obs, obs.source == "detection"), count(obs, obs.source == "predicted"),
            count(obs, obs.source == "unobserved"), count(obs, obs.is_transition.is_(True)), last,
        ).where(TrackingRun.id == run_id).execution_options(populate_existing=True)).one_or_none()
