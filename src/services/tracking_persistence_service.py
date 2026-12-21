"""Short transactions and streaming replay of completed detection runs."""
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from datetime import datetime
from time import perf_counter_ns
from typing import Callable

from sqlalchemy.orm import Session

from src.database.repositories.detection_repository import DetectionRepository
from src.database.repositories.tracking_repository import TrackingRepository, TrackingEvidenceError
from src.tracking.interfaces import TrackerInterface
from src.tracking.tracking_service import TrackingService


@dataclass(frozen=True)
class TrackingRunState:
    run_id: int
    detection_run_id: int
    tracking_session_id: str
    tracker_name: str
    status: str
    started_at: datetime
    finished_at: datetime | None


@dataclass(frozen=True)
class TrackingRunSummary:
    state: TrackingRunState
    processed_frames: int
    observations: int
    algorithm_tracks: int
    detection_observations: int
    predicted_observations: int
    unobserved_observations: int
    transitions: int
    last_frame_index: int | None


@dataclass(frozen=True)
class SavedTrackingFrame:
    frame_id: int
    frame_index: int
    observation_count: int


class TrackingRunCancelled(ValueError):
    """Cooperative cancellation; committed prefixes remain available."""


class TrackingPersistenceService:
    def __init__(self, session_factory: Callable[[], Session], *, max_batch_size=128):
        if not callable(session_factory):
            raise TypeError("session_factory must create a fresh Session.")
        if type(max_batch_size) is not int or max_batch_size < 1:
            raise ValueError("max_batch_size must be a positive integer.")
        self._session_factory = session_factory
        self.max_batch_size = max_batch_size

    @contextmanager
    def _transaction(self):
        with self._session_factory() as session, session.begin():
            yield TrackingRepository(session)

    @staticmethod
    def _state(run):
        return TrackingRunState(run.id, run.detection_run_id, run.tracking_session_id,
                                run.tracker_name, run.status, run.started_at, run.finished_at)

    def open_run(self, **metadata):
        with self._transaction() as repo:
            return self._state(repo.open_run(**metadata))

    def _finish(self, run_id, status):
        with self._transaction() as repo:
            return self._state(repo.finish_run(run_id, status))

    def complete_run(self, run_id):
        return self._finish(run_id, "completed")

    def fail_run(self, run_id):
        return self._finish(run_id, "failed")

    def cancel_run(self, run_id):
        return self._finish(run_id, "cancelled")

    def save_result(self, run_id, result):
        return self.save_results(run_id, (result,))[0]

    def save_results(self, run_id, results):
        if not isinstance(results, (list, tuple)) or not 1 <= len(results) <= self.max_batch_size:
            raise ValueError("Provide a nonempty bounded batch of results.")
        with self._transaction() as repo:
            saved = []
            for result in results:
                frame = repo.save_result(run_id, result)
                saved.append(SavedTrackingFrame(frame.id, result.frame_index, result.observation_count))
            return tuple(saved)

    def get_result(self, run_id, frame_index):
        with self._transaction() as repo:
            return repo.get_result(run_id, frame_index)

    def list_transitions(self, run_id, tracker_id, **kwargs):
        with self._transaction() as repo:
            return repo.list_transitions(run_id, tracker_id, **kwargs)

    def get_summary(self, run_id):
        with self._transaction() as repo:
            row = repo.statistics(run_id)
            return TrackingRunSummary(self._state(row[0]), *row[1:]) if row else None

    @contextmanager
    def managed_run(self, **metadata):
        run_id = self.open_run(**metadata).run_id
        try:
            yield run_id
            self.complete_run(run_id)
        except BaseException as exc:
            finish = self.cancel_run if isinstance(exc, (TrackingRunCancelled, KeyboardInterrupt)) else self.fail_run
            try:
                finish(run_id)
            except Exception as final_error:
                exc.add_note(f"Tracking run {run_id} final status unconfirmed ({type(final_error).__name__}).")
            raise

    def run_saved_frames(self, detection_run_id, tracker: TrackerInterface, frame_indices, *,
                         frame_step=1, frame_provider=None, backend_version=None, configuration=None,
                         frame_observer=None):
        """Track an explicit sequence of saved frame indices, with no redetection.

        Transfers tracker ownership to TrackingService on successful adoption.
        The optional frame_provider receives the stored DetectionResult and
        returns matching FrameInput for GMC. The optional frame_observer
        receives (frame_index, elapsed_ns) for successful TrackingService.update
        calls only; its overhead and DB/image loading are excluded from that
        interval. Each frame commits separately.
        A failure/cancellation preserves a committed prefix; never auto-retry.
        """
        if not isinstance(tracker, TrackerInterface):
            raise TypeError("Expected TrackerInterface.")
        config = getattr(tracker, "config", None)
        if config is not None and getattr(config, "emit_lifecycle", True) is not True:
            raise TrackingEvidenceError("Enable emit_lifecycle before running persisted tracking.")
        if tracker.requires_image and not callable(frame_provider):
            raise TrackingEvidenceError("Image-based tracking requires a frame_provider.")
        if frame_provider is not None and not callable(frame_provider):
            raise TypeError("frame_provider must be callable.")
        if frame_observer is not None and not callable(frame_observer):
            raise TypeError("frame_observer must be callable.")
        actual_version = getattr(tracker, "backend_version", None)
        actual_config = asdict(config) if config is not None else None
        if backend_version is not None and actual_version is not None and backend_version != actual_version:
            raise TrackingEvidenceError("Supplied backend version differs from the tracker.")
        if configuration is not None and actual_config is not None and configuration != actual_config:
            raise TrackingEvidenceError("Supplied configuration differs from the tracker.")
        version = actual_version if actual_version is not None else backend_version
        options = actual_config if actual_config is not None else (configuration if configuration is not None else {})
        with TrackingService(tracker, frame_step=frame_step) as tracking:
            with self.managed_run(
                detection_run_id=detection_run_id, tracking_session_id=tracking.tracking_session_id,
                tracker_name=tracker.tracker_name, backend_version=version, configuration=options,
                frame_step=frame_step,
            ) as run_id:
                for index in frame_indices:
                    with self._transaction() as repo:
                        source = DetectionRepository(repo.session).get_result(detection_run_id, index)
                    if source is None:
                        raise TrackingEvidenceError(f"Missing stored detection frame {index}.")
                    pixels = frame_provider(source) if frame_provider is not None else None
                    if frame_observer is None:
                        result = tracking.update(source, frame=pixels)
                    else:
                        start = perf_counter_ns()
                        result = tracking.update(source, frame=pixels)
                        elapsed = perf_counter_ns() - start
                        frame_observer(index, elapsed)
                    self.save_result(run_id, result)
            return self.get_summary(run_id)
