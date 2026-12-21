"""Read-only alignment against real persisted ByteTrack output."""
from dataclasses import replace
from uuid import uuid4

import pytest
from sqlalchemy import delete, select, func
from sqlalchemy.orm import Session

from src.database.connection import SessionLocal
from src.database.models import Project, Video, DetectionRun, TrackingRun, TrackingFrame, TrackingObservationRecord
from src.detection import BoundingBox, Detection, DetectionResult, DetectionRunProvenance, EvaluationClass
from src.services import DetectionPersistenceService, TrackingPersistenceService, TrackingReferenceService
from src.tracking import (
    ByteTrackConfig, ByteTrackTracker, ReferenceTrackBox, TrackingReferenceFrame,
    TrackingReference, TrackingReferenceError,
)


@pytest.fixture
def saved():
    with SessionLocal.begin() as s:
        project=Project(name=f"Reference preparation test {uuid4()}")
        video=Video(project=project,filename="synthetic.mp4",file_path="test-only",
                    width=320,height=240,fps=25,duration=5)
        s.add(project)
        s.flush()
        project_id,video_id=project.id,video.id
    try:
        det=DetectionPersistenceService(SessionLocal)
        source=det.open_run(video_id,DetectionRunProvenance(
            backend="test",model_name="test-detector",model_version="v1",configuration={},environment={},
            timestamp_basis="nominal_fps",source_sha256="a"*64,
        )).run_id
        for index in range(5):
            det.save_result(source,DetectionResult(index,index/25,320,240,
                () if index in (1,3) else (Detection(BoundingBox(10,20,30,50),0,"person",.9),),
                "test-detector",1.25))
        det.complete_run(source)
        service=TrackingPersistenceService(SessionLocal)
        summary=service.run_saved_frames(source,ByteTrackTracker(ByteTrackConfig(emit_lifecycle=True)),range(5))
        ref=TrackingReference("synthetic-test","v1",video_id,"a"*64,1,"synthetic","test fixture",
            (EvaluationClass(0,"person"),),tuple(
                TrackingReferenceFrame(i,320,240,"approved",True,
                    () if i in (1,3) else (ReferenceTrackBox(101,0,BoundingBox(10,20,30,50)),))
                for i in range(5)))
        yield summary.state.run_id,source,ref
    finally:
        with SessionLocal.begin() as s:
            s.execute(delete(Project).where(Project.id==project_id))


@pytest.fixture
def service():
    return TrackingReferenceService(SessionLocal)


def test_real_aligned_reference_and_raw_predictions(saved,service):
    run,source,ref=saved
    record=service.prepare_run(run,ref)
    assert record.reference==ref
    assert record.run.detection_run_id==source
    assert record.run.tracker_name=="bytetrack"
    assert record.run.video_id==ref.video_id
    assert record.run.source_sha256==ref.source_sha256
    assert record.run.stored_frame_count==5
    assert record.run.first_stored_frame==0 and record.run.last_stored_frame==4
    assert record.run.detection_model_name=="test-detector"
    assert record.excluded_frame_count==0
    assert [r.frame_index for r in record.results]==list(range(5))
    assert record.results[0].observations[0].tracker_id!=ref.frames[0].boxes[0].reference_track_id
    assert record.results[1].input_detection_count==0
    assert record.results[1].observations[0].bbox is None


def test_reference_subinterval_reports_excluded_frames(saved,service):
    run,_,ref=saved
    limited=replace(ref,frames=ref.frames[1:4])
    result=service.prepare_run(run,limited)
    assert [r.frame_index for r in result.results]==[1,2,3]
    assert result.excluded_frame_count==2


@pytest.mark.parametrize("kind",["video","hash","step","missing","size","class","class_id"])
def test_taxonomy_and_coverage_rejection(saved,service,kind):
    run,_,ref=saved
    if kind=="video": ref=replace(ref,video_id=ref.video_id+1)
    if kind=="hash": ref=replace(ref,source_sha256="b"*64)
    if kind=="step": ref=replace(ref,frame_step=2,frames=ref.frames[::2])
    if kind=="missing":
        ref=replace(ref,frames=ref.frames+(replace(ref.frames[-1],frame_index=5),))
    if kind=="size":
        ref=replace(ref,frames=tuple(replace(f,frame_width=640) for f in ref.frames))
    if kind=="class": ref=replace(ref,classes=(EvaluationClass(0,"pedestrian"),))
    if kind=="class_id":
        ref=replace(ref,classes=(EvaluationClass(1,"person"),),
                    frames=tuple(replace(f,boxes=tuple(replace(b,class_id=1) for b in f.boxes)) for f in ref.frames))
    with pytest.raises(TrackingReferenceError):
        service.prepare_run(run,ref)


def test_other_prediction_class_preserved(saved,service):
    run,_,ref=saved
    ref=replace(ref,classes=(EvaluationClass(2,"car"),),
                frames=tuple(replace(f,boxes=()) for f in ref.frames))
    aligned=service.prepare_run(run,ref)
    assert aligned.results[0].observations[0].class_name=="person"
    assert aligned.reference.track_count==0


@pytest.mark.parametrize("status",["running","failed","cancelled"])
def test_incomplete_tracking_runs_rejected(saved,service,status):
    _,source,ref=saved
    persistence=TrackingPersistenceService(SessionLocal)
    state=persistence.open_run(detection_run_id=source,tracking_session_id=uuid4().hex,
                               tracker_name="test",backend_version="v1",configuration={})
    if status=="failed": persistence.fail_run(state.run_id)
    if status=="cancelled": persistence.cancel_run(state.run_id)
    with pytest.raises(TrackingReferenceError,match="completed tracking"):
        service.prepare_run(state.run_id,ref)


def test_source_missing_hash_rejected(saved,service):
    run,source,ref=saved
    with SessionLocal.begin() as s:
        s.get(DetectionRun,source).source_sha256=None
    with pytest.raises(TrackingReferenceError,match="SHA-256"):
        service.prepare_run(run,ref)


def test_no_mutations(saved,service):
    run,_,ref=saved
    def counts():
        with SessionLocal() as s:
            a=s.get(TrackingRun,run)
            f=s.scalar(select(func.count()).select_from(TrackingFrame).where(TrackingFrame.run_id==run))
            o=s.scalar(select(func.count()).select_from(TrackingObservationRecord).where(TrackingObservationRecord.run_id==run))
            return a.status,a.finished_at,f,o
    before=counts()
    service.prepare_run(run,ref)
    assert counts()==before


@pytest.mark.parametrize("run_id",[0,True,2**63-1])
def test_invalid_run_id(saved,service,run_id):
    _,_,ref=saved
    with pytest.raises(TrackingReferenceError):
        service.prepare_run(run_id,ref)


def test_completed_source_but_missing_tracking_frame(saved,service):
    _,source,ref=saved
    summary=TrackingPersistenceService(SessionLocal).run_saved_frames(
        source,ByteTrackTracker(ByteTrackConfig(emit_lifecycle=True)),range(3))
    with pytest.raises(TrackingReferenceError,match="approved reference frame 3"):
        service.prepare_run(summary.state.run_id,ref)


def test_incomplete_source_rejected(saved,service):
    run,source,ref=saved
    with SessionLocal.begin() as s:
        s.get(DetectionRun,source).status="failed"
    with pytest.raises(TrackingReferenceError,match="source detection run"):
        service.prepare_run(run,ref)
