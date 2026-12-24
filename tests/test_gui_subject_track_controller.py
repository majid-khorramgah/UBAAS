from types import SimpleNamespace
from unittest.mock import Mock
import pytest
from src.gui.subject_track_controller import SubjectTrackController

@pytest.fixture
def setup():
    s,t=Mock(),Mock(); a=SimpleNamespace(project_id=1,subject_id=3,revision=4); b=SimpleNamespace(project_id=1,video_id=2,track_id=5,subject_id=3,revision=6)
    s.list_subjects.return_value=(a,); t.list_tracks.return_value=(b,)
    c=SubjectTrackController(s,t); c.load(1,2); return c,s,t,a,b

def test_scope(setup):
    c,s,t,a,b=setup; assert c.scope==(1,2); t.list_tracks.assert_called_once_with(1,2,status='all',limit=1000)

@pytest.mark.parametrize('project,video',[(0,2),(True,2),(1,-1)])
def test_invalid_scope(setup,project,video):
    c,*_=setup
    with pytest.raises(ValueError): c.load(project,video)
    assert c.scope is None and not c.track_rows

def test_wrong_scope(setup):
    c,s,t,a,b=setup; b.video_id=7
    with pytest.raises(ValueError): c.load(1,2)
    assert c.scope is None

def test_update(setup):
    c,s,t,a,b=setup; c.change('subject','update',a,subject_code='S1'); s.update.assert_called_once_with(1,3,expected_revision=4,subject_code='S1'); assert not c.subject_rows

def test_detach(setup):
    c,s,t,a,b=setup; c.change('track','detach_subject',b,confirmed=True,reviewer_id='R',reason='review'); t.detach_subject.assert_called_once_with(1,2,5,expected_revision=6,expected_subject_id=3,confirmed=True,reviewer_id='R',reason='review')

def test_no_confirmation(setup):
    c,s,t,a,b=setup
    with pytest.raises(ValueError): c.change('track','detach_subject',b,confirmed=False)
    t.detach_subject.assert_not_called()

def test_stale_row(setup):
    c,s,t,a,b=setup; c.change('subject','archive',a,reason='review')
    with pytest.raises(ValueError): c.change('subject','restore',a)

def test_create(setup):
    c,s,t,a,b=setup; c.change('track','create',track_code='T',start_time=0,end_time=1); t.create.assert_called_once_with(1,2,track_code='T',start_time=0,end_time=1)

def test_failed_load(setup):
    c,s,t,a,b=setup; t.list_tracks.side_effect=RuntimeError('offline')
    with pytest.raises(RuntimeError): c.load(1,2)
    assert c.scope is None and not c.subject_rows
