from copy import deepcopy
import pytest
from src.tracking.performance import benchmark, regressions


def report():
    return {'experiment': {'candidates': [{}], 'sources': {'a': {'frame_count': 10}}},
            'trials': [{'summary': {'continuity': {'identity_switches': 0, 'fragmentations': 0},
                                   'recovery': {'occlusion': {'recovery_rate': None}}}}],
            'ranking': [{'trial_index': 0, 'macro_hota': .9, 'macro_idf1': .8}]}


def sample():
    ticks = iter([0, 1, 2, 4, 5, 8])
    return benchmark(report, repeats=2, warmups=1, machine_id='test', clock=lambda: next(ticks))


def test_timing():
    r = sample()
    assert r['elapsed_seconds'] == [2, 3]
    assert r['effective_fps'] == 4
    assert r['p95_seconds'] == 3
    assert r['mean_seconds'] == 2.5
    assert r['peak_python_bytes'] > 0


def test_identical():
    r = sample()
    assert regressions(r, r)['passed']


@pytest.mark.parametrize('key', ['machine_id', 'experiment_sha256', 'environment', 'repeats'])
def test_incompatible(key):
    r = sample(); s = deepcopy(r); s[key] = 'different'
    with pytest.raises(ValueError, match='Incompatible'):
        regressions(r, s)


@pytest.mark.parametrize('key,value', [('effective_fps', 1), ('mean_seconds', 10), ('p95_seconds', 10), ('peak_python_bytes', 10**12)])
def test_performance_regression(key, value):
    r = sample(); s = deepcopy(r); s[key] = value
    assert not regressions(r, s)['passed']


@pytest.mark.parametrize('key,value', [('hota', .5), ('idf1', .5), ('identity_switches', 1), ('fragmentations', 1), ('recovery_rate', .5)])
def test_quality_regression(key, value):
    r = sample(); s = deepcopy(r)
    for row in s['quality']:
        row[0][key] = value
    assert not regressions(r, s)['passed']


def test_changed_experiment():
    r = report(); s = deepcopy(r); s['experiment']['sources']['a']['frame_count'] = 11
    runs = iter([r,s]); ticks = iter([0,1,2,3])
    with pytest.raises(ValueError, match='changed'):
        benchmark(lambda: next(runs), repeats=2, warmups=0, machine_id='test', clock=lambda: next(ticks))


@pytest.mark.parametrize('kwargs', [{'repeats': 0}, {'warmups': -1}, {'machine_id': ''}])
def test_invalid_options(kwargs):
    with pytest.raises(ValueError):
        benchmark(report, **({'machine_id': 'test'} | kwargs))
