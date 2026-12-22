from dataclasses import replace
import pytest
from src.reid import (TrackKey, TrackEndpoint, TrackSpan, CandidatePolicy,
                      generate_continuity_candidates, ReferenceLabel, ContinuityPair,
                      ReferencePair, EvaluationReference, evaluate_candidates)


def pair(a, b, video=1):
    return ContinuityPair(TrackKey(video, 's', a), TrackKey(video, 's', b))


def batch():
    spans = []
    for i in range(3):
        e = TrackEndpoint(TrackKey(1, 's', i), i, float(i), 10, 10)
        spans.append(TrackSpan(e, e))
    return generate_continuity_candidates(spans, CandidatePolicy(1, 20))


def ref(*items):
    return EvaluationReference('reference-v1', 1, 's', tuple(ReferencePair(pair(a,b), label) for a,b,label in items))


def test_counts():
    r = ref((0,1,ReferenceLabel.POSITIVE), (1,2,ReferenceLabel.NEGATIVE), (0,2,ReferenceLabel.POSITIVE), (2,0,ReferenceLabel.NEGATIVE))
    c = evaluate_candidates(batch(), r)
    assert (c.true_positive,c.false_positive,c.false_negative,c.true_negative) == (1,1,1,1)


def test_unknown_not_negative():
    c = evaluate_candidates(batch(), ref((0,1,ReferenceLabel.UNCERTAIN)))
    assert (c.uncertain_predictions,c.unlabelled_predictions,c.false_positive) == (1,1,0)


def test_empty_reference():
    assert evaluate_candidates(batch(), ref()).unlabelled_predictions == 2


def test_duplicate_reference():
    with pytest.raises(ValueError):
        ref((0,1,ReferenceLabel.POSITIVE), (0,1,ReferenceLabel.NEGATIVE))


def test_wrong_scope():
    with pytest.raises(ValueError):
        evaluate_candidates(batch(), replace(ref(), video_id=2))


def test_self_pair():
    with pytest.raises(ValueError):
        pair(1,1)


def test_duplicate_prediction():
    b = batch()
    with pytest.raises(ValueError):
        evaluate_candidates(replace(b,candidates=b.candidates+b.candidates),ref())


def test_protocol():
    with pytest.raises(ValueError):
        evaluate_candidates(replace(batch(),protocol='unknown'),ref())
