from types import SimpleNamespace
import pytest
from src.services.track_state_service import validate_state, STATES
from src.services.exceptions import ValidationError

TRACK = SimpleNamespace(start_time=1, end_time=10)
VIDEO = SimpleNamespace(duration=20)

@pytest.mark.parametrize('dimension,state', [(d,s) for d,values in STATES.items() for s in values])
def test_valid(dimension,state):
    assert validate_state(TRACK,VIDEO,dimension,state,1,10)==(1,10)

@pytest.mark.parametrize('start,end', [(0,2),(2,11),(3,2),(-1,2),(True,2),(2,float('nan')),(2,float('inf')),(None,2)])
def test_invalid_interval(start,end):
    with pytest.raises(ValidationError):
        validate_state(TRACK,VIDEO,'visibility','lost',start,end)

@pytest.mark.parametrize('dimension,state', [('identity','lost'),('visibility','uncertain'),('bad','visible'),(None,'visible'),([], 'lost')])
def test_invalid_state(dimension,state):
    with pytest.raises(ValidationError):
        validate_state(TRACK,VIDEO,dimension,state,1,2)


def test_point_interval():
    assert validate_state(TRACK,VIDEO,'identity','unknown',2,2)==(2,2)


def test_persisted_decisions():
    from uuid import uuid4
    from sqlalchemy import delete
    from src.database.connection import SessionLocal
    from src.database.models import Project, Video
    from src.services import TrackService, TrackStateService
    from src.services.track_service import TrackRevisionConflict
    with SessionLocal.begin() as s:
        p=Project(name=f'state-test-{uuid4()}'); s.add(p); s.flush()
        v=Video(project_id=p.id,filename='test.mp4',file_path='synthetic',duration=20,fps=25,width=100,height=100)
        s.add(v); s.flush(); pid,vid=p.id,v.id
    try:
        t=TrackService(SessionLocal).create(pid,vid,'STATE',1,10)
        scope=(pid,vid,t.track_id); svc=TrackStateService(SessionLocal)
        approval=dict(confirmed=True,reviewer_id='researcher',reason='review')
        assert svc.at_time(*scope,3)=={'visibility':None,'identity':None}
        a=svc.record(*scope,dimension='visibility',state='lost',start_time=2,end_time=5,expected_revision=t.revision,**approval)
        with pytest.raises(TrackRevisionConflict):
            svc.record(*scope,dimension='identity',state='uncertain',start_time=2,end_time=5,expected_revision=t.revision,**approval)
        b=svc.record(*scope,dimension='identity',state='uncertain',start_time=2,end_time=5,expected_revision=a.track_revision,**approval)
        c=svc.record(*scope,dimension='visibility',state='visible',start_time=3,end_time=4,expected_revision=b.track_revision,**approval)
        assert svc.at_time(*scope,3)=={'visibility':c,'identity':b}
        assert svc.at_time(*scope,5)['visibility']==a
        assert svc.history(*scope)==(a,b,c)
        assert svc.history(*scope,after_revision=a.track_revision,limit=1)==(b,)
    finally:
        with SessionLocal.begin() as s:
            s.execute(delete(Project).where(Project.id==pid))
