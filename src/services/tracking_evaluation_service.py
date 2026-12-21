"""Provenance-preserving, read-only tracking evaluation for completed runs."""
from dataclasses import dataclass

from src.services.tracking_reference_service import TrackingReferenceRun, TrackingReferenceService
from src.tracking.evaluation import TrackingEvaluationMetrics, TrackingEvaluationOptions, evaluate_tracking
from src.tracking.evaluation_reference import TrackingReferenceDataset, TrackingReferenceError


@dataclass(frozen=True)
class TrackingEvaluationReport:
    schema_version: int
    dataset_id: str
    dataset_version: str
    dataset_split: str
    dataset_sha256: str
    reference_origin: str
    run: TrackingReferenceRun
    excluded_frames: int
    metrics: TrackingEvaluationMetrics


class TrackingEvaluationService:
    def __init__(self, session_factory):
        self._reference_service = TrackingReferenceService(session_factory)

    def evaluate_run(self, run_id: int, dataset: TrackingReferenceDataset, reference_id: str,
                     options: TrackingEvaluationOptions | None = None) -> TrackingEvaluationReport:
        if not isinstance(dataset, TrackingReferenceDataset):
            raise TypeError("Expected TrackingReferenceDataset.")
        reference = next((r for r in dataset.sequences if r.reference_id == reference_id), None)
        if reference is None:
            raise TrackingReferenceError("Reference ID not found in dataset.")
        prepared = self._reference_service.prepare_run(run_id, reference)
        metrics = evaluate_tracking(reference, prepared.results, options)
        return TrackingEvaluationReport(
            1, dataset.dataset_id, dataset.dataset_version, dataset.split, dataset.content_sha256,
            reference.origin, prepared.run, prepared.excluded_frame_count, metrics,
        )
