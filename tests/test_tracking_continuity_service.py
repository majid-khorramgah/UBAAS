"""PostgreSQL integration against actual persisted ByteTrack output."""
from dataclasses import asdict,replace
import json

import pytest
from sqlalchemy import select,func

from scripts.analyze_tracking_continuity import main
from src.database.connection import SessionLocal
from src.database.models import TrackingRun, TrackingFrame, TrackingObservationRecord
from src.services import TrackingContinuityService, TrackingReferenceService
from src.tracking import (
    TrackingReferenceDataset, TrackingReferenceError, TrackingEvaluationOptions,
    analyze_tracking_continuity,
)
from test_tracking_reference_service import saved


def dataset(ref):
    return TrackingReferenceDataset("test-continuity","v1","development",(ref,))


def test_service_exact_reference_equivalence(saved):
    run,source,ref=saved
    ds=dataset(ref)
    report=TrackingContinuityService(SessionLocal).analyze_run(run,ds,ref.reference_id)
    prepared=TrackingReferenceService(SessionLocal).prepare_run(run,ref)
    assert report.analysis==analyze_tracking_continuity(ref,prepared.results)
    assert report.dataset_sha256==ds.content_sha256
    assert report.reference_origin=="synthetic"
    assert report.run.detection_run_id==source
    assert report.analysis.coverage.unobserved>=1
    assert report.analysis.frame_count==5 and report.excluded_frames==0
    assert json.loads(json.dumps(asdict(report),allow_nan=False))["schema_version"]==1


def test_subinterval(saved):
    run,_,ref=saved
    ref=replace(ref,frames=ref.frames[1:4])
    report=TrackingContinuityService(SessionLocal).analyze_run(run,dataset(ref),ref.reference_id,
                 TrackingEvaluationOptions(.75,True,True))
    assert report.excluded_frames==2 and report.analysis.frame_count==3
    assert report.analysis.options.identity_iou_threshold==.75


@pytest.mark.parametrize("kind",["missing_id","wrong_hash","wrong_video","missing_frame","invalid_run"])
def test_fail_closed(saved,kind):
    run,_,ref=saved
    key=ref.reference_id
    if kind=="missing_id": key="missing"
    if kind=="wrong_hash": ref=replace(ref,source_sha256="b"*64)
    if kind=="wrong_video": ref=replace(ref,video_id=ref.video_id+1)
    if kind=="missing_frame": ref=replace(ref,frames=ref.frames+(replace(ref.frames[-1],frame_index=5),))
    if kind=="invalid_run": run=0
    with pytest.raises(TrackingReferenceError):
        TrackingContinuityService(SessionLocal).analyze_run(run,dataset(ref),key)


def test_report_does_not_mutate_run(saved):
    run,_,ref=saved
    def before():
        with SessionLocal() as s:
            r=s.get(TrackingRun,run)
            return (r.status,r.finished_at,s.scalar(select(func.count()).select_from(TrackingFrame)
                .where(TrackingFrame.run_id==run)),s.scalar(select(func.count()).select_from(TrackingObservationRecord)
                .where(TrackingObservationRecord.run_id==run)))
    original=before()
    TrackingContinuityService(SessionLocal).analyze_run(run,dataset(ref),ref.reference_id)
    assert before()==original


def test_cli_completed_run_and_provenance(saved,tmp_path,capsys):
    run,_,ref=saved
    path=tmp_path/"dataset.json"
    path.write_text(json.dumps(dataset(ref).to_dict()),encoding="utf-8")
    output=tmp_path/"audit.json"
    assert main(["run","--dataset",str(path),"--reference-id",ref.reference_id,
                 "--run-id",str(run),"--output",str(output)])==0
    report=json.loads(output.read_text())
    assert report==json.loads(capsys.readouterr().out)
    assert report["run"]["run_id"]==run
    assert report["analysis"]["reference_sha256"]==ref.content_sha256
