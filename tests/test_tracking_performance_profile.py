"""Controlled clocks and memory interfaces; no hardware speed assertions."""
from copy import deepcopy
from types import SimpleNamespace as N
import json
import numpy as np
import pytest
from scipy.optimize import linear_sum_assignment

from src.tracking._identity_assignment import maximum_identity_matches
from src.tracking.evaluation_reference import TrackingReferenceError
from src.tracking.performance_profile import FrameTimings, ProcessMemory, CudaMemory, latency_summary
from src.tracking.performance import benchmark, regressions
from test_tracking_performance import report
from test_tracking_evaluation import gt, pr, scores, OTHER


def test_latency_quantiles():
    result = latency_summary([1_000_000, 4_000_000, 2_000_000, 3_000_000])
    assert result['mean_ms'] == result['median_ms'] == 2.5
    assert result['p95_ms'] == result['p99_ms'] == 4
    assert result['tracker_fps'] == 400
    assert result['first_half_mean_ms'] == 2.5
    assert result['last_half_mean_ms'] == 2.5


@pytest.mark.parametrize('values', [[], [0], [-1], [1.5], [True]])
def test_invalid_durations(values):
    with pytest.raises(ValueError):
        latency_summary(values)


def test_frame_coverage():
    timings = FrameTimings()
    timings.observe(0, 'a', 10, 100)
    timings.observe(0, 'a', 12, 200)
    assert timings.summary({'candidates': [{}], 'sources': {'a': {'frame_count': 2}}})[0]['overall']['frame_count'] == 2
    with pytest.raises(ValueError, match='chronological'):
        timings.observe(0, 'a', 12, 200)
    with pytest.raises(ValueError, match='coverage'):
        timings.summary({'candidates': [{}], 'sources': {'a': {'frame_count': 3}}})


def test_process_samples():
    with ProcessMemory(.05, process=N(memory_info=lambda: N(rss=1234))) as memory:
        pass
    assert memory.summary() == {'start_bytes': 1234, 'end_bytes': 1234,
                                'sampled_peak_bytes': 1234, 'sample_count': 2}
    assert not memory.thread.is_alive()


def test_rss_cleanup_on_exception():
    with pytest.raises(RuntimeError, match='stop'):
        with ProcessMemory(.05, process=N(memory_info=lambda: N(rss=1234))) as memory:
            raise RuntimeError('stop')
    assert not memory.thread.is_alive()


def test_cuda_absent_not_zero():
    with CudaMemory(True, cuda=N(is_available=lambda: False)) as memory:
        pass
    assert memory.summary() == {'available': False, 'reason': 'cuda_unavailable', 'devices': []}


def test_cuda_opt_in_mock():
    reset = []
    cuda = N(is_available=lambda: True, device_count=lambda: 1, synchronize=lambda i: None,
             reset_peak_memory_stats=reset.append, get_device_name=lambda i: 'mock',
             get_device_properties=lambda i: N(total_memory=1000),
             memory_allocated=lambda i: 10, memory_reserved=lambda i: 20,
             max_memory_allocated=lambda i: 30, max_memory_reserved=lambda i: 40)
    with CudaMemory(True, cuda=cuda) as memory:
        pass
    assert reset == [0]
    assert memory.summary()['devices'][0]['peak_reserved_bytes'] == 40


def test_disabled_cuda():
    with CudaMemory(False, cuda=object()) as memory:
        pass
    assert memory.summary()['reason'] == 'disabled'


def profiled():
    def run(observer):
        for i in range(10):
            observer(0, 'a', i, 1000*(i+1))
        return report()
    ticks = iter([0,2,3,6])
    return benchmark(run, repeats=2, warmups=0, machine_id='mock', profile=True,
                     clock=lambda: next(ticks))


def test_profile_schema_and_regression():
    r = profiled()
    assert r['schema_version'] == 2
    assert len(r['profiles']) == 2
    assert r['profiles'][0]['frame_timings'][0]['overall']['frame_count'] == 10
    assert regressions(r, r)['passed']
    json.dumps(r, allow_nan=False)


@pytest.mark.parametrize('metric', ['tracker_fps', 'mean_ms', 'median_ms', 'p95_ms', 'p99_ms', 'rss'])
def test_profile_regression(metric):
    r = profiled()
    current = deepcopy(r)
    for p in current['profiles']:
        if metric == 'rss':
            p['process_memory']['sampled_peak_bytes'] *= 2
        else:
            p['frame_timings'][0]['overall'][metric] *= .5 if metric == 'tracker_fps' else 2
    assert not regressions(r, current)['passed']


def test_profile_incompatible():
    r = profiled()
    other = deepcopy(r)
    other['profile_config']['rss_interval_seconds'] = .5
    with pytest.raises(ValueError, match='Incompatible'):
        regressions(r, other)


@pytest.mark.parametrize('seed', range(5))
def test_component_matches_dense(seed):
    rng = np.random.default_rng(seed)
    for shape in [(2, 7), (8, 3), (7, 7)]:
        matrix = rng.integers(0, 8, size=shape)
        matrix[rng.random(shape) < .6] = 0
        sparse = {(int(r), int(c)): int(matrix[r,c]) for r,c in zip(*np.nonzero(matrix))}
        x,y = linear_sum_assignment(matrix, maximize=True)
        assert maximum_identity_matches(sparse) == int(matrix[x,y].sum())


def test_component_guard():
    with pytest.raises(TrackingReferenceError, match='resource limit'):
        maximum_identity_matches({(1,1):1,(1,2):1,(2,2):1}, max_cells=3)


def test_dense_sparse_metric_equivalence(monkeypatch):
    import src.tracking.evaluation as e
    rng = np.random.default_rng(23)
    for _ in range(10):
        g = [tuple(gt(i+100, OTHER if rng.random() < .5 else gt().bbox) for i in range(3) if rng.random() > .2)
             for _ in range(5)]
        p = [tuple(pr(i+1, OTHER if rng.random() < .5 else gt().bbox) for i in range(3) if rng.random() > .2)
             for _ in range(5)]
        monkeypatch.setattr(e, '_DENSE_GLOBAL_CELLS', 250000)
        old = scores(g,p)
        monkeypatch.setattr(e, '_DENSE_GLOBAL_CELLS', 0)
        assert scores(g,p) == old


def test_long_sequence_disconnected_identities(monkeypatch):
    import src.tracking.evaluation as e
    # More than ten million global cells; one local pair per frame;
    # direct model construction avoids the fixture allocating large detection-index counts.
    from test_tracking_evaluation import scene
    from dataclasses import replace
    n = 3200
    ref, results = scene([(gt(100+i),) for i in range(n)],
                         [(replace(pr(i+1), detection_index=0),) for i in range(n)])
    score = e.evaluate_tracking(ref, results).overall
    assert score.reference_tracks == score.prediction_tracks == n
    assert score.identity.idtp == n and score.identity.idf1 == 1
    assert score.hota.hota == 1
