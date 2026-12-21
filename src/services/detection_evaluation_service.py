"""Read-only evaluation of a completed persisted detection run."""

from dataclasses import dataclass
from typing import Callable

from sqlalchemy import text
from sqlalchemy.orm import Session

from src.database.repositories import DetectionRepository, DetectionRunNotFoundError
from src.detection.evaluation import (
    DetectionEvaluationMetrics, DetectionEvaluationOptions, evaluate_detections,
)
from src.detection.evaluation_reference import DetectionEvaluationError, DetectionReference


@dataclass(frozen=True)
class EvaluationRunProvenance:
    run_id: int
    video_id: int
    status: str
    backend: str
    model_name: str
    model_version: str
    weights_sha256: str | None
    source_sha256: str
    configuration: dict
    environment: dict
    timestamp_basis: str
    finished_at: str | None


@dataclass(frozen=True)
class DetectionEvaluationReport:
    run: EvaluationRunProvenance
    reference_id: str
    reference_version: str
    reference_sha256: str
    stored_run_frames: int
    excluded_unreviewed_frames: int
    metrics: DetectionEvaluationMetrics


class DetectionEvaluationService:
    """Load an immutable prediction/reference snapshot and evaluate outside DB."""

    def __init__(self, session_factory: Callable[[], Session], *, read_batch_size: int = 256):
        if not callable(session_factory):
            raise TypeError("session_factory must create a fresh Session.")
        if (isinstance(read_batch_size, bool) or not isinstance(read_batch_size, int)
                or not 1 <= read_batch_size <= 500):
            raise ValueError("read_batch_size must be an integer from 1 to 500.")
        self._session_factory = session_factory
        self._read_batch_size = read_batch_size

    def evaluate_run(
        self, run_id: int, reference: DetectionReference,
        options: DetectionEvaluationOptions | None = None,
    ) -> DetectionEvaluationReport:
        if not isinstance(reference, DetectionReference):
            raise TypeError("Expected DetectionReference.")
        if options is not None and not isinstance(options, DetectionEvaluationOptions):
            raise TypeError("Expected DetectionEvaluationOptions.")
        with self._session_factory() as session, session.begin():
            # PostgreSQL repeatable-read, read-only snapshot across paged queries.
            session.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY"))
            repo = DetectionRepository(session)
            run = repo.get_run(run_id)
            if run is None:
                raise DetectionRunNotFoundError(f"Detection run {run_id} does not exist.")
            if run.status != "completed":
                raise DetectionEvaluationError("Only completed detection runs can be evaluated.")
            if run.video_id != reference.video_id:
                raise DetectionEvaluationError("Reference video ID differs from detection run.")
            if run.source_sha256 is None or run.source_sha256 != reference.source_sha256:
                raise DetectionEvaluationError("Reference source SHA-256 must match the persisted run.")
            snapshot = EvaluationRunProvenance(
                run.id, run.video_id, run.status, run.backend, run.model_name, run.model_version,
                run.weights_sha256, run.source_sha256, run.configuration, run.environment,
                run.timestamp_basis, run.finished_at.isoformat() if run.finished_at is not None else None,
            )
            frame_indices = [frame.frame_index for frame in reference.frames]
            stored_count = repo.count_frames(run.id)
            results = []
            for start in range(0, len(frame_indices), self._read_batch_size):
                requested = frame_indices[start:start + self._read_batch_size]
                loaded = repo.get_results_for_frames(run.id, requested)
                if [item.frame_index for item in loaded] != requested:
                    loaded_ids = {item.frame_index for item in loaded}
                    missing = [idx for idx in requested if idx not in loaded_ids]
                    raise DetectionEvaluationError(
                        f"Run did not process approved reference frame(s): {missing[:10]}. "
                        "Unprocessed frames are not empty detections."
                    )
                results.extend(loaded)
        # No DB transaction spans calculation, and nothing is written to the DB.
        metrics = evaluate_detections(reference, results, options)
        return DetectionEvaluationReport(snapshot, reference.reference_id, reference.reference_version,
                                         reference.content_sha256, stored_count,
                                         stored_count - metrics.evaluated_frames, metrics)
