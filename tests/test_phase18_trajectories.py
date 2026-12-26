from src.database.connection import SessionLocal
from src.services.desktop_track_capture import TrackCaptureService
from src.services.trajectory_calculation_service import TrajectoryCalculationService
from src.services.trajectory_endpoint_service import endpoints_from_report
from src.services.trajectory_point_edit_service import TrajectoryPointEditService
from test_phase18_capture import scope

def test_observed_centre_persistence_and_gap(scope):
    svc=TrackCaptureService(SessionLocal)
    t=svc.start(scope,2,(2,4,22,24),"T","tester")
    svc.keyframe(scope,svc.list(scope)[0],10,(4,6,24,26),"tester",finish_reason="exited")
    key=(scope.project_id,scope.video_id,t.track_id)
    report=TrajectoryCalculationService(SessionLocal).preview_boxes(*key)
    assert [(p.x,p.y) for p in report.points]==[(12,14),(14,16)]
    assert len(endpoints_from_report(report).analysis.gaps)==1
    edit=TrajectoryPointEditService(SessionLocal)
    r=edit.add_point(*key,point=report.points[0],expected_track_revision=report.track_revision,
       expected_trajectory_revision=0,confirmed=True,reviewer_id="tester",reason="observe")
    p=r.points[0]
    new=edit.change_point(*key,p.point_id,operation="move",coordinates=(13,15),expected_track_revision=r.track_revision,
        expected_trajectory_revision=r.trajectory_revision,expected_point_revision=p.revision,confirmed=True,reviewer_id="tester",reason="correct")
    assert new.points[0].data.source=="manual"
    assert edit.read(*key).points[0].data.x==13
