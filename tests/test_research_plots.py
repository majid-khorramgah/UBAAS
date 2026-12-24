from dataclasses import replace
import pytest
from src.analysis.research_plots import SpatialPoint, build_heatmap, render_plot, save_plot
from src.analysis.behaviour_frequency import analyze_frequency, Observation
from src.analysis.temporal_distribution import analyze_temporal
from src.datasets.manifest import DatasetManifest, SampleReference
H='a'*64
P=SpatialPoint(1,1,0,0,0)
def heat(*points,**kw):
    return build_heatmap(points,**(dict(project_id=1,video_id=1,video_sha256=H,width=100,height=100,columns=2,rows=2)|kw))
def manifest():
    return DatasetManifest(1,'test',1,(SampleReference(1,1,H,1,1,(1,),(1,),1,1,0,5),))
def test_cells():
    r=heat(P,replace(P,frame=1,x=50,y=50),replace(P,frame=2,x=99.9,y=0))
    assert r.counts==((1,1),(0,1)) and r.point_count==3

def test_empty(): assert heat().counts==((0,0),(0,0))
def test_multilabel():
    a=replace(P,category_id=1,definition_version=1); b=replace(a,category_id=2)
    assert heat(a,b).point_count==1 and heat(a,b,category=(2,1)).point_count==1
    assert heat(a,b,category=(2,2)).point_count==0

def test_hash():
    b=replace(P,frame=1)
    assert heat(P,b).sha256==heat(b,P).sha256
    assert heat(P).sha256!=heat(P,columns=1).sha256
    assert not heat(P).eligible_for_training

@pytest.mark.parametrize('points',[(P,P),(P,replace(P,revision=2,frame=1)),(P,replace(P,x=1,category_id=1,definition_version=1)),(replace(P,x=100),)])
def test_invalid_points(points):
    with pytest.raises(ValueError): heat(*points)

@pytest.mark.parametrize('kw',[{'columns':101},{'rows':0},{'category':(1,0)},{'video_sha256':'bad'},{'width':True}])
def test_invalid_grid(kw):
    with pytest.raises(ValueError): heat(P,**kw)

@pytest.mark.parametrize('kw',[{'x':float('nan')},{'frame':-1},{'category_id':1}])
def test_invalid_point(kw):
    with pytest.raises(ValueError): replace(P,**kw)

def test_png(): assert render_plot(heat(P),dpi=72).startswith(b'\x89PNG')
def test_svg(): assert b'<svg' in render_plot(heat(P),format='svg')
def test_frequency():
    r=analyze_frequency(manifest())
    assert b'<svg' in render_plot(r,metric='frequency',format='svg')
    assert render_plot(r,metric='total_duration',dpi=72).startswith(b'\x89PNG')
def test_temporal():
    r=analyze_temporal(manifest(),edges=(0,5,10),observations=(Observation(1,1,H,0,5),))
    assert b'<svg' in render_plot(r,metric='onsets_per_hour',category=(1,1),format='svg')
    with pytest.raises(ValueError): render_plot(r,metric='onsets',category=(2,1))
def test_save(tmp_path):
    from hashlib import sha256
    p=tmp_path/'plot.png'; h=save_plot(heat(P),p,dpi=72)
    assert h==sha256(p.read_bytes()).hexdigest()
    with pytest.raises(FileExistsError): save_plot(heat(P),p,dpi=72)
def test_bad_format():
    with pytest.raises(ValueError): render_plot(heat(P),format='pdf')
