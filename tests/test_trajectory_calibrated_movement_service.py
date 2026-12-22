"""Actual PostgreSQL scoped calibration reports; no mutation or centre-as-ground assumption."""
from dataclasses import replace,asdict
import json
import pytest
from src.database.connection import SessionLocal
from src.services import (
    CalibratedMovementService, GroundContact, GroundContactReview, ValidationError,
    TrajectoryCalculationService, BoundingBoxService,
)
from src.trajectory import MotionPolicy
from test_trajectory_calculation_service import geometry,box,approve
from test_track_subject_assignment import case,svc,key
from test_trajectory_point_editing import editor,add,change
from test_trajectory_models import data
from test_trajectory_calibration import specification


@pytest.fixture
def service():
    return CalibratedMovementService(SessionLocal)


def setup(editor,t):
    a=add(editor,t,data(frame_number=25,timestamp=1,x=30,y=40))
    b=add(editor,t,data(frame_number=26,timestamp=26/25,x=40,y=40))
    c=add(editor,t,data(frame_number=28,timestamp=28/25,x=50,y=40))
    return c


def spec(t,**kw):
    return specification(**(dict(project_id=t.project_id,video_id=t.video_id)|kw))


def review(t,revision,contacts=None,**kw):
    return GroundContactReview(**(dict(project_id=t.project_id,video_id=t.video_id,track_id=t.track_id,
        track_revision=revision,contacts=contacts if contacts is not None else (
            GroundContact(25,20,60),GroundContact(26,30,60),GroundContact(28,40,60)),
        **approve())|kw))


def test_metrics(service,editor,geometry):
    t=geometry
    snap=setup(editor,t)
    r=service.analyze_stored(*key(t),calibration=spec(t),ground_review=review(t,snap.track_revision))
    assert r.measured_segments==1 and r.observed_distance_m==pytest.approx(1)
    assert r.mean_measured_speed_m_per_second==pytest.approx(25)
    assert r.measured_segment_fraction==.5
    assert r.segments[0].direction_degrees==pytest.approx(0,abs=1e-8) or r.segments[0].direction_degrees==pytest.approx(360)
    assert r.segments[1].status=="gap" and r.segments[1].distance_m is None
    assert r.image_report.points[0].x==30 and r.points[0].ground_x_m==pytest.approx(2)
    assert r.calibration_sha256==spec(t).fingerprint
    assert json.dumps(asdict(r),allow_nan=False)
    assert editor.read(*key(t)).trajectory_revision==snap.trajectory_revision


def test_pixel_only_and_unreviewed(service,editor,geometry):
    setup(editor,geometry)
    r=service.analyze_stored(*key(geometry))
    assert r.observed_distance_m is None and r.calibration is None
    assert r.image_report.segments[0].distance_pixels==10
    r=service.analyze_stored(*key(geometry),calibration=spec(geometry))
    assert all(p.status=="unreviewed_ground_contact" for p in r.points)
    assert r.measured_segments==0 and r.mean_measured_speed_m_per_second is None


def test_outside_and_missing(service,editor,geometry):
    t=geometry
    snap=setup(editor,t)
    contacts=(GroundContact(25,310,210),GroundContact(26,30,60))
    r=service.analyze_stored(*key(t),calibration=spec(t),ground_review=review(t,snap.track_revision,contacts))
    assert [p.status for p in r.points]==["outside_calibrated_region","projected","unreviewed_ground_contact"]
    assert r.observed_distance_m is None


def test_interval_and_stationary(service,editor,geometry):
    t=geometry
    snap=setup(editor,t)
    contacts=(GroundContact(25,30,60),GroundContact(26,30,60),GroundContact(28,40,60))
    r=service.analyze_stored(*key(t),calibration=spec(t,last_frame=26),
        ground_review=review(t,snap.track_revision,contacts))
    assert r.segments[0].status=="stationary" and r.segments[0].direction_degrees is None
    assert r.observed_distance_m==0 and r.points[-1].status=="outside_calibration_interval"


@pytest.mark.parametrize("kw",[{"video_id":999},{"project_id":999},{"width":300},{"last_frame":999999}])
def test_wrong_calibration_scope(service,editor,geometry,kw):
    setup(editor,geometry)
    with pytest.raises(ValidationError): service.analyze_stored(*key(geometry),calibration=spec(geometry,**kw))


@pytest.mark.parametrize("kw",[{"track_revision":1},{"video_id":999},{"track_id":999},
    {"contacts":(GroundContact(99,10,10),)},{"contacts":(GroundContact(25,321,10),)}])
def test_wrong_review(service,editor,geometry,kw):
    snap=setup(editor,geometry)
    values=dict(kw)
    revision=values.pop("track_revision",snap.track_revision)
    with pytest.raises(ValidationError):
        service.analyze_stored(*key(geometry),calibration=spec(geometry),
            ground_review=review(geometry,revision,**values))


def test_review_requires_confirmation(geometry):
    with pytest.raises(ValidationError): review(geometry,1,confirmed=False)
    with pytest.raises(ValueError): review(geometry,1,contacts=(GroundContact(1,2,3),GroundContact(1,3,4)))


def test_box_bottom_is_proposal_only(service,editor,geometry):
    t=geometry
    b=box(t,25,(10,20,30,60))
    p=TrajectoryCalculationService(SessionLocal).preview_boxes(*key(t)).points[0]
    snap=add(editor,t,p)
    preview=service.preview_ground_contacts(*key(t))
    assert preview.proposals[0].candidate==GroundContact(25,20,60)
    assert preview.image_report.points[0].y==40
    assert service.analyze_stored(*key(t),calibration=spec(t)).points[0].status=="unreviewed_ground_contact"
    change(editor,t,snap,"move",coordinates=(40,50))
    assert service.preview_ground_contacts(*key(t)).proposals[0].candidate is None


def test_stale_after_edit(service,editor,geometry):
    t=geometry
    snap=setup(editor,t)
    old=review(t,snap.track_revision)
    change(editor,t,snap,"move",coordinates=(60,70))
    with pytest.raises(ValidationError,match="Stale"): service.analyze_stored(*key(t),calibration=spec(t),ground_review=old)


def test_allowed_gap_uses_observed_pair(service,editor,geometry):
    t=geometry
    snap=setup(editor,t)
    r=service.analyze_stored(*key(t),calibration=spec(t),ground_review=review(t,snap.track_revision),
        policy=MotionPolicy(max_frame_gap=2))
    assert r.measured_segments==2 and r.observed_distance_m==pytest.approx(2)
    assert r.mean_measured_speed_m_per_second==pytest.approx(2/.12)
