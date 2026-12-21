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


def test_profiled_both_trackers(saved):
    _, source, ref = saved
    dataset = TrackingReferenceDataset('benchmark-test', 'v1', 'development', (ref,))
    service = TrackingComparisonService(SessionLocal)
    result = benchmark(lambda observer: service.compare(dataset, {ref.reference_id: source},
                       {'bytetrack': {}, 'botsort': {}}, frame_observer=observer),
                       repeats=1, warmups=0, machine_id='integration', profile=True)
    assert result['schema_version'] == 2
    for row in result['profiles'][0]['frame_timings']:
        assert row['overall']['frame_count'] == len(ref.frames)
        assert row['overall']['tracker_fps'] > 0
    assert result['profiles'][0]['process_memory']['sampled_peak_bytes'] > 0
    assert regressions(result, result)['passed']


def test_profile_cli(saved, tmp_path):
    import json
    import pytest
    from scripts.benchmark_tracking import main
    from test_tracking_comparison_service import count
    _, source, ref = saved
    dataset = TrackingReferenceDataset('benchmark-test', 'v1', 'development', (ref,))
    data, plan, output = (tmp_path / n for n in ('dataset.json', 'plan.json', 'report.json'))
    data.write_text(json.dumps(dataset.to_dict()), encoding='utf-8')
    plan.write_text(json.dumps({'sources': {ref.reference_id: source},
                                'grids': {'bytetrack': {}, 'botsort': {}}}), encoding='utf-8')
    args = ['--dataset', str(data), '--plan', str(plan), '--output', str(output),
            '--machine-id', 'integration', '--repeats', '1', '--warmups', '0']
    before = count(source)
    assert main(args) == 0
    assert count(source) == before + 2
    report = json.loads(output.read_text(encoding='utf-8'))
    assert report['schema_version'] == 2
    with pytest.raises(SystemExit):
        main(args)
    assert count(source) == before + 2
    assert json.loads(output.read_text(encoding='utf-8')) == report
