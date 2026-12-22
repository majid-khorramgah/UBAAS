from dataclasses import FrozenInstanceError
import pytest
from src.reid import EvaluationCounts, calculate_evaluation_metrics


def test_known_counts():
    m = calculate_evaluation_metrics(EvaluationCounts(3, 1, 2, 4, 2, 4))
    assert m.precision == .75
    assert m.recall == .6
    assert m.f1 == pytest.approx(2/3)
    assert m.specificity == .8
    assert m.accuracy == .7
    assert m.negative_predictive_value == pytest.approx(2/3)
    assert m.labelled_prediction_coverage == .4
    assert m.labelled_reference_count == 10
    assert m.prediction_count == 10


@pytest.mark.parametrize('counts,expected', [
    ((0,0,0,0,0,0), (None,None,None,None,None,None,None)),
    ((0,0,0,0,1,2), (None,None,None,None,None,None,0)),
    ((0,0,2,0,0,0), (None,0,0,None,0,0,None)),
    ((0,2,0,0,0,0), (0,None,0,0,0,None,1)),
    ((2,0,0,3,0,0), (1,1,1,1,1,1,1)),
    ((0,0,0,3,0,0), (None,None,None,1,1,1,None)),
])
def test_edge_cases(counts, expected):
    m = calculate_evaluation_metrics(EvaluationCounts(*counts))
    assert (m.precision,m.recall,m.f1,m.specificity,m.accuracy,
            m.negative_predictive_value,m.labelled_prediction_coverage) == expected


@pytest.mark.parametrize('index', range(6))
@pytest.mark.parametrize('bad', [-1, True, 1.5, '1', None])
def test_invalid_count(index, bad):
    values = [0]*6
    values[index] = bad
    with pytest.raises(ValueError):
        calculate_evaluation_metrics(EvaluationCounts(*values))


def test_invalid_input():
    with pytest.raises(ValueError):
        calculate_evaluation_metrics(None)


def test_immutable():
    m = calculate_evaluation_metrics(EvaluationCounts(1,0,0,0,0,0))
    with pytest.raises(FrozenInstanceError):
        m.precision = 0
