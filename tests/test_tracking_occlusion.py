from dataclasses import replace
import pytest
from test_tracking_evaluation import gt, pr, scene
from src.tracking.occlusion import analyze_tracking_occlusion

@pytest.mark.parametrize('v,band',[(None,'unknown'),(0,'fully_occluded'),(.1,'partial'),(.9,'partial'),(1,'visible')])
def test_visibility(v,band):
    a=analyze_tracking_occlusion(*scene([(replace(gt(),visibility_fraction=v),)],[(pr(),)]))
    assert a['visibility'][band]['recall']==1

@pytest.mark.parametrize('new,outcome',[(1,'same_id'),(2,'different_id'),(None,'censored')])
def test_recovery(new,outcome):
    g=[(replace(gt(),visibility_fraction=v),) for v in (1,.2,0,1)]
    a=analyze_tracking_occlusion(*scene(g,[(pr(),),(),(),(pr(new),) if new else ()]))
    e=next(e for e in a['episodes'] if e['kind']=='occlusion')
    assert e['outcome']==outcome and e['samples']==2 and e['missed_samples']==2

@pytest.mark.parametrize('v',[None,1])
def test_no_inferred_occlusion(v):
    a=analyze_tracking_occlusion(*scene([(replace(gt(),visibility_fraction=v),)]*3,[(pr(),),(),(pr(),)]))
    assert a['summary']['occlusion']['episodes']==0
    assert a['summary']['missed_track']['identity_preservation_rate']==1

def test_absence_censors():
    a=analyze_tracking_occlusion(*scene([(gt(),),(replace(gt(),visibility_fraction=0),),(),(gt(),)],[(pr(),),(),(),(pr(),)]))
    assert all(e['outcome']=='censored' for e in a['episodes'])


@pytest.mark.parametrize('new,outcome',[(1,'same_id'),(2,'different_id')])
def test_delayed(new,outcome):
    g=[(replace(gt(),visibility_fraction=v),) for v in (1,0,1,1)]
    a=analyze_tracking_occlusion(*scene(g,[(pr(),),(),(),(pr(new),)]))
    e=next(e for e in a['episodes'] if e['kind']=='occlusion')
    assert e['outcome']==outcome and e['recovery_frame']==3
    assert e['recovery_delay_seconds']==pytest.approx(.08)

def test_window_failure():
    g=[(replace(gt(),visibility_fraction=v),) for v in (1,0,1,1)]
    a=analyze_tracking_occlusion(*scene(g,[(pr(),),(),(),()]),recovery_window=2)
    assert next(e for e in a['episodes'] if e['kind']=='occlusion')['outcome']=='failed_recovery'

@pytest.mark.parametrize('window',[0,-1,True,1.5])
def test_invalid_window(window):
    with pytest.raises(ValueError):
        analyze_tracking_occlusion(*scene([(gt(),)],[(pr(),)]),recovery_window=window)

def test_conditional_identity():
    g=[(replace(gt(),visibility_fraction=1),)]*2
    a=analyze_tracking_occlusion(*scene(g,[(pr(1),),(pr(2),)]))
    assert a['visibility']['visible']['conditional_idf1']==.5
    assert a['visibility']['partial']['conditional_idf1'] is None
