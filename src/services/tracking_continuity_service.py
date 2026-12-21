"""Read-only error audit of a completed, provenance-aligned tracking run."""
from dataclasses import dataclass

from src.services.tracking_reference_service import TrackingReferenceRun, TrackingReferenceService
from src.tracking.continuity import TrackingContinuityAnalysis, analyze_tracking_continuity
from src.tracking.evaluation import TrackingEvaluationOptions
from src.tracking.evaluation_reference import TrackingReferenceDataset, TrackingReferenceError


@dataclass(frozen=True)
class TrackingContinuityReport:
    schema_version: int
    dataset_id: str
    dataset_version: str
    dataset_split: str
    dataset_sha256: str
    reference_origin: str
    run: TrackingReferenceRun
    excluded_frames: int
    analysis: TrackingContinuityAnalysis


class TrackingContinuityService:
    def __init__(self, session_factory):
        self._reference_service = TrackingReferenceService(session_factory)

    def analyze_run(self, run_id: int, dataset: TrackingReferenceDataset, reference_id: str,
                    options: TrackingEvaluationOptions | None = None) -> TrackingContinuityReport:
        if not isinstance(dataset,TrackingReferenceDataset):
            raise TypeError("Expected TrackingReferenceDataset.")
        reference = next((r for r in dataset.sequences if r.reference_id==reference_id),None)
        if reference is None:
            raise TrackingReferenceError("Reference ID not found in dataset.")
        prepared = self._reference_service.prepare_run(run_id,reference)
        return TrackingContinuityReport(
            1,dataset.dataset_id,dataset.dataset_version,dataset.split,dataset.content_sha256,
            reference.origin,prepared.run,prepared.excluded_frame_count,
            analyze_tracking_continuity(reference,prepared.results,options),
        )
