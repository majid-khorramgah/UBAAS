"""Phase 11.8: cross-service acceptance using isolated synthetic PostgreSQL fixtures."""
from dataclasses import asdict
import json
import pytest
from sqlalchemy import select
from src.database.connection import SessionLocal
from src.database.models import Track, TrackingObservationRecord, DetectionFrame, DetectionRecord, TrajectoryPointRevision
from src.services import (TrackService, TrajectoryCalculationService, TrajectoryEndpointService,
    TrajectoryVisualisationService, VisualTrackRequest, CalibratedMovementService,
    GroundContact, ValidationError, EntityNotFoundError)
from test_reid_persistence import source
from test_trajectory_point_editing import editor, add, change
from test_trajectory_revision_service import revisions, recover
from test_trajectory_calculation_service import geometry, box
from test_trajectory_calibrated_movement_service import spec, review
from test_track_subject_assignment import key, case, svc, make
from test_research_track_management_integrity import snapshot_table


def raw_snapshot(source):
    with SessionLocal.begin() as s:
        return (snapshot_table(s, TrackingObservationRecord, TrackingObservationRecord.run_id == source['run_id']),
                snapshot_table(s, DetectionFrame, DetectionFrame.run_id == source['detection_run_id']),
                snapshot_table(s, DetectionRecord, DetectionRecord.frame_id.in_(select(DetectionFrame.id).where(DetectionFrame.run_id == source['detection_run_id']))))


def test_tracking_to_recovery_and_calibration(source, editor, revisions):
    t = TrackService(SessionLocal).create(source['project_id'], source['video_id'], 'integration', 0, .9)
    calc = TrajectoryCalculationService(SessionLocal)
    endpoint = TrajectoryEndpointService(SessionLocal)
    visual = TrajectoryVisualisationService(SessionLocal)
    metric = CalibratedMovementService(SessionLocal)
    before = raw_snapshot(source)
    proposal = calc.preview_tracking(*key(t), run_id=source['run_id'], tracker_id=3)
    assert [p.frame_number for p in proposal.points] == [2, 3]
    for p in proposal.points:
        add(editor, t, p)
    original = editor.read(*key(t))
    assert calc.analyze_stored(*key(t)).points == proposal.points
    assert endpoint.analyze_stored(*key(t)).analysis.point_count == 2
    calibration = spec(t, last_frame=24)
    contacts = (GroundContact(2, 22, 50), GroundContact(3, 23, 50))
    approved = review(t, original.track_revision, contacts)
    result = metric.analyze_stored(*key(t), calibration=calibration, ground_review=approved)
    assert result.observed_distance_m == pytest.approx(.1)
    assert result.mean_measured_speed_m_per_second == pytest.approx(2.5)
    assert metric.analyze_stored(*key(t), calibration=calibration).observed_distance_m is None
    moved = change(editor, t, original, 'move', coordinates=(40, 60))
    change(editor, t, moved, 'delete')
    assert endpoint.analyze_stored(*key(t)).analysis.point_count == 1
    scene = visual.load_scene(t.project_id, t.video_id, [VisualTrackRequest(t.track_id)])
    assert [p.frame_number for p in scene.tracks[0].points] == [3]
    with pytest.raises(ValidationError, match='Stale'):
        metric.analyze_stored(*key(t), calibration=calibration, ground_review=approved)
    restored = recover(revisions, t, original.trajectory_revision)
    current = editor.read(*key(t))
    assert restored.trajectory_revision > original.trajectory_revision
    assert tuple(p.data for p in current.points) == proposal.points
    with pytest.raises(ValidationError, match='Stale'):
        metric.analyze_stored(*key(t), calibration=calibration, ground_review=approved)
    fresh = metric.analyze_stored(*key(t), calibration=calibration,
        ground_review=review(t, current.track_revision, contacts))
    assert fresh.observed_distance_m == pytest.approx(result.observed_distance_m)
    assert json.dumps(asdict(fresh), allow_nan=False)
    assert revisions.history(*key(t)).entries[-1].recovered_from_revision == original.trajectory_revision
    assert raw_snapshot(source) == before
    with SessionLocal() as s:
        assert s.get(Track, t.track_id).subject_id is None


def test_deleted_gap_consistent_across_services(editor, revisions, geometry):
    t = geometry
    calc = TrajectoryCalculationService(SessionLocal)
    for frame, x in [(25, 10), (26, 20), (27, 30)]:
        box(t, frame, (x, 20, x+20, 60))
    for p in calc.preview_boxes(*key(t)).points:
        add(editor, t, p)
    original = editor.read(*key(t))
    from dataclasses import replace
    middle = replace(original, points=(original.points[1],))
    change(editor, t, middle, 'delete')
    current = editor.read(*key(t))
    image = calc.analyze_stored(*key(t))
    assert image.segments[0].status == 'gap'
    endpoints = TrajectoryEndpointService(SessionLocal).analyze_stored(*key(t)).analysis
    assert endpoints.gaps[0].missing_frame_count == 1
    scene = TrajectoryVisualisationService(SessionLocal).load_scene(t.project_id, t.video_id, [VisualTrackRequest(t.track_id)])
    assert len(scene.tracks[0].fragments) == 2
    metric = CalibratedMovementService(SessionLocal)
    r = metric.analyze_stored(*key(t), calibration=spec(t), ground_review=review(t, current.track_revision,
        (GroundContact(25,20,60), GroundContact(27,40,60))))
    assert r.observed_distance_m is None and r.segments[0].status == 'gap'
    recover(revisions, t, original.trajectory_revision)
    assert len(calc.analyze_stored(*key(t)).segments) == 2
    assert all(s.status != 'gap' for s in calc.analyze_stored(*key(t)).segments)


def test_scope_and_failed_recovery_are_nonmutating(editor, revisions, geometry, case, svc):
    t = geometry
    box(t, 25)
    p = TrajectoryCalculationService(SessionLocal).preview_boxes(*key(t)).points[0]
    a = add(editor, t, p)
    other = make(svc, case, 'integration-other')
    visual = TrajectoryVisualisationService(SessionLocal)
    with pytest.raises(EntityNotFoundError):
        visual.load_scene(case['qid'], case['vid'], [VisualTrackRequest(t.track_id)])
    with pytest.raises(ValidationError):
        recover(revisions, t, 0, confirmed=False)
    assert editor.read(*key(t)) == a
    assert editor.read(*key(other)).points == ()
    with SessionLocal() as s:
        rows = list(s.scalars(select(TrajectoryPointRevision).where(TrajectoryPointRevision.point_id == a.points[0].point_id)))
        assert len(rows) == 1
    scene = visual.load_scene(t.project_id, t.video_id, [VisualTrackRequest(t.track_id), VisualTrackRequest(other.track_id)])
    assert {v.track_id: len(v.points) for v in scene.tracks} == {t.track_id: 1, other.track_id: 0}
