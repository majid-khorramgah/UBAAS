"""Read-only PostgreSQL evaluation, scoped references and CLI reports."""

from dataclasses import replace
import json
from uuid import uuid4

import pytest
from sqlalchemy import delete

from src.database.connection import SessionLocal
from src.database.models import Project, Video
from src.database.repositories import DetectionRepository, DetectionRepositoryError, DetectionRunNotFoundError
from src.detection import (
    BoundingBox, Detection, DetectionResult, DetectionRunProvenance, DetectionReference,
    EvaluationClass, ReferenceFrame, ReferenceBox, DetectionEvaluationError, DetectionEvaluationOptions,
)
from src.services import DetectionPersistenceService, DetectionEvaluationService

A = BoundingBox(0, 0, 10, 10)
PERSON = EvaluationClass(0, "person")


@pytest.fixture
def video_id():
    with SessionLocal.begin() as session:
        project = Project(name=f"UBAAS 6.3.5 test {uuid4()}")
        video = Video(project=project, filename="test.avi", file_path="test-only.avi",
                      width=100, height=100, fps=10, duration=1)
        session.add(project)
        session.flush()
        project_id, vid = project.id, video.id
    try:
        yield vid
    finally:
        with SessionLocal.begin() as session:
            session.execute(delete(Project).where(Project.id == project_id))


def provenance(source_hash="a"*64):
    return DetectionRunProvenance("test", "test.pt", "v1", {"confidence_threshold": .1},
                                  {"device": "cpu"}, "nominal_fps", "b"*64, source_hash)


def result(index, *detections):
    return DetectionResult(index, index / 10, 100, 100, detections, "test.pt", 2.0)


def pred(conf=.9):
    return Detection(A, 0, "person", conf)


def reference(video_id, indices=(0, 2)):
    return DetectionReference(
        "reviewed-test", "v1", video_id, "a"*64, (PERSON,),
        tuple(ReferenceFrame(i, 100, 100, "approved", True,
                             (ReferenceBox(0, A),) if i == 0 else ()) for i in indices),
    )


@pytest.fixture
def completed(video_id):
    service = DetectionPersistenceService(SessionLocal)
    with service.managed_run(video_id, provenance()) as run_id:
        service.save_results(run_id, [result(0, pred()), result(1, pred()), result(2)])
    return run_id


def test_run_evaluation_scope_provenance_and_read_only(video_id, completed):
    service = DetectionEvaluationService(SessionLocal, read_batch_size=1)
    ref = reference(video_id)
    report = service.evaluate_run(completed, ref)
    assert report.run.run_id == completed and report.run.video_id == video_id
    assert report.run.status == "completed" and report.run.finished_at
    assert report.run.configuration == {"confidence_threshold": .1}
    assert report.run.environment == {"device": "cpu"}
    assert report.run.source_sha256 == "a"*64 and report.run.weights_sha256 == "b"*64
    assert report.reference_sha256 == ref.content_sha256
    assert report.reference_id == "reviewed-test" and report.reference_version == "v1"
    assert report.stored_run_frames == 3 and report.excluded_unreviewed_frames == 1
    assert report.metrics.evaluated_frames == 2
    assert report.metrics.operating_point.true_positives == 1
    assert report.metrics.operating_point.false_positives == 0
    assert report.metrics.mean_ap == 1
    assert service.evaluate_run(completed, ref) == report
    with SessionLocal() as session:
        repo = DetectionRepository(session)
        assert repo.get_run(completed).status == "completed"
        assert repo.count_frames(completed) == 3
        assert repo.get_result(completed, 0) == result(0, pred())
        assert repo.get_result(completed, 2) == result(2)


def test_missing_processed_frame_rejected(video_id, completed):
    with pytest.raises(DetectionEvaluationError, match="did not process approved"):
        DetectionEvaluationService(SessionLocal).evaluate_run(completed, reference(video_id, (0, 4)))


@pytest.mark.parametrize("change", ["video", "hash", "dimensions"])
def test_reference_identity_and_geometry_validation(video_id, completed, change):
    ref = reference(video_id)
    if change == "video":
        ref = replace(ref, video_id=video_id + 1)
    elif change == "hash":
        ref = replace(ref, source_sha256="c"*64)
    else:
        ref = replace(ref, frames=(replace(ref.frames[0], frame_width=200), ref.frames[1]))
    with pytest.raises(DetectionEvaluationError):
        DetectionEvaluationService(SessionLocal).evaluate_run(completed, ref)


@pytest.mark.parametrize("status", ["pending", "running", "failed", "cancelled"])
def test_noncompleted_runs_rejected(video_id, status):
    persistence = DetectionPersistenceService(SessionLocal)
    if status == "pending":
        state = persistence.create_run(video_id, provenance())
    else:
        state = persistence.open_run(video_id, provenance())
        if status == "failed":
            persistence.fail_run(state.run_id)
        elif status == "cancelled":
            persistence.cancel_run(state.run_id)
    with pytest.raises(DetectionEvaluationError, match="Only completed"):
        DetectionEvaluationService(SessionLocal).evaluate_run(state.run_id, reference(video_id))


def test_unknown_run_rejected(video_id):
    with pytest.raises(DetectionRunNotFoundError):
        DetectionEvaluationService(SessionLocal).evaluate_run(2**63 - 1, reference(video_id))


def test_run_without_source_hash_is_not_evaluable(video_id):
    persistence = DetectionPersistenceService(SessionLocal)
    with persistence.managed_run(video_id, provenance(None)) as run_id:
        persistence.save_result(run_id, result(0, pred()))
    with pytest.raises(DetectionEvaluationError, match="SHA-256"):
        DetectionEvaluationService(SessionLocal).evaluate_run(run_id, reference(video_id, (0,)))


def test_target_run_isolation(video_id, completed):
    persistence = DetectionPersistenceService(SessionLocal)
    with persistence.managed_run(video_id, provenance()) as second:
        persistence.save_results(second, [result(0), result(2)])
    service = DetectionEvaluationService(SessionLocal)
    assert service.evaluate_run(completed, reference(video_id)).metrics.mean_ap == 1
    r = service.evaluate_run(second, reference(video_id))
    assert r.metrics.mean_ap == 0
    assert r.metrics.operating_point.false_negatives == 1


def test_repository_specific_frames_are_sorted_and_missing_omitted(completed):
    with SessionLocal() as session:
        repo = DetectionRepository(session)
        assert repo.get_results_for_frames(completed, [2, 0, 9]) == [result(0, pred()), result(2)]
        assert repo.get_results_for_frames(completed, []) == []
        with pytest.raises(DetectionRepositoryError):
            repo.get_results_for_frames(completed, [0, 0])
        with pytest.raises(DetectionRepositoryError):
            repo.get_results_for_frames(completed, list(range(501)))


@pytest.mark.parametrize("bad", [0, 501, True, 2.5])
def test_batch_size_validation(bad):
    with pytest.raises(ValueError):
        DetectionEvaluationService(SessionLocal, read_batch_size=bad)


def test_cli_output_new_report_and_no_overwrite(video_id, completed, tmp_path, capsys):
    from scripts.evaluate_detections import main
    path = tmp_path / "ground_truth.json"
    path.write_text(json.dumps(reference(video_id).to_dict()), encoding="utf-8")
    out = tmp_path / "report.json"
    args = ["--run-id", str(completed), "--reference", str(path), "--output", str(out)]
    assert main(args) == 0
    payload = json.loads(out.read_text(encoding="utf-8"))
    assert payload["run"]["run_id"] == completed and payload["metrics"]["map_50_95"] == 1
    before = out.read_bytes()
    assert main(args) == 1
    assert out.read_bytes() == before
    assert "already exists" in capsys.readouterr().err


def test_cli_stdout_custom_thresholds(video_id, completed, tmp_path, capsys):
    from scripts.evaluate_detections import main
    path = tmp_path / "reference.json"
    path.write_text(json.dumps(reference(video_id).to_dict()), encoding="utf-8")
    assert main(["--run-id", str(completed), "--reference", str(path),
                 "--ap-ious", ".5", ".75", "--confidence", ".95"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["metrics"]["map_50"] == 1
    assert report["metrics"]["map_50_95"] is None
    assert report["metrics"]["operating_point"]["false_negatives"] == 1


def test_cli_bad_reference_has_no_output(video_id, completed, tmp_path, capsys):
    from scripts.evaluate_detections import main
    path = tmp_path / "invalid.json"
    path.write_text("{}", encoding="utf-8")
    out = tmp_path / "report.json"
    assert main(["--run-id", str(completed), "--reference", str(path), "--output", str(out)]) == 1
    assert not out.exists()
    assert "failed" in capsys.readouterr().err
