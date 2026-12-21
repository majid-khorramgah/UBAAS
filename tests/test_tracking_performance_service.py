"""Database-backed end-to-end benchmark smoke test."""
from test_tracking_reference_service import saved
from src.database.connection import SessionLocal
from src.services.tracking_comparison_service import TrackingComparisonService
from src.tracking.evaluation_reference import TrackingReferenceDataset
from src.tracking.performance import benchmark, regressions


def test_real_benchmark(saved):
    _, source, ref = saved
    dataset = TrackingReferenceDataset('benchmark-test', 'v1', 'development', (ref,))
    service = TrackingComparisonService(SessionLocal)
    result = benchmark(lambda: service.compare(dataset, {ref.reference_id: source},
                       {'bytetrack': {}, 'botsort': {}}), repeats=1, warmups=0, machine_id='integration')
    assert result['frame_updates_per_repeat'] == 2 * len(ref.frames)
    assert result['effective_fps'] > 0
    assert len(result['quality'][0]) == 2
    assert regressions(result, result)['passed']
