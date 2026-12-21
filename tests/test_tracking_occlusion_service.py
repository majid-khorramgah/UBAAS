"""Integration against the existing persisted ByteTrack fixture."""
from dataclasses import replace
import json
import pytest
from test_tracking_reference_service import saved
from src.database.connection import SessionLocal
from src.services.tracking_reference_service import TrackingReferenceService
from src.services.tracking_occlusion_service import TrackingOcclusionService
from src.tracking.evaluation_reference import TrackingReferenceDataset, TrackingReferenceError
from src.tracking.occlusion import analyze_tracking_occlusion


def test_persisted_equivalence(saved):
    run, _, ref = saved
    ds = TrackingReferenceDataset('occlusion-test','v1','development',(ref,))
    report = TrackingOcclusionService(SessionLocal).analyze_run(run,ds,ref.reference_id,recovery_window=3)
    prepared = TrackingReferenceService(SessionLocal).prepare_run(run,ref)
    assert report['analysis'] == analyze_tracking_occlusion(ref,prepared.results,recovery_window=3)
    assert report['dataset_sha256'] == ds.content_sha256
    assert json.loads(json.dumps(report,allow_nan=False))['schema_version'] == 2


def test_wrong_hash(saved):
    run, _, ref = saved
    ref = replace(ref,source_sha256='b'*64)
    ds = TrackingReferenceDataset('occlusion-test','v1','development',(ref,))
    with pytest.raises(TrackingReferenceError):
        TrackingOcclusionService(SessionLocal).analyze_run(run,ds,ref.reference_id)
