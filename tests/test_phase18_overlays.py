from src.database.connection import SessionLocal
from src.services.project_catalogue_service import ProjectCatalogue
from src.services.track_service import TrackService
from src.services.bounding_box_service import BoundingBoxService
from src.database.models import Video
from src.gui.features.overlays import read_boxes
from src.gui.workspace import VideoScope

def test_observed_only_and_scoped():
    p=ProjectCatalogue(SessionLocal).create("Overlay")
    with SessionLocal.begin() as s:
        v=Video(project_id=p.id,filename="scope.mp4",file_path="not-read",duration=2,width=100,height=100,fps=10)
        s.add(v);s.flush();vid=v.id
    track=TrackService(SessionLocal).create(p.id,vid,"Track_A",0,1)
    BoundingBoxService(SessionLocal).create(p.id,vid,track.track_id,frame_number=2,coordinates=(1,2,20,30),confirmed=True,reviewer_id="tester",reason="Observed")
    scope=VideoScope(p.id,vid,100,100,10,20)
    boxes=read_boxes(SessionLocal,scope,2,2)
    assert len(boxes)==1 and boxes[0].xyxy==(1,2,20,30)
    assert not read_boxes(SessionLocal,scope,3,3)
    assert not read_boxes(SessionLocal,VideoScope(p.id+100000,vid,100,100,10,20),0,3)
