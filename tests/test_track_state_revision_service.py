from types import SimpleNamespace as Row
import pytest
from src.services.track_state_revision_service import replay_states
from src.services.exceptions import ValidationError


def decision(i, rev):
    return Row(id=i, track_revision=rev)


def change(op, target, rev):
    return Row(operation=op, target_id=target, track_revision=rev)


@pytest.mark.parametrize('events,expected', [
    ([], ([1,2], [])),
    ([change('undo',2,5)], ([1], [2])),
    ([change('undo',2,5),change('undo',1,6)], ([], [2,1])),
    ([change('undo',2,5),change('redo',2,6)], ([1,2], [])),
])
def test_replay(events,expected):
    assert replay_states([decision(1,1),decision(2,3)],events)==expected


def test_branch():
    assert replay_states([decision(1,1),decision(2,3),decision(3,6)], [change('undo',2,5)])==([1,3],[])


@pytest.mark.parametrize('event',[change('undo',1,5),change('redo',2,5),change('undo',2,3),change('bad',2,5)])
def test_invalid(event):
    with pytest.raises(ValidationError):
        replay_states([decision(1,1),decision(2,3)],[event])


def test_persisted_compensation():
    from uuid import uuid4
    from sqlalchemy import delete
    from src.database.connection import SessionLocal
    from src.database.models import Project, Video
    from src.services import TrackService, TrackStateRevisionService, TrackStateService
    from src.services.track_service import TrackRevisionConflict
    with SessionLocal.begin() as s:
        p=Project(name=f'compensation-test-{uuid4()}'); s.add(p); s.flush()
        v=Video(project_id=p.id,filename='test.mp4',file_path='synthetic',duration=20,fps=25,width=100,height=100)
        s.add(v); s.flush(); pid,vid=p.id,v.id
    try:
        t=TrackService(SessionLocal).create(pid,vid,'STATE',1,10)
        scope=(pid,vid,t.track_id); svc=TrackStateRevisionService(SessionLocal)
        approval=dict(confirmed=True,reviewer_id='researcher',reason='review')
        a=svc.record(*scope,dimension='visibility',state='lost',start_time=2,end_time=5,expected_revision=t.revision,**approval)
        b=svc.record(*scope,dimension='visibility',state='visible',start_time=3,end_time=4,expected_revision=a.track_revision,**approval)
        u=svc.apply(*scope,operation='undo',expected_revision=b.track_revision,**approval)
        assert TrackStateService(SessionLocal).at_time(*scope,3)['visibility']==a
        assert svc.history(*scope)==(a,b)
        with pytest.raises(TrackRevisionConflict):
            svc.apply(*scope,operation='redo',expected_revision=b.track_revision,**approval)
        r=svc.apply(*scope,operation='redo',expected_revision=u.track_revision,**approval)
        assert svc.at_time(*scope,3)['visibility']==b
        assert svc.compensation_history(*scope)==(u,r)
        u2=svc.apply(*scope,operation='undo',expected_revision=r.track_revision,**approval)
        c=svc.record(*scope,dimension='identity',state='uncertain',start_time=3,end_time=4,expected_revision=u2.track_revision,**approval)
        with pytest.raises(ValidationError):
            svc.apply(*scope,operation='redo',expected_revision=c.track_revision,**approval)
        assert svc.at_time(*scope,3)=={'visibility':a,'identity':c}
    finally:
        with SessionLocal.begin() as s:
            s.execute(delete(Project).where(Project.id==pid))
