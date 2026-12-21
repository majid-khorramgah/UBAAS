"""Analytical metric cases, strict prediction coverage and CLI tests."""
from dataclasses import replace
import json
import math

import pytest

from scripts.evaluate_tracking import demo, main
from src.detection import BoundingBox, EvaluationClass
from src.tracking import (
    HOTA_THRESHOLDS, ObservationSource, ReferenceTrackBox, TrackObservation,
    TrackState, TrackingEvaluationOptions, TrackingReference, TrackingReferenceError,
    TrackingReferenceFrame, TrackingResult, evaluate_tracking,
)

BOX = BoundingBox(10,10,30,50)
OTHER = BoundingBox(60,60,80,90)
CLASSES=(EvaluationClass(0,"person"), EvaluationClass(1,"bike"))


def gt(id=101, box=BOX, cls=0):
    return ReferenceTrackBox(id,cls,box)


def pr(id=1, box=BOX, cls=0, source=ObservationSource.DETECTION, state=TrackState.TRACKED):
    evidence = {"detection_index":id, "detection_confidence":.9} if source==ObservationSource.DETECTION else {}
    return TrackObservation(id,cls,{0:"person",1:"bike",2:"car"}[cls],box,source,state,**evidence)


def scene(gt_frames, pr_frames, classes=CLASSES[:1], step=1, start=0):
    frames=tuple(TrackingReferenceFrame(start+i*step,100,100,"approved",True,tuple(g))
                 for i,g in enumerate(gt_frames))
    reference=TrackingReference("test","v1",1,"a"*64,step,"synthetic","fixture",classes,frames)
    results=tuple(TrackingResult(start+i*step,i*step/25,100,100,"detector",max(
        (x.detection_index+1 for x in p if x.detection_index is not None),default=0),
        "test-tracker","s1",tuple(p),0) for i,p in enumerate(pr_frames))
    return reference, results


def scores(g,p,**kw):
    return evaluate_tracking(*scene(g,p,**kw)).overall


@pytest.mark.parametrize("n",[1,2,5,20])
@pytest.mark.parametrize("step",[1,3])
def test_perfect(n,step):
    s=scores([(gt(),gt(102,OTHER))]*n,[(pr(2),pr(9,OTHER))]*n,step=step,start=13)
    assert s.reference_tracks==s.prediction_tracks==2
    assert s.identity.idtp==2*n and s.identity.idf1==1
    assert len(s.hota.thresholds)==19
    assert all(r.hota==r.assa==r.deta==r.loca==1 for r in s.hota.thresholds)


@pytest.mark.parametrize("g,p,tp,fp,fn",[
    ([()], [()],0,0,0),
    ([(gt(),)], [()],0,0,1),
    ([()],[(pr(),)],0,1,0),
    ([(gt(),)],[(pr(box=OTHER),)],0,1,1),
    ([(gt(),)],[(pr(),)],1,0,0),
])
def test_empty_and_disjoint(g,p,tp,fp,fn):
    s=scores(g,p)
    assert (s.identity.idtp,s.identity.idfp,s.identity.idfn)==(tp,fp,fn)
    for r in s.hota.thresholds:
        assert (r.tp,r.fp,r.fn)==(tp,fp,fn)
        assert r.loca==1
        assert r.hota==tp


def test_identity_change():
    s=scores([(gt(),)]*2,[(pr(1),),(pr(2),)])
    assert s.identity.idf1==.5
    assert s.hota.deta==1 and s.hota.assa==.5
    assert s.hota.hota==pytest.approx(math.sqrt(.5))
    assert s.hota.assre==.5 and s.hota.asspr==1


def test_two_true_identities_merged_into_one():
    s=scores([(gt(101),),(gt(102),)],[(pr(),)]*2)
    assert s.identity.idf1==.5
    assert s.hota.assa==.5
    assert s.hota.assre==1 and s.hota.asspr==.5


def test_same_identity_reappearing_after_empty_frame():
    s=scores([(gt(),),(),(gt(),)],[(pr(),),(),(pr(),)])
    assert s.identity.idf1==s.hota.hota==1


def test_missed_detection_same_identity():
    s=scores([(gt(),)]*2,[(pr(),),()])
    assert s.identity.idf1==pytest.approx(2/3)
    assert s.hota.deta==s.hota.assa==s.hota.hota==.5
    assert s.hota.assre==.5 and s.hota.asspr==1


def test_extra_prediction_penalized_on_empty_reference_frame():
    s=scores([(gt(),),()],[(pr(),)]*2)
    assert s.identity.idf1==pytest.approx(2/3)
    assert s.hota.hota==.5
    assert s.hota.detpr==s.hota.asspr==.5


def test_duplicate_box_does_not_get_second_assignment():
    s=scores([(gt(),)],[(pr(1),pr(2))])
    assert (s.identity.idtp,s.identity.idfp,s.identity.idfn)==(1,1,0)
    assert s.hota.deta==.5 and s.hota.assa==1
    assert s.hota.hota==pytest.approx(math.sqrt(.5))


def test_global_identity_assignment_is_not_frame_assignment():
    # One predicted identity chooses between two true trajectories globally;
    # all eight potential matches cannot simultaneously be identity TPs.
    s=scores([(gt(101),gt(102,OTHER))]*4,
             [(pr(1),pr(2,OTHER))]*2+[(pr(2),pr(1,OTHER))]*2)
    assert (s.identity.idtp,s.identity.idfp,s.identity.idfn)==(4,4,4)
    assert s.hota.deta==1
    assert s.hota.assa==pytest.approx(1/3)


def test_partial_overlap_thresholds_and_actual_localization():
    ref,p=scene([(gt(),)],[(pr(box=BoundingBox(10,10,20,50)),)])
    s=evaluate_tracking(ref,p).overall
    assert s.identity.idf1==1
    assert s.hota.hota==pytest.approx(10/19)
    assert [r.hota for r in s.hota.thresholds]==[1]*10+[0]*9
    assert [r.loca for r in s.hota.thresholds]==[.5]*10+[1]*9
    assert evaluate_tracking(ref,p,TrackingEvaluationOptions(.5001)).overall.identity.idf1==0


@pytest.mark.parametrize("alpha",HOTA_THRESHOLDS)
def test_exact_threshold_boundary(alpha):
    # Set width such that IoU is alpha (same height, contained).
    s=scores([(gt(),)],[(pr(box=BoundingBox(10,10,10+20*alpha,50)),)])
    row=next(r for r in s.hota.thresholds if r.alpha==alpha)
    assert row.tp==1


def test_class_pool_does_not_cross_match():
    s=evaluate_tracking(*scene([(gt(),gt(102,OTHER,1))],
                               [(pr(1,BOX,1),pr(2,OTHER,0))],classes=CLASSES))
    assert s.overall.identity.idtp==0
    assert s.overall.identity.idfp==s.overall.identity.idfn==2
    assert len(s.per_class)==2


def test_class_pool_weights_detection_counts():
    s=evaluate_tracking(*scene([(gt(),gt(102,OTHER,1))]*2,
                               [(pr(),)]*2,classes=CLASSES))
    assert s.per_class[0].scores.identity.idf1==1
    assert s.per_class[1].scores.identity.idf1==0
    assert s.overall.identity.idf1==pytest.approx(2/3)
    assert s.overall.hota.deta==.5
    assert s.overall.hota.assa==1
    assert s.overall.hota.hota==pytest.approx(math.sqrt(.5))


@pytest.mark.parametrize("include_tentative,include_predicted",[(False,False),(True,False),(False,True),(True,True)])
def test_eligibility_and_mutually_exclusive_counts(include_tentative,include_predicted):
    ref,p=scene([(gt(),)],[(pr(1),pr(2,state=TrackState.TENTATIVE),
        pr(3,source=ObservationSource.PREDICTED,state=TrackState.LOST),
        pr(4,source=ObservationSource.PREDICTED,state=TrackState.TENTATIVE),
        pr(5,box=None,source=ObservationSource.UNOBSERVED,state=TrackState.LOST),
        pr(6,cls=2))])
    m=evaluate_tracking(ref,p,TrackingEvaluationOptions(.5,include_tentative,include_predicted))
    c=m.coverage
    expected=1+include_tentative+include_predicted+(include_tentative and include_predicted)
    assert c.evaluated==m.overall.prediction_boxes==expected
    assert c.total_observations==6 and c.unobserved==c.outside_taxonomy==1
    assert c.evaluated+c.outside_taxonomy+c.unobserved+c.tentative+c.predicted==6


@pytest.mark.parametrize("bad",[0,-1,1.1,float("nan"),float("inf"),True,"0.5",None])
def test_options_threshold_validation(bad):
    with pytest.raises(TrackingReferenceError):
        TrackingEvaluationOptions(bad)


@pytest.mark.parametrize("bad",["yes",1,None,[]])
def test_options_strict_flags(bad):
    with pytest.raises(TrackingReferenceError):
        TrackingEvaluationOptions(include_tentative=bad)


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
        evaluate_tracking(ref,p)


def test_resource_limit(monkeypatch):
    import src.tracking.evaluation as module
    monkeypatch.setattr(module,"_MAX_MATRIX_CELLS",1)
    with pytest.raises(TrackingReferenceError,match="resource limit"):
        scores([(gt(),gt(102,OTHER))],[(pr(),)])


def test_demo_and_exclusive_output(tmp_path,capsys):
    path=tmp_path/"report.json"
    assert main(["demo","--output",str(path)])==0
    content=json.loads(path.read_text())
    assert content==json.loads(capsys.readouterr().out)
    assert content["reference_origin"]=="synthetic"
    assert content["metrics"]["overall"]["identity"]["idf1"]==.5
    assert content["metrics"]["overall"]["hota"]["hota"]==pytest.approx(math.sqrt(.5))
    before=path.read_bytes()
    assert main(["demo","--output",str(path)])==1 and path.read_bytes()==before


def test_invalid_cli_option(capsys):
    assert main(["demo","--identity-iou","nan"])==1
    assert "threshold" in capsys.readouterr().err


def test_identity_threshold_strictly_excludes_zero_iou():
    ref,p=scene([(gt(),)],[(pr(box=OTHER),)])
    assert evaluate_tracking(ref,p,TrackingEvaluationOptions(1e-18)).overall.identity.idtp==0


def test_identity_threshold_above_iou_by_one_ulp():
    ref,p=scene([(gt(),)],[(pr(box=BoundingBox(10,10,20,50)),)])
    assert evaluate_tracking(ref,p,TrackingEvaluationOptions(math.nextafter(.5,1))).overall.identity.idtp==0
