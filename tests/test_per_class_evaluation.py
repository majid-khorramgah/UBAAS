import pytest
from src.behaviour.per_class_evaluation import Scope, Event, ReviewedWindow, evaluate_events, Counts
S=Scope(1,1,'a'*64,(1,),1,1)
W=ReviewedWindow(S,0,10)
def e(a,b,s=S): return Event(s,a,b)
def run(p=(),r=(),w=(W,),**kw): return evaluate_events(p,r,w,**kw)
def test_exact(): assert run([e(1,2)],[e(1,2)]).micro==Counts(1,0,0,0)
def test_false_positive(): assert run([e(1,2)]).micro==Counts(0,1,0,0)
def test_false_negative(): assert run(r=[e(1,2)]).micro==Counts(0,0,1,0)
def test_unknown(): assert run([e(9,11)]).micro==Counts(0,0,0,1)
def test_no_coverage(): assert run([e(1,2)],w=[]).micro.unknown==1
def test_undefined(): assert run().macro==dict(precision=None,recall=None,f1=None)
def test_point(): assert run([e(1,1)],[e(1.1,1.1)]).micro.tp==1
def test_point_duration(): assert run([e(1,1)],[e(1,2)]).micro==Counts(0,1,1,0)
def test_iou(): assert run([e(1,3)],[e(2,4)]).micro.tp==0
def test_one_to_one(): assert run([e(1,3),e(1,2)],[e(1,3)]).micro==Counts(1,1,0,0)
def test_augment(): assert run([e(0,3),e(1,3)],[e(0,2),e(1,3)],iou_threshold=.5).micro.tp==2
def test_duplicate():
    with pytest.raises(ValueError): run([e(1,2),e(1,2)])
def test_reference_coverage():
    with pytest.raises(ValueError): run(r=[e(9,11)])
def test_overlap_windows():
    with pytest.raises(ValueError): run(w=[W,ReviewedWindow(S,1,3)])
def test_classes():
    s=Scope(1,1,'a'*64,(1,),2,1)
    report=run([e(1,2),e(1,2,s)],[e(1,2)],(W,ReviewedWindow(s,0,10)))
    assert report.micro.f1==pytest.approx(2/3) and report.macro['f1']==.5
@pytest.mark.parametrize('threshold',[0,-1,1.1,float('nan')])
def test_invalid_threshold(threshold):
    with pytest.raises(ValueError): run(iou_threshold=threshold)
def test_boundary(): assert run([e(10,10)]).micro.unknown==1
