import pytest
from src.database.connection import SessionLocal
from src.database.models import Video
from src.services.project_catalogue_service import ProjectCatalogue
from src.services.desktop_track_capture import TrackCaptureService
from src.gui.features.keyframes import interpolation
from src.gui.workspace import VideoScope

def test_bracketed_preview_not_persisted():
    p=ProjectCatalogue(SessionLocal).create("Interpolation test")
    with SessionLocal.begin() as s:
        v=Video(project_id=p.id,filename="scope.mp4",file_path="unused",duration=3,width=100,height=100,fps=10)
        s.add(v);s.flush();vid=v.id
    scope=VideoScope(p.id,vid,100,100,10,30)
    svc=TrackCaptureService(SessionLocal)
    t=svc.start(scope,0,(0,0,20,20),"K","tester")
    svc.keyframe(scope,svc.list(scope)[0],10,(10,10,30,30),"tester")
    coords,left,right=interpolation(SessionLocal,scope,t.track_id,5)
    assert coords==(5,5,25,25) and (left,right)==(0,10)
    with pytest.raises(ValueError):interpolation(SessionLocal,scope,t.track_id,10)
    with pytest.raises(ValueError):interpolation(SessionLocal,scope,t.track_id,5,max_gap=5)
