import pytest
from sqlalchemy import select,func
from src.database.connection import SessionLocal
from src.database.models import Video,Track,ResearchBoundingBox
from src.services.project_catalogue_service import ProjectCatalogue
from src.services.desktop_track_capture import TrackCaptureService
from src.services.subject_service import SubjectService
from src.services.exceptions import ValidationError, EntityNotFoundError
from src.gui.workspace import VideoScope

@pytest.fixture
def scope():
    p=ProjectCatalogue(SessionLocal).create("Lifecycle test")
    with SessionLocal.begin() as s:
        v=Video(project_id=p.id,filename="scope.mp4",file_path="unused",duration=3,width=100,height=100,fps=10)
        s.add(v);s.flush();vid=v.id
    return VideoScope(p.id,vid,100,100,10,30)

def test_atomic_start_and_finish(scope):
    svc=TrackCaptureService(SessionLocal)
    subject=SubjectService(SessionLocal).create(scope.project_id,"PERSON")
    t=svc.start(scope,2,(1,1,20,20),"T001","tester",subject.subject_id)
    assert t.subject_id==subject.subject_id
    r=svc.list(scope)[0];assert r.open
    svc.keyframe(scope,r,8,(4,4,22,25),"tester")
    r=svc.list(scope)[0]
    assert r.last_observed_frame==8
    svc.keyframe(scope,r,12,(8,8,24,26),"tester",finish_reason="exited")
    r=svc.list(scope)[0]
    assert r.end_reason=="exited" and r.end_frame==12 and not r.open
    assert r.track.end_time==1.2

def test_invalid_box_rolls_back_track(scope):
    svc=TrackCaptureService(SessionLocal)
    with pytest.raises(ValidationError):svc.start(scope,0,(1,1,1000,20),"BAD","tester")
    with SessionLocal() as s:
        assert s.scalar(select(func.count()).select_from(Track).where(Track.video_id==scope.video_id))==0

def test_missing_subject_rolls_back(scope):
    svc=TrackCaptureService(SessionLocal)
    with pytest.raises(EntityNotFoundError):svc.start(scope,0,(1,1,20,20),"BAD","tester",2**31-1)
    assert not svc.list(scope)

def test_loss_is_not_exit_or_new_box(scope):
    svc=TrackCaptureService(SessionLocal)
    t=svc.start(scope,0,(1,1,20,20),"LOST","tester")
    r=svc.list(scope)[0]
    with pytest.raises(ValueError):svc.close_unobserved(scope,r,10,"tester","exited")
    svc.close_unobserved(scope,r,10,"tester","lost")
    r=svc.list(scope)[0]
    assert r.last_observed_frame==0 and r.end_frame==10 and r.end_reason=="lost"
    with SessionLocal() as s:
        assert s.scalar(select(func.count()).select_from(ResearchBoundingBox).where(ResearchBoundingBox.track_id==t.track_id))==1
