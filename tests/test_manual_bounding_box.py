from types import SimpleNamespace
import pytest
from src.services.bounding_box_service import validate_geometry
from src.services.exceptions import ValidationError

VIDEO = SimpleNamespace(fps=25, duration=20, width=100, height=100)
TRACK = SimpleNamespace(start_time=1, end_time=10)

@pytest.mark.parametrize('frame,coords', [(25,(0,0,100,100)),(250,(1,2,3,4)),(50,(0.5,1,2,3))])
def test_valid(frame,coords):
    assert validate_geometry(VIDEO,TRACK,frame,coords)==(frame/25,coords)

@pytest.mark.parametrize('frame', [-1,0,24,251,500,True,25.0,None])
def test_invalid_frame(frame):
    with pytest.raises(ValidationError):
        validate_geometry(VIDEO,TRACK,frame,(0,0,10,10))

@pytest.mark.parametrize('coords', [(0,0,0,1),(0,0,1,0),(-1,0,1,1),(0,0,101,1),(0,0,1,101),(0,0,float('nan'),1),(0,0,1,float('inf')),(True,0,1,1),(0,0,1),None])
def test_invalid_geometry(coords):
    with pytest.raises(ValidationError):
        validate_geometry(VIDEO,TRACK,25,coords)

@pytest.mark.parametrize('field,value',[('fps',0),('fps',None),('duration',None),('width',None),('height',0)])
def test_missing_metadata(field,value):
    video=SimpleNamespace(**vars(VIDEO));setattr(video,field,value)
    with pytest.raises(ValidationError):
        validate_geometry(video,TRACK,25,(0,0,10,10))

# PostgreSQL integration uses the same configured database as existing suites.
@pytest.fixture
def persisted_scope():
    from uuid import uuid4
    from sqlalchemy import delete
    from src.database.connection import SessionLocal
    from src.database.models import Project, Video
    from src.services import TrackService, BoundingBoxService
    with SessionLocal.begin() as s:
        p=Project(name=f'box-test-{uuid4()}');s.add(p);s.flush()
        v=Video(project_id=p.id,filename='test.mp4',file_path='synthetic',duration=20,fps=25,width=100,height=100)
        s.add(v);s.flush();pid,vid=p.id,v.id
    try:
        t=TrackService(SessionLocal).create(pid,vid,'BOX',1,10)
        yield BoundingBoxService(SessionLocal),pid,vid,t.track_id
    finally:
        with SessionLocal.begin() as s:
            s.execute(delete(Project).where(Project.id==pid))


def test_persisted_lifecycle(persisted_scope):
    svc,*scope=persisted_scope
    approval=dict(confirmed=True,reviewer_id='researcher',reason='review')
    box=svc.create(*scope,frame_number=25,coordinates=(0,0,10,10),**approval)
    with pytest.raises(ValidationError):
        svc.create(*scope,frame_number=25,coordinates=(0,0,10,10),**approval)
    box=svc.change(*scope,box.box_id,operation='correct',expected_revision=1,coordinates=(1,1,20,20),**approval)
    with pytest.raises(ValidationError):
        svc.change(*scope,box.box_id,operation='delete',expected_revision=1,**approval)
    box=svc.change(*scope,box.box_id,operation='delete',expected_revision=2,**approval)
    assert svc.list_boxes(*scope)==()
    assert len(svc.list_boxes(*scope,include_deleted=True))==1
    box=svc.change(*scope,box.box_id,operation='restore',expected_revision=3,**approval)
    assert box.revision==4 and box.is_active
    assert [r['operation'] for r in svc.history(*scope,box.box_id)]==['create','correct','delete','restore']
