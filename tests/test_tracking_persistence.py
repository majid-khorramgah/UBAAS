"""PostgreSQL integration of detector evidence, MOT runs and lifecycle history."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from threading import Barrier
from uuid import uuid4

import numpy as np
import pytest
from sqlalchemy import delete, inspect, select, func, text
from sqlalchemy.exc import IntegrityError

from src.database.connection import SessionLocal, engine
from src.database.models import (
    Project, Video, Track, DetectionRun, DetectionFrame, DetectionRecord,
    TrackingRun, TrackingFrame, TrackingProposal, TrackingObservationRecord,
)
from src.database.repositories import (
    DetectionRepository, TrackingRepository, TrackingRepositoryError,
    TrackingRunStateError, TrackingEvidenceError, TrackingRunNotFoundError,
)
from src.detection import BoundingBox, Detection, DetectionResult, DetectionRunProvenance, FrameInput
from src.services import DetectionPersistenceService, TrackingPersistenceService, TrackingRunCancelled
from src.tracking import (
    ByteTrackConfig, ByteTrackTracker, BoTSortConfig, BoTSortTracker,
    TrackObservation, TrackLifecycleTransition, TrackState, ObservationSource,
    TrackingResult, VisibilityStatus,
)


def raw(index, *, empty=False):
    return DetectionResult(index, index / 25, 320, 240,
        () if empty else (Detection(BoundingBox(20,30,50,90), 0,"person",.916543219),),
        "test-detector", 1.25)


@pytest.fixture
def video_id():
    with SessionLocal.begin() as s:
        project = Project(name=f"Temporary MOT persistence {uuid4()}")
        video = Video(project=project, filename="test.mp4", file_path="test-only",
                      width=320, height=240, fps=25, duration=5)
        s.add(project)
        s.flush()
        project_id, vid = project.id, video.id
    try:
        yield vid
    finally:
        with SessionLocal.begin() as s:
            s.execute(delete(Project).where(Project.id == project_id))


def source_run(video_id, *, completed=True):
    svc = DetectionPersistenceService(SessionLocal)
    provenance = DetectionRunProvenance(
        backend="test", model_name="test-detector", model_version="v1",
        configuration={}, environment={}, timestamp_basis="nominal_fps",
    )
    rid = svc.open_run(video_id, provenance).run_id
    svc.save_results(rid, [raw(i, empty=i in (1, 3, 4, 5, 6, 7)) for i in range(10)])
    if completed:
        svc.complete_run(rid)
    return rid


@pytest.fixture
def source(video_id):
    return source_run(video_id)


@pytest.fixture
def svc():
    return TrackingPersistenceService(SessionLocal, max_batch_size=3)


def metadata(source, **kwargs):
    props = dict(detection_run_id=source, tracker_name="test-tracker",
                 tracking_session_id=uuid4().hex, backend_version="v1",
                 configuration={"emit_lifecycle": True})
    props.update(kwargs)
    return props


@pytest.fixture
def run(svc, source):
    return svc.open_run(**metadata(source))


def proposal(run, index, state=None, previous=None, *, tracker_id=1, transition=True):
    original = raw(index, empty=index in (1,3,4,5,6,7))
    if state is None:
        observations, changes = (), ()
    else:
        state = TrackState(state)
        if state in (TrackState.TRACKED, TrackState.TENTATIVE):
            observations = (TrackObservation.from_detection(tracker_id, original.detections[0], 0, state=state),)
        else:
            observations = (TrackObservation(tracker_id,0,"person",None,ObservationSource.UNOBSERVED,state),)
        changes = (TrackLifecycleTransition(tracker_id, previous, state),) if transition else ()
    return TrackingResult.from_detection_result(
        original, tracker_name=run.tracker_name, tracking_session_id=run.tracking_session_id,
        observations=observations, processing_time_ms=5.75, lifecycle_transitions=changes,
    )


def test_schema_present():
    schema = inspect(engine)
    assert {"tracking_runs","tracking_frames","tracking_proposals","tracking_observations"} <= set(schema.get_table_names())
    assert "uq_detection_frame_id_run" in {c["name"] for c in schema.get_unique_constraints("detection_frames")}
    assert {"fk_tracking_observation_detection","fk_tracking_observation_proposal","fk_tracking_observation_frame_scope"} <= {
        c["name"] for c in schema.get_foreign_keys("tracking_observations")}


def test_round_trip_and_history(svc, run):
    frames = [
        proposal(run,0,"tracked"),
        proposal(run,1,"lost","tracked"),
        proposal(run,2,"tracked","lost"),
        proposal(run,3,"lost","tracked"),
        proposal(run,4,"lost",transition=False),
        proposal(run,5,"removed","lost"),
        proposal(run,6),
    ]
    for result in frames:
        saved = svc.save_result(run.run_id,result)
        assert saved.frame_index == result.frame_index
        assert svc.get_result(run.run_id,result.frame_index) == result
    assert svc.get_result(run.run_id,7) is None
    history = svc.list_transitions(run.run_id,1)
    assert [item.frame_index for item in history] == [0,1,2,3,5]
    assert [item.timestamp for item in history] == [i/25 for i in (0,1,2,3,5)]
    assert history[2].transition.is_reactivation
    assert svc.list_transitions(run.run_id,1,limit=2,offset=1) == history[1:3]
    assert svc.list_transitions(run.run_id,99) == ()
    summary = svc.get_summary(run.run_id)
    assert (summary.processed_frames,summary.observations,summary.algorithm_tracks) == (7,6,1)
    assert (summary.detection_observations,summary.predicted_observations,summary.unobserved_observations) == (2,0,4)
    assert summary.transitions == 5 and summary.last_frame_index == 6
    with SessionLocal() as s:
        assert s.get(TrackingProposal,(run.run_id,1)).state == "removed"
        source = s.get(DetectionRun,run.detection_run_id)
        assert s.scalar(select(func.count()).select_from(Track).where(Track.video_id==source.video_id)) == 0


def test_empty_frame_distinguished_from_unprocessed(svc, run):
    empty = proposal(run,1)
    svc.save_result(run.run_id,empty)
    assert svc.get_result(run.run_id,1) == empty
    assert svc.get_result(run.run_id,3) is None
    assert svc.get_summary(run.run_id).processed_frames == 1
    assert svc.get_summary(run.run_id).observations == 0


def test_original_source_fk(svc, run):
    svc.save_result(run.run_id,proposal(run,0,"tracked"))
    with SessionLocal() as s:
        row = s.scalar(select(TrackingObservationRecord).where(TrackingObservationRecord.run_id==run.run_id))
        source = s.scalar(select(DetectionRecord).where(
            DetectionRecord.frame_id==row.detection_frame_id,
            DetectionRecord.detection_index==row.detection_index))
        assert source.confidence == row.detection_confidence
        assert source.frame.run_id == run.detection_run_id
        assert row.class_id == source.class_id


def test_repeated_source_independent_sessions(svc, source):
    a,b = [svc.open_run(**metadata(source)) for _ in range(2)]
    for run in (a,b):
        svc.save_result(run.run_id,proposal(run,0,"tracked"))
    assert a.tracking_session_id != b.tracking_session_id
    assert svc.get_summary(a.run_id).algorithm_tracks == svc.get_summary(b.run_id).algorithm_tracks == 1


def test_duplicate_session_rejected(svc,source):
    args=metadata(source)
    svc.open_run(**args)
    with pytest.raises(TrackingRunStateError):
        svc.open_run(**args)


def test_running_source_rejected(svc,video_id):
    with pytest.raises(TrackingRunStateError):
        svc.open_run(**metadata(source_run(video_id, completed=False)))


def test_missing_source(svc):
    with pytest.raises(TrackingRunStateError):
        svc.open_run(**metadata(2**63-1))


@pytest.mark.parametrize("changes", [
    {"frame_step":0},{"frame_step":True},{"tracker_name":""},{"backend_version":None},
    {"tracking_session_id":" "},{"configuration":[]},{"configuration":{"x":float("nan")}},
    {"detection_run_id":True},
])
def test_bad_run_metadata(svc,source,changes):
    with pytest.raises(TrackingRepositoryError):
        svc.open_run(**(metadata(source)|changes))


@pytest.mark.parametrize("changes", [
    {"tracking_session_id":"wrong"},{"tracker_name":"wrong"},{"timestamp":.1},
    {"frame_width":640},{"frame_height":480},{"detection_model_name":"wrong"},
    {"input_detection_count":2},{"lifecycle_transitions":None},{"frame_index":99},
])
def test_result_mismatch_rejected(svc,run,changes):
    value=replace(proposal(run,0,"tracked"),**changes)
    with pytest.raises(TrackingEvidenceError):
        svc.save_result(run.run_id,value)
    assert svc.get_summary(run.run_id).processed_frames == 0


def test_original_detection_confidence_mismatch(svc,run):
    value=proposal(run,0,"tracked")
    changed=replace(value,observations=(replace(value.observations[0],detection_confidence=.7),))
    with pytest.raises(TrackingEvidenceError):
        svc.save_result(run.run_id,changed)


def test_duplicate_frame_rejected(svc,run):
    value=proposal(run,0,"tracked")
    svc.save_result(run.run_id,value)
    with pytest.raises(TrackingEvidenceError):
        svc.save_result(run.run_id,value)
    assert svc.get_summary(run.run_id).processed_frames == 1


def test_wrong_stride(svc,run):
    svc.save_result(run.run_id,proposal(run,0,"tracked"))
    with pytest.raises(TrackingEvidenceError):
        svc.save_result(run.run_id,proposal(run,2,"tracked",transition=False))


def test_configured_stride(svc,source):
    run=svc.open_run(**metadata(source,frame_step=2))
    svc.save_results(run.run_id,[proposal(run,0,"tracked"),proposal(run,2,"tracked",transition=False)])
    assert svc.get_summary(run.run_id).processed_frames == 2


def test_missing_live_track_rejected(svc,run):
    svc.save_result(run.run_id,proposal(run,0,"tracked"))
    with pytest.raises(TrackingEvidenceError):
        svc.save_result(run.run_id,proposal(run,1))


def test_wrong_transition_rejected(svc,run):
    svc.save_result(run.run_id,proposal(run,0,"tracked"))
    with pytest.raises(TrackingEvidenceError):
        svc.save_result(run.run_id,proposal(run,1,"lost",transition=False))


def test_false_transition_rejected(svc,run):
    svc.save_results(run.run_id,[proposal(run,0,"tracked"),proposal(run,1,"lost","tracked")])
    with pytest.raises(TrackingEvidenceError):
        svc.save_result(run.run_id,proposal(run,2,"tracked"))


def test_removed_id_cannot_be_reused(svc,run):
    svc.save_results(run.run_id,[proposal(run,0,"tracked"),proposal(run,1,"removed","tracked")])
    with pytest.raises(TrackingEvidenceError):
        svc.save_result(run.run_id,proposal(run,2,"tracked"))


def test_new_track_must_have_detection(svc,run):
    original=raw(1,empty=True)
    value=TrackingResult.from_detection_result(original, tracker_name=run.tracker_name,
        tracking_session_id=run.tracking_session_id, processing_time_ms=1,
        observations=(TrackObservation(1,0,"person",None,"unobserved","lost"),),
        lifecycle_transitions=())
    with pytest.raises(TrackingEvidenceError):
        svc.save_result(run.run_id,value)


def test_batch_rollback(svc,run):
    with pytest.raises(TrackingEvidenceError):
        svc.save_results(run.run_id,[proposal(run,0,"tracked"),proposal(run,1)])
    summary=svc.get_summary(run.run_id)
    assert (summary.processed_frames,summary.algorithm_tracks,summary.observations)==(0,0,0)
    svc.save_result(run.run_id,proposal(run,0,"tracked"))
    with pytest.raises(TrackingEvidenceError):
        svc.save_results(run.run_id,[proposal(run,1,"lost","tracked"),proposal(run,4)])
    assert svc.get_summary(run.run_id).processed_frames == 1
    with SessionLocal() as s:
        assert s.get(TrackingProposal,(run.run_id,1)).state=="tracked"


def test_repository_outer_rollback(svc,run):
    with SessionLocal() as s:
        TrackingRepository(s).save_result(run.run_id,proposal(run,0,"tracked"))
        s.rollback()
    assert svc.get_summary(run.run_id).processed_frames == 0


@pytest.mark.parametrize("method,status", [
    ("complete_run","completed"),("fail_run","failed"),("cancel_run","cancelled"),
])
def test_terminal_run_immutable(svc,run,method,status):
    svc.save_result(run.run_id,proposal(run,0,"tracked"))
    result=getattr(svc,method)(run.run_id)
    assert result.status == status and result.finished_at>=result.started_at
    with pytest.raises(TrackingRunStateError):
        svc.save_result(run.run_id,proposal(run,1,"lost","tracked"))
    with pytest.raises(TrackingRunStateError):
        svc.complete_run(run.run_id)
    assert svc.get_summary(run.run_id).processed_frames==1


@pytest.mark.parametrize("error,status", [(RuntimeError,"failed"),(TrackingRunCancelled,"cancelled"),(KeyboardInterrupt,"cancelled")])
def test_managed_run_terminal_status(svc,source,error,status):
    with pytest.raises(error):
        with svc.managed_run(**metadata(source)) as rid:
            current=svc.get_summary(rid).state
            svc.save_result(rid,proposal(current,0,"tracked"))
            raise error("test")
    assert svc.get_summary(rid).state.status==status
    assert svc.get_summary(rid).processed_frames==1


def test_missing_tracking_run(svc):
    assert svc.get_summary(2**63-1) is None
    assert svc.get_result(2**63-1,0) is None
    with pytest.raises(TrackingRunNotFoundError):
        svc.complete_run(2**63-1)


@pytest.mark.parametrize("items",[[],(),[1,2,3,4],None,"bad"])
def test_batch_size(svc,run,items):
    with pytest.raises(ValueError):
        svc.save_results(run.run_id,items)


def test_two_writers_same_frame(svc,run):
    barrier=Barrier(2)
    def write():
        barrier.wait(timeout=10)
        try:
            svc.save_result(run.run_id,proposal(run,0,"tracked"))
            return "saved"
        except TrackingEvidenceError:
            return "rejected"
    with ThreadPoolExecutor(2) as pool:
        a,b=[pool.submit(write) for _ in range(2)]
        assert sorted([a.result(timeout=15),b.result(timeout=15)])==["rejected","saved"]
    assert svc.get_summary(run.run_id).processed_frames==1


@pytest.mark.parametrize("kind",["byte","bot","gmc"])
def test_real_trackers_from_saved_detections(svc,source,kind):
    if kind=="byte":
        tracker=ByteTrackTracker(ByteTrackConfig(emit_lifecycle=True,track_buffer=2))
    else:
        tracker=BoTSortTracker(BoTSortConfig(emit_lifecycle=True,track_buffer=2,
                              gmc_method="sparseOptFlow" if kind=="gmc" else "none"))
    def pixels(result):
        return FrameInput(result.frame_index,result.timestamp,np.zeros((240,320,3),np.uint8))
    summary=svc.run_saved_frames(source,tracker,range(10),frame_provider=pixels if kind=="gmc" else None)
    assert summary.state.status=="completed"
    assert summary.processed_frames==10
    assert summary.algorithm_tracks==2
    assert summary.unobserved_observations>0
    assert tracker.is_closed
    assert svc.get_result(summary.state.run_id,1).observations[0].state==TrackState.LOST
    history=svc.list_transitions(summary.state.run_id,1)
    assert any(event.transition.is_reactivation for event in history)
    assert history[-1].transition.state==TrackState.REMOVED


def test_source_missing_during_replay_preserves_prefix(svc,source):
    tracker=ByteTrackTracker(ByteTrackConfig(emit_lifecycle=True))
    with pytest.raises(TrackingEvidenceError,match="Missing"):
        svc.run_saved_frames(source,tracker,[0,1,99])
    with SessionLocal() as s:
        run=s.scalar(select(TrackingRun).where(TrackingRun.detection_run_id==source))
        assert run.status=="failed"
        assert svc.get_summary(run.id).processed_frames==2
    assert tracker.is_closed


def test_requires_lifecycle_before_adoption(svc,source):
    with ByteTrackTracker() as tracker:
        with pytest.raises(TrackingEvidenceError,match="emit_lifecycle"):
            svc.run_saved_frames(source,tracker,[0])
        assert not tracker.is_closed


def test_requires_gmc_image_provider(svc,source):
    with BoTSortTracker(BoTSortConfig(emit_lifecycle=True)) as tracker:
        with pytest.raises(TrackingEvidenceError,match="frame_provider"):
            svc.run_saved_frames(source,tracker,[0])
        assert not tracker.is_closed


@pytest.mark.parametrize("changes",[
    {"detection_index":99}, {"detection_frame_id":2**63-1},
    {"run_id":2**63-1}, {"tracker_id":999}, {"state":"invalid"},
    {"source":"unobserved"}, {"x1":None}, {"x2":float("inf")},
    {"tracking_confidence":2}, {"detection_confidence":-1},
    {"visibility":"lost"}, {"is_transition":False,"previous_state":"lost"},
    {"previous_state":"removed"}, {"frame_id":2**63-1},
])
def test_database_constraints(svc,run,changes):
    svc.save_result(run.run_id,proposal(run,0,"tracked"))
    with SessionLocal() as s:
        row=s.scalar(select(TrackingObservationRecord).where(TrackingObservationRecord.run_id==run.run_id))
        with pytest.raises(IntegrityError):
            with s.begin_nested():
                for key,value in changes.items():
                    setattr(row,key,value)
                s.flush()
                s.execute(text('SET CONSTRAINTS ALL IMMEDIATE'))


def test_source_deletion_cascades_and_single_evidence_protected(svc,run):
    svc.save_result(run.run_id,proposal(run,0,"tracked"))
    with SessionLocal.begin() as s:
        record=s.scalar(select(TrackingObservationRecord).where(TrackingObservationRecord.run_id==run.run_id))
        source_id=record.detection_frame_id
        with pytest.raises(IntegrityError):
            with s.begin_nested():
                s.execute(delete(DetectionRecord).where(DetectionRecord.frame_id==source_id))
                s.execute(text('SET CONSTRAINTS ALL IMMEDIATE'))
        s.execute(delete(DetectionRun).where(DetectionRun.id==run.detection_run_id))
    assert svc.get_summary(run.run_id) is None
    with SessionLocal() as s:
        for model in (TrackingFrame,TrackingProposal,TrackingObservationRecord):
            assert s.scalar(select(func.count()).select_from(model).where(model.run_id==run.run_id))==0


def test_configuration_snapshotted(svc, source):
    config={"emit_lifecycle":True,"nested":{"score":.25}}
    run=svc.open_run(**metadata(source,configuration=config))
    config["nested"]["score"]=.75
    with SessionLocal() as s:
        assert s.get(TrackingRun,run.run_id).configuration["nested"]["score"]==.25


@pytest.mark.parametrize("overrides", [{"backend_version":"fake"}, {"configuration":{}}])
def test_actual_tracker_provenance_cannot_be_overridden(svc,source,overrides):
    with ByteTrackTracker(ByteTrackConfig(emit_lifecycle=True)) as tracker:
        with pytest.raises(TrackingEvidenceError,match="differs"):
            svc.run_saved_frames(source,tracker,[0],**overrides)
        assert not tracker.is_closed


def test_cross_detection_run_frame_constraint(svc,run,video_id):
    other=source_run(video_id)
    with SessionLocal() as s:
        raw_row=DetectionRepository(s).get_frame(other,0)
        with pytest.raises(IntegrityError):
            with s.begin_nested():
                s.add(TrackingFrame(run_id=run.run_id,detection_run_id=run.detection_run_id,
                                    detection_frame_id=raw_row.id,processing_time_ms=1))
                s.flush()
                s.execute(text('SET CONSTRAINTS ALL IMMEDIATE'))


def test_protect_individual_source_frame_at_commit(svc,run):
    svc.save_result(run.run_id,proposal(run,0,"tracked"))
    with SessionLocal() as s:
        row=DetectionRepository(s).get_frame(run.detection_run_id,0)
        s.execute(delete(DetectionFrame).where(DetectionFrame.id==row.id))
        with pytest.raises(IntegrityError):
            s.commit()
        s.rollback()
    assert svc.get_result(run.run_id,0)==proposal(run,0,"tracked")
