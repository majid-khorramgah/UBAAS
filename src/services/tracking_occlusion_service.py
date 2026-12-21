"""Provenance-aligned read-only visibility diagnostics."""
from dataclasses import asdict
from src.services.tracking_reference_service import TrackingReferenceService
from src.tracking.evaluation_reference import TrackingReferenceDataset, TrackingReferenceError
from src.tracking.occlusion import analyze_tracking_occlusion


class TrackingOcclusionService:
    def __init__(self, session_factory):
        self._reference_service = TrackingReferenceService(session_factory)

    def analyze_run(self, run_id, dataset, reference_id, options=None, *, recovery_window=5):
        if not isinstance(dataset, TrackingReferenceDataset):
            raise TypeError('Expected TrackingReferenceDataset.')
        reference = next((r for r in dataset.sequences if r.reference_id == reference_id), None)
        if reference is None:
            raise TrackingReferenceError('Reference ID not found in dataset.')
        prepared = self._reference_service.prepare_run(run_id, reference)
        return {'schema_version':2,'dataset_id':dataset.dataset_id,'dataset_version':dataset.dataset_version,
                'dataset_split':dataset.split,'dataset_sha256':dataset.content_sha256,'reference_origin':reference.origin,
                'run':asdict(prepared.run),'excluded_frames':prepared.excluded_frame_count,
                'analysis':analyze_tracking_occlusion(reference,prepared.results,options,recovery_window=recovery_window)}
