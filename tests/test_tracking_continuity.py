"""Known-answer continuity, frame audit and strict validation regression."""
from dataclasses import replace
import json
import math
import random

import pytest

from scripts.analyze_tracking_continuity import main
from scripts.verify_tracking_continuity import scene as random_scene
from src.detection import BoundingBox
from src.tracking import (
    TrackingEvaluationOptions, TrackingReferenceError, ObservationSource,
    TrackState, analyze_tracking_continuity, evaluate_tracking,
)
from test_tracking_evaluation import BOX, OTHER, CLASSES, gt, pr, scene


def audit(g,p,options=None,**kwargs):
    return analyze_tracking_continuity(*scene(g,p,**kwargs),options)


@pytest.mark.parametrize("n",[1,2,5,20])
@pytest.mark.parametrize("step",[1,3])
def test_perfect(n,step):
    a=audit([(gt(),gt(102,OTHER))]*n,[(pr(2),pr(9,OTHER))]*n,step=step,start=13)
    c=a.overall
    assert (c.tp,c.fp,c.fn,c.identity_switches,c.fragmentations)==(2*n,0,0,0,0)
    assert c.precision==c.recall==c.mota==c.mean_matched_iou==1
    assert c.mostly_tracked==2
    assert all(r.coverage_fraction==1 for r in a.per_class[0].references)
    assert a.frame_step==step and a.per_class[0].frames[-1].frame_index==13+(n-1)*step


@pytest.mark.parametrize("kind",["empty","gt_only","pred_only","disjoint"])
def test_empty_and_disjoint(kind):
    g=() if kind in ("empty","pred_only") else (gt(),)
    p=() if kind in ("empty","gt_only") else (pr(box=OTHER),)
    c=audit([g],[p]).overall
    assert c.tp==c.identity_switches==c.fragmentations==0
    assert c.fp==len(p) and c.fn==len(g)
    assert c.mean_matched_iou is None
    assert c.mota is None if not g else c.mota==-len(p)


def test_switch_adjacent_without_fragment():
    a=audit([(gt(),)]*2,[(pr(1),),(pr(2),)],step=3,start=10)
    event,=a.per_class[0].identity_switch_events
    assert (event.previous_tracker_id,event.tracker_id)==(1,2)
    assert (event.previous_frame,event.frame_index)==(10,13)
    assert event.timestamp-event.previous_timestamp==pytest.approx(.12)
    assert event.missed_reference_samples==event.absent_reference_samples==0
    assert a.overall.identity_switches==1 and a.overall.fragmentations==0


@pytest.mark.parametrize("ids",[(1,2),(1,1),(3,4)])
@pytest.mark.parametrize("misses",[1,2,5])
def test_recovered_present_gap(ids,misses):
    old,new=ids
    a=audit([(gt(),)]*(misses+2),[(pr(old),)]+[()]*misses+[(pr(new),)],start=20,step=2)
    c=a.per_class[0]
    event,=c.recoveries
    assert event.is_fragmentation and event.missed_reference_samples==misses and event.absent_reference_samples==0
    assert (event.previous_frame,event.frame_index)==(20,20+2*(misses+1))
    assert event.first_missed_frame==22 and event.last_missed_frame==20+2*misses
    assert c.counts.fragmentations==1 and c.counts.identity_switches==int(old!=new)
    r,=c.references
    assert r.longest_consecutive_missed_samples==misses
    assert r.trailing_missed_samples==r.leading_missed_samples==0


@pytest.mark.parametrize("ids",[(1,1),(1,2)])
@pytest.mark.parametrize("absences",[1,3])
def test_absent_reference_gap_is_not_fragmentation(ids,absences):
    a=audit([(gt(),)]+[()]*absences+[(gt(),)],[(pr(ids[0]),)]+[()]*absences+[(pr(ids[1]),)])
    c=a.per_class[0]
    event,=c.recoveries
    assert not event.is_fragmentation and event.absent_reference_samples==absences
    assert event.missed_reference_samples==0 and event.first_missed_frame is None
    assert c.counts.absence_only_recoveries==1
    assert c.counts.fragmentations==0 and c.counts.identity_switches==int(ids[0]!=ids[1])
    assert c.references[0].coverage_fraction==1


def test_mixed_missed_absent_gap():
    a=audit([(gt(),),(gt(),),(),(gt(),),(gt(),)],[(pr(),),(),(),(),(pr(2),)])
    e,=a.per_class[0].recoveries
    assert e.missed_reference_samples==2 and e.absent_reference_samples==1 and e.is_fragmentation
    assert (e.first_missed_frame,e.last_missed_frame)==(1,3)
    assert a.per_class[0].references[0].longest_consecutive_missed_samples==1
    assert a.overall.identity_switches==a.overall.fragmentations==1


def test_initial_and_terminal_misses_not_fragmentation():
    a=audit([(gt(),)]*6,[(),(),(pr(),),(pr(),),(),()])
    r,=a.per_class[0].references
    assert r.leading_missed_samples==r.trailing_missed_samples==2
    assert r.first_matched_frame==2 and r.last_matched_frame==3
    assert not a.per_class[0].recoveries
    assert a.overall.fragmentations==0


def test_never_tracked_leading_convention():
    a=audit([(gt(),),(),(gt(),)],[(),(),()])
    r,=a.per_class[0].references
    assert r.leading_missed_samples==2 and r.trailing_missed_samples==0
    assert r.first_matched_frame is r.last_matched_frame is None
    assert r.tracker_ids==() and r.longest_consecutive_missed_samples==1
    assert a.overall.never_tracked==a.overall.mostly_lost==1


@pytest.mark.parametrize("n,matched,category",[(5,0,"mostly_lost"),(6,1,"mostly_lost"),(5,1,"partially_tracked"),
  (5,3,"partially_tracked"),(5,4,"mostly_tracked"),(5,5,"mostly_tracked")])
def test_coverage_threshold_boundaries(n,matched,category):
    a=audit([(gt(),)]*n,[(pr(),)]*matched+[()]*(n-matched))
    r,=a.per_class[0].references
    assert r.coverage_category==category
    assert getattr(a.overall,category)==1


def test_multiple_recoveries_and_unique_prediction_ids():
    a=audit([(gt(),)]*7,[(pr(1),),(),(pr(2),),(),(pr(1),),(pr(1),),(pr(3),)])
    r,=a.per_class[0].references
    assert r.fragmentations==2 and r.identity_switches==3 and r.tracker_ids==(1,2,3)
    assert len(a.per_class[0].recoveries)==2
    assert len(a.per_class[0].identity_switch_events)==3


def test_keep_valid_prior_match_over_better_iou():
    offset=BoundingBox(11,10,31,50)
    # First frame establishes tracker 7. Next frame tracker 9 is geometrically
    # better, but tracker 7 remains valid and should retain continuity.
    a=audit([(gt(),)]*2,[(pr(7),),(pr(7,offset),pr(9))])
    c=a.per_class[0]
    assert c.frames[1].matches[0].tracker_id==7
    assert c.frames[1].unmatched_tracker_ids==(9,)
    assert c.counts.identity_switches==0 and c.counts.fp==1


def test_invalid_prior_pair_can_switch():
    a=audit([(gt(),)]*2,[(pr(7),),(pr(7,OTHER),pr(9))])
    assert a.per_class[0].frames[1].matches[0].tracker_id==9
    assert a.overall.identity_switches==1


def test_empty_sample_resets_match_preference():
    a=audit([(gt(),)]*3,[(pr(7),),(),(pr(7,BoundingBox(11,10,31,50)),pr(9))])
    assert a.per_class[0].frames[2].matches[0].tracker_id==9
    assert a.overall.fragmentations==a.overall.identity_switches==1


def test_reference_absence_resets_match_preference():
    a=audit([(gt(),),(),(gt(),)],[(pr(7),),(),(pr(7,BoundingBox(11,10,31,50)),pr(9))])
    assert a.per_class[0].frames[2].matches[0].tracker_id==9
    assert a.overall.fragmentations==0 and a.overall.identity_switches==1


def test_two_targets_swap_identity():
    a=audit([(gt(),gt(102,OTHER))]*2,[(pr(1),pr(2,OTHER)),(pr(2),pr(1,OTHER))])
    assert a.overall.identity_switches==2 and a.overall.fragmentations==0
    assert {e.reference_track_id for e in a.per_class[0].identity_switch_events}=={101,102}


def test_one_prediction_cannot_match_twice():
    a=audit([(gt(),gt(102))],[(pr(),)])
    assert (a.overall.tp,a.overall.fn,a.overall.fp)==(1,1,0)
    assert len(a.per_class[0].frames[0].matches)==1


def test_exact_threshold():
    half=BoundingBox(10,10,20,50)
    for t,expected in [(0.5,1),(math.nextafter(.5,1),0),(1e-18,1)]:
        assert audit([(gt(),)],[(pr(box=half),)],TrackingEvaluationOptions(t)).overall.tp==expected
    assert audit([(gt(),)],[(pr(box=OTHER),)],TrackingEvaluationOptions(1e-18)).overall.tp==0


def test_mota_can_be_negative_and_not_clipped():
    a=audit([(gt(),)],[(pr(1,OTHER),pr(2,OTHER))])
    assert a.overall.mota==-2


def test_class_separation_and_pooled_counts():
    a=audit([(gt(),gt(102,OTHER,1))],[(pr(1),pr(2,BOX,1))],classes=CLASSES)
    assert (a.overall.tp,a.overall.fn,a.overall.fp)==(1,1,1)
    assert a.overall.mean_matched_iou==1
    assert a.per_class[0].counts.mostly_tracked==1 and a.per_class[1].counts.never_tracked==1


def test_large_int_ids_without_float_aliasing():
    n=2**53+1
    # prediction ids above int32 cannot use detector ordinal == tracker ID
    p=replace(pr(0),tracker_id=n)
    q=replace(pr(1),tracker_id=n+1)
    a=audit([(gt(),)]*2,[(p,),(q,)])
    assert a.per_class[0].identity_switch_events[0].previous_tracker_id==n
    assert a.overall.identity_switches==1


@pytest.mark.parametrize("tentative,predicted",[(False,False),(True,False),(False,True),(True,True)])
def test_shared_selection_and_coverage(tentative,predicted):
    ref,results=scene([(gt(),)],[(pr(1),pr(2,state=TrackState.TENTATIVE),
        pr(3,source=ObservationSource.PREDICTED,state=TrackState.LOST),
        pr(4,source=ObservationSource.PREDICTED,state=TrackState.TENTATIVE),
        pr(5,box=None,source=ObservationSource.UNOBSERVED,state=TrackState.LOST),pr(6,cls=2))])
    options=TrackingEvaluationOptions(.5,tentative,predicted)
    a=analyze_tracking_continuity(ref,results,options)
    m=evaluate_tracking(ref,results,options)
    assert a.coverage==m.coverage
    assert a.overall.tp+a.overall.fp==a.coverage.evaluated


@pytest.mark.parametrize("kind",["missing","extra","reverse","duplicate","width","timestamp","session","tracker","detector","taxonomy","class_change"])
def test_alignment_validation(kind):
    ref,p=scene([(gt(),)]*2,[(pr(),)]*2,classes=CLASSES)
    if kind=="missing": p=p[:1]
    if kind=="extra": p=p+p
    if kind=="reverse": p=p[::-1]
    if kind=="duplicate": p=(p[0],p[0])
    if kind=="width": p=(p[0],replace(p[1],frame_width=101))
    if kind=="timestamp": p=(p[0],replace(p[1],timestamp=0))
    if kind=="session": p=(p[0],replace(p[1],tracking_session_id="other"))
    if kind=="tracker": p=(p[0],replace(p[1],tracker_name="other"))
    if kind=="detector": p=(p[0],replace(p[1],detection_model_name="other"))
    if kind=="taxonomy": p=(p[0],replace(p[1],observations=(replace(pr(),class_name="pedestrian"),)))
    if kind=="class_change": p=(p[0],replace(p[1],observations=(pr(cls=1),)))
    with pytest.raises(TrackingReferenceError):
        analyze_tracking_continuity(ref,p)


@pytest.mark.parametrize("seed",range(12))
def test_event_and_count_invariants_random(seed):
    ref,pred,_=random_scene(random.Random(seed),seed)
    a=analyze_tracking_continuity(ref,pred)
    assert a==analyze_tracking_continuity(ref,pred)
    for c in a.per_class:
        assert c.counts.tp==sum(len(f.matches) for f in c.frames)==sum(r.matched_samples for r in c.references)
        assert c.counts.fn==sum(len(f.missed_reference_ids) for f in c.frames)==sum(r.missed_samples for r in c.references)
        assert c.counts.fp==sum(len(f.unmatched_tracker_ids) for f in c.frames)
        assert c.counts.identity_switches==len(c.identity_switch_events)
        assert c.counts.fragmentations==sum(e.is_fragmentation for e in c.recoveries)
        assert c.counts.absence_only_recoveries==sum(not e.is_fragmentation for e in c.recoveries)
        assert all(e.frame_index-e.previous_frame==a.frame_step*(1+e.missed_reference_samples+e.absent_reference_samples)
                   for e in c.recoveries)


def test_cli_known_answer_and_no_overwrite(tmp_path,capsys):
    path=tmp_path/"audit.json"
    assert main(["demo","--output",str(path)])==0
    d=json.loads(path.read_text())
    assert d==json.loads(capsys.readouterr().out)
    c=d["analysis"]["overall"]
    assert c["identity_switches"]==2
    assert c["fragmentations"]==1 and c["absence_only_recoveries"]==1
    assert (c["tp"],c["fp"],c["fn"],c["mota"])==(4,0,1,.4)
    previous=path.read_bytes()
    assert main(["demo","--output",str(path)])==1 and path.read_bytes()==previous


def test_cli_invalid_threshold(capsys):
    assert main(["demo","--match-iou","nan"])==1
    assert "threshold" in capsys.readouterr().err
