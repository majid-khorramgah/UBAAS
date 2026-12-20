"""Detection run lifecycle and bounded, committed batches of raw predictions."""

from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Callable, Iterator

from sqlalchemy.orm import Session

from src.database.models import DetectionRun
from src.database.repositories import DetectionRepository
from src.detection.models import DetectionResult
from src.detection.provenance import DetectionRunProvenance
from src.services.exceptions import ValidationError


class InvalidDetectionRunStateError(ValidationError):
    """The operation is not permitted in the current run state."""


class DetectionRunCancelled(ValidationError):
    """Cooperative cancellation signal for a managed detection run."""


@dataclass(frozen=True)
class DetectionRunState:
    run_id: int
    video_id: int
    status: str
    started_at: datetime | None
    finished_at: datetime | None


@dataclass(frozen=True)
class DetectionRunSummary:
    state: DetectionRunState
    processed_frames: int
    detection_count: int
    empty_frames: int
    total_processing_time_ms: float
    last_frame_index: int | None


@dataclass(frozen=True)
class SavedDetectionFrame:
    frame_id: int
    frame_index: int
    detection_count: int


class DetectionPersistenceService:
    """Own short transactions via a factory returning a fresh Session.

    Inference and file I/O happen outside transactions. Returned values are
    immutable snapshots, not ORM entities tied to a closed session.
    """

    def __init__(
        self, session_factory: Callable[[], Session], *, max_batch_size: int = 128,
    ) -> None:
        if not callable(session_factory):
            raise TypeError("session_factory must create a fresh Session.")
        if isinstance(max_batch_size, bool) or not isinstance(max_batch_size, int) or max_batch_size <= 0:
            raise ValueError("max_batch_size must be a positive integer.")
        self._session_factory = session_factory
        self.max_batch_size = max_batch_size

    @contextmanager
    def _transaction(self) -> Iterator[DetectionRepository]:
        with self._session_factory() as session, session.begin():
            yield DetectionRepository(session)

    @staticmethod
    def _state(run: DetectionRun) -> DetectionRunState:
        return DetectionRunState(run.id, run.video_id, run.status, run.started_at, run.finished_at)

    @staticmethod
    def _create(repo: DetectionRepository, video_id: int, provenance: DetectionRunProvenance) -> DetectionRun:
        if not isinstance(provenance, DetectionRunProvenance):
            raise TypeError("Expected DetectionRunProvenance.")
        return repo.create_run(
            video_id=video_id, backend=provenance.backend, model_name=provenance.model_name,
            model_version=provenance.model_version, configuration=provenance.configuration,
            environment=provenance.environment, timestamp_basis=provenance.timestamp_basis,
            weights_sha256=provenance.weights_sha256, source_sha256=provenance.source_sha256,
        )

    @staticmethod
    def _transition(repo: DetectionRepository, run: DetectionRun, target: str) -> DetectionRunState:
        allowed = {
            "pending": {"running", "cancelled"},
            "running": {"completed", "failed", "cancelled"},
        }
        if target not in allowed.get(run.status, set()):
            raise InvalidDetectionRunStateError(f"Cannot change {run.status} to {target}.")
        now = datetime.now(timezone.utc)
        if target == "running":
            run.started_at = now
        else:
            # Pending cancellation records a zero-duration lifecycle, not inference.
            if run.started_at is None:
                run.started_at = now
            run.finished_at = max(now, run.started_at)
        run.status = target
        repo.session.flush()
        return DetectionPersistenceService._state(run)

    def create_run(self, video_id: int, provenance: DetectionRunProvenance) -> DetectionRunState:
        """Commit a pending run without starting it."""
        with self._transaction() as repo:
            return self._state(self._create(repo, video_id, provenance))

    def open_run(self, video_id: int, provenance: DetectionRunProvenance) -> DetectionRunState:
        """Create and start a run atomically before performing inference."""
        with self._transaction() as repo:
            run = self._create(repo, video_id, provenance)
            return self._transition(repo, run, "running")

    def start_run(self, run_id: int) -> DetectionRunState:
        with self._transaction() as repo:
            return self._transition(repo, repo.lock_run(run_id), "running")

    def complete_run(self, run_id: int) -> DetectionRunState:
        with self._transaction() as repo:
            return self._transition(repo, repo.lock_run(run_id), "completed")

    def fail_run(self, run_id: int) -> DetectionRunState:
        with self._transaction() as repo:
            return self._transition(repo, repo.lock_run(run_id), "failed")

    def cancel_run(self, run_id: int) -> DetectionRunState:
        with self._transaction() as repo:
            return self._transition(repo, repo.lock_run(run_id), "cancelled")

    def save_result(self, run_id: int, result: DetectionResult) -> SavedDetectionFrame:
        return self.save_results(run_id, (result,))[0]

    def save_results(
        self, run_id: int, results: list[DetectionResult] | tuple[DetectionResult, ...],
    ) -> tuple[SavedDetectionFrame, ...]:
        """Commit a whole bounded batch or none of it; prior batches stay durable."""
        if not isinstance(results, (list, tuple)) or not 1 <= len(results) <= self.max_batch_size:
            raise ValueError(f"Provide a nonempty list/tuple of up to {self.max_batch_size} results.")
        with self._transaction() as repo:
            run = repo.lock_run(run_id)
            if run.status != "running":
                raise InvalidDetectionRunStateError("Only running runs accept results through the service.")
            saved = []
            for result in results:
                frame = repo.save_result(run_id, result)
                saved.append(SavedDetectionFrame(frame.id, frame.frame_index, len(frame.detections)))
            return tuple(saved)

    def get_summary(self, run_id: int) -> DetectionRunSummary | None:
        """Return persisted progress (not inferred coverage or percent complete)."""
        with self._transaction() as repo:
            row = repo.get_run_statistics(run_id)
            if row is None:
                return None
            run, frames, detections, empty, time_ms, last_index = row
            return DetectionRunSummary(self._state(run), int(frames), int(detections), int(empty),
                                       float(time_ms), last_index)

    @contextmanager
    def managed_run(
        self, video_id: int, provenance: DetectionRunProvenance,
    ) -> Iterator[int]:
        """Start and finalize a run around caller-controlled inference.

        Normal exit completes; explicit cancellation/KeyboardInterrupt cancels;
        other Exceptions fail. Previously committed batches remain. If the
        terminal write also fails, preserve the original error with a note.
        """
        run_id = self.open_run(video_id, provenance).run_id
        try:
            yield run_id
            self.complete_run(run_id)
        except (DetectionRunCancelled, KeyboardInterrupt) as exc:
            self._finalize_after_error(run_id, self.cancel_run, exc)
            raise
        except Exception as exc:
            self._finalize_after_error(run_id, self.fail_run, exc)
            raise

    @staticmethod
    def _finalize_after_error(run_id, finalize, original_error):
        try:
            finalize(run_id)
        except Exception as finalization_error:
            original_error.add_note(
                f"Run {run_id} terminal status could not be confirmed "
                f"({type(finalization_error).__name__}); inspect persisted state."
            )
