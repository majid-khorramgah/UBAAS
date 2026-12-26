import pytest
from src.database.connection import SessionLocal
from src.gui.features.regions import save_segment
from src.database.models import SpatialSegment
from test_phase18_capture import scope

def test_segment_creation_and_stale_edit(scope):
    sid=save_segment(SessionLocal,scope,"Entrance",0,1)
    save_segment(SessionLocal,scope,"Exit",1,2,sid,("Entrance",0,1))
    with pytest.raises(ValueError):
        save_segment(SessionLocal,scope,"Old",0,1,sid,("Entrance",0,1))
    with pytest.raises(ValueError):
        save_segment(SessionLocal,scope,"Beyond",0,50)
    with SessionLocal() as s:
        assert s.get(SpatialSegment,sid).location_name=="Exit"
