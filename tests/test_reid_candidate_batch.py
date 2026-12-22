from dataclasses import FrozenInstanceError, replace
from random import Random

import pytest

from src.detection.models import BoundingBox, Detection, DetectionResult
from src.reid import (
    CandidatePolicy, TrackEndpoint, TrackKey, TrackSpan, collect_track_spans,
    generate_continuity_candidates, propose_continuity,
)
from src.tracking.models import ObservationSource, TrackObservation, TrackingResult, TrackState


def span(track, first=0, last=None, x=10, end_x=None, video=1, session='s'):
    last = first if last is None else last
    end_x = x if end_x is None else end_x
    key = TrackKey(video, session, track)
    return TrackSpan(TrackEndpoint(key, first, float(first), x, 10),
                     TrackEndpoint(key, last, float(last), end_x, 10))


def policy(**kwargs):
    return CandidatePolicy(**({'max_gap_seconds': 2, 'max_distance_pixels': 20} | kwargs))


def pairs(batch):
    return [(r.proposal.previous.key.tracker_id, r.proposal.following.key.tracker_id)
            for r in batch.candidates]


@pytest.mark.parametrize('kwargs',[
    {'max_gap_seconds': 0}, {'max_gap_seconds': float('nan')},
    {'max_gap_seconds': True}, {'max_distance_pixels': float('inf')},
    {'max_distance_pixels': -1}, {'max_input_spans': False},
    {'max_pair_checks': 0}, {'max_candidates': 1.5},
])
def test_policy_validation(kwargs):
    with pytest.raises(ValueError):
        policy(**kwargs)


@pytest.mark.parametrize('last',[span(2).last, span(1,0,x=11).last,
                                span(1,0).last, TrackEndpoint(TrackKey(1,'s',1),2,0,10,10)])
def test_invalid_span(last):
    with pytest.raises(ValueError):
        TrackSpan(span(1,1).first,last)


def test_single_and_empty():
    empty = generate_continuity_candidates([], policy())
    assert empty.input_count == empty.unique_track_count == empty.pair_checks == 0
    one = generate_continuity_candidates([span(1)], policy())
    assert one.unique_track_count == 1 and not one.candidates


def test_ordered_nonoverlapping_candidates():
    p = generate_continuity_candidates([span(1,0,1), span(2,2,3), span(3,1,3)], policy())
    assert pairs(p) == [(1,2)]
    assert p.candidates[0].proposal.status == 'pending'
    assert p.candidates[0].rank == 1


def test_boundary_and_diagnostics():
    p = generate_continuity_candidates([span(1,0), span(2,2,x=30), span(3,2,x=31)], policy())
    assert pairs(p) == [(1,2)]
    assert p.pair_checks == 2 and p.rejected_pair_count == 1
    assert p.eligible_count == 1 and p.omitted_candidate_count == 0


def test_duplicate_dedup_and_stability():
    a,b = span(1),span(2,1)
    p = generate_continuity_candidates([a,b,a],policy())
    q = generate_continuity_candidates([b,a],policy())
    assert p.duplicate_span_count == 1
    assert p.candidates == q.candidates
    assert len(p.candidates[0].candidate_id) == 64


def test_conflicting_span():
    with pytest.raises(ValueError, match='Conflicting'):
        generate_continuity_candidates([span(1),span(1,x=20)],policy())


@pytest.mark.parametrize('b',[span(2,1,video=2),span(2,1,session='other')])
def test_scope(b):
    with pytest.raises(ValueError,match='one video'):
        generate_continuity_candidates([span(1),b],policy())


def test_ranking_and_cap():
    spans = [span(1,0),span(3,1,x=14),span(2,1,x=12),span(4,2)]
    batch = generate_continuity_candidates(spans,policy(max_candidates=2))
    assert pairs(batch) == [(1,2),(2,4)]
    # 1->2, 1->3, 1->4, 2->4, 3->4; gaps then distance then IDs.
    assert batch.eligible_count == 5 and batch.omitted_candidate_count == 3
    assert [c.rank for c in batch.candidates] == [1,2]


def test_tie_break_and_numeric_hash():
    a,b,c = span(1,0,x=0),span(2,1,x=0),span(3,1,x=0)
    p = generate_continuity_candidates([c,b,a],policy())
    q = generate_continuity_candidates([a,span(2,1,x=-0.),c],policy())
    assert pairs(p) == [(1,2),(1,3)]
    assert p.candidates == q.candidates


def test_distinct_evidence_hash():
    p = generate_continuity_candidates([span(1),span(2,1)],policy())
    q = generate_continuity_candidates([span(1),span(2,1,x=11)],policy())
    assert p.candidates[0].candidate_id != q.candidates[0].candidate_id


def test_input_limit_counts_duplicates():
    with pytest.raises(ValueError, match='Input span'):
        generate_continuity_candidates([span(1),span(1)],policy(max_input_spans=1))


def test_pair_budget_fail_closed():
    with pytest.raises(ValueError, match='no partial'):
        generate_continuity_candidates([span(1),span(2,1),span(3,1)],policy(max_pair_checks=1))


def test_window_excludes_far_pairs():
    batch = generate_continuity_candidates([span(i,i*10) for i in range(100)],
                                           policy(max_pair_checks=1))
    assert batch.pair_checks == 0


def test_invalid_input():
    with pytest.raises(ValueError,match='TrackSpan'):
        generate_continuity_candidates([None],policy())
    with pytest.raises(ValueError,match='CandidatePolicy'):
        generate_continuity_candidates([],None)


def test_immutable():
    batch = generate_continuity_candidates([span(1),span(2,1)],policy())
    with pytest.raises(FrozenInstanceError):
        batch.candidates[0].rank = 2


def test_matches_brute_force_reference():
    rng = Random(96)
    spans = [span(i,t,t+rng.randrange(3),x=rng.randrange(100))
             for i,t in enumerate(rng.randrange(12) for _ in range(50))]
    opts = policy(max_candidates=10000)
    expected = []
    for a in spans:
        for b in spans:
            p = propose_continuity(a.last,b.first,max_gap_seconds=opts.max_gap_seconds,
                                   max_distance_pixels=opts.max_distance_pixels)
            if p:
                expected.append(p)
    expected.sort(key=lambda p:(p.gap_seconds,p.distance_pixels,p.previous.key.tracker_id,
                                p.following.key.tracker_id))
    rng.shuffle(spans)
    result = generate_continuity_candidates(spans,opts)
    assert tuple(c.proposal for c in result.candidates) == tuple(expected)


def tracking_frame(i, tracks=(), *, session='s', width=100):
    detections, observations = [], []
    for track, name, x in tracks:
        d=Detection(BoundingBox(x,0,x+10,20),0,name,.9)
        observations.append(TrackObservation.from_detection(track,d,len(detections)))
        detections.append(d)
    dr=DetectionResult(i,float(i),width,100,tuple(detections),'test',0)
    return TrackingResult.from_detection_result(
        dr, tracker_name='test',tracking_session_id=session,observations=observations,
        processing_time_ms=0)


def test_collect_and_generate():
    frames = [tracking_frame(0,[(1,'person',0),(4,'car',30)]),
              tracking_frame(1,[(1,'person',5)]),
              tracking_frame(2,[(2,'person',10)]),
              tracking_frame(3,[(2,'person',15)])]
    spans = collect_track_spans(7,frames)
    assert [s.key.tracker_id for s in spans] == [1,2]
    assert (spans[0].first.x,spans[0].last.x,spans[0].last.y) == (5,10,20)
    assert spans[1].first.frame_index == 2
    batch=generate_continuity_candidates(spans,policy())
    assert pairs(batch)==[(1,2)] and batch.candidates[0].proposal.previous.key.video_id==7


def test_collect_excludes_non_detector_evidence():
    frame=tracking_frame(1)
    predicted=TrackObservation(1,0,'person',BoundingBox(1,1,5,5),
                               ObservationSource.PREDICTED,TrackState.TRACKED)
    frame=replace(frame,observations=(predicted,))
    assert collect_track_spans(1,[frame])==()


@pytest.mark.parametrize('frames',[
    [tracking_frame(1),tracking_frame(1)],
    [tracking_frame(2),tracking_frame(1)],
    [tracking_frame(1),tracking_frame(2,session='other')],
    [tracking_frame(1),tracking_frame(2,width=101)],
    [tracking_frame(1),replace(tracking_frame(2),timestamp=1.)],
    [None],
])
def test_collect_errors(frames):
    with pytest.raises(ValueError):
        collect_track_spans(1,frames)


def test_collect_limits():
    with pytest.raises(ValueError,match='limit'):
        collect_track_spans(1,[tracking_frame(1,[(1,'person',0),(2,'person',10)])],max_tracks=1)
    with pytest.raises(ValueError,match='video'):
        collect_track_spans(0,[])
    assert collect_track_spans(1,[])==()
