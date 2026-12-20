"""Exercise image/video integration and opt-in real local YOLO inference."""

import hashlib
import json
import os
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import cv2
import numpy as np
import pytest

from scripts.run_yolo_smoke import collect_observations, main, run_smoke
from src.detection import DetectionService, YOLODetector, YOLODetectorConfig
from src.detection import yolo_detector as adapter


def _image(path, image):
    success, encoded = cv2.imencode(".png", image)
    assert success
    path.write_bytes(encoded.tobytes())
    return path


def _video(path, images):
    height, width = images[0].shape[:2]
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), 10.0, (width, height))
    assert writer.isOpened(), "MJPG video writer unavailable"
    try:
        for image in images:
            writer.write(image)
    finally:
        writer.release()
    return path


@pytest.fixture
def image(tmp_path):
    return _image(tmp_path / "sample.png", np.zeros((60, 80, 3), dtype=np.uint8))


@pytest.fixture
def video(tmp_path):
    return _video(tmp_path / "sample.avi", [np.full((60, 80, 3), i * 20, np.uint8) for i in range(6)])


@pytest.fixture
def mocked_config(tmp_path, monkeypatch):
    path = tmp_path / "fake.pt"
    path.write_bytes(b"mock-only checkpoint")
    model = Mock(task="detect")
    def predict(**kwargs):
        height, width = kwargs["source"].shape[:2]
        return [SimpleNamespace(
            orig_shape=(height, width), names={0: "person"},
            boxes=SimpleNamespace(xyxy=np.array([[1., 2., 30., 40.]]),
                                  conf=np.array([0.9]), cls=np.array([0.])),
        )]
    model.predict.side_effect = predict
    monkeypatch.setattr(adapter, "_load_yolo", Mock(return_value=model))
    return YOLODetectorConfig(model_path=path, device="cpu"), model


def test_image_pipeline_preserves_input(image, mocked_config):
    config, model = mocked_config
    before = image.read_bytes()
    report, preview = run_smoke(image, "image", config, require_person=True)
    assert report["frames_processed"] == 1
    frame = report["frames"][0]
    assert (frame["frame_index"], frame["timestamp_seconds"]) == (0, 0.0)
    assert (frame["frame_width"], frame["frame_height"]) == (80, 60)
    assert frame["detections"][0]["bbox_xyxy"] == [1, 2, 30, 40]
    assert preview.shape == (60, 80, 3) and np.any(preview)
    assert image.read_bytes() == before
    model.predict.assert_called_once()
    assert report["checkpoint"]["sha256"] == hashlib.sha256(config.model_path.read_bytes()).hexdigest()
    assert report["configuration"]["device_requested"] == "cpu"


def test_video_pipeline_reads_sequential_frames(video, mocked_config):
    config, model = mocked_config
    original = video.read_bytes()
    report, preview = run_smoke(video, "video", config, max_frames=3, frame_step=2)
    assert report["frames_processed"] == 3
    assert report["timestamp_basis"] == "nominal_frame_index_divided_by_fps"
    assert [r["frame_index"] for r in report["frames"]] == [0, 2, 4]
    assert [r["timestamp_seconds"] for r in report["frames"]] == pytest.approx([0, .2, .4])
    assert report["total_detection_observations"] == 3
    assert model.predict.call_count == 3
    assert video.read_bytes() == original
    assert preview.shape == (60, 80, 3)


def test_video_stops_at_end_of_file(video, mocked_config):
    config, model = mocked_config
    report, _ = run_smoke(video, "video", config, max_frames=100)
    assert report["frames_processed"] == 6
    assert model.predict.call_count == 6


@pytest.mark.parametrize("limit,step", [(0, 1), (1, 0), (True, 1), (1, -1)])
def test_invalid_sampling_rejected(video, mocked_config, limit, step):
    config, model = mocked_config
    with pytest.raises(ValueError, match="positive integers"):
        run_smoke(video, "video", config, max_frames=limit, frame_step=step)
    model.predict.assert_not_called()


def test_positive_check_explicitly_fails_for_zero_detections(image, mocked_config):
    config, model = mocked_config
    model.predict.side_effect = None
    model.predict.return_value = [SimpleNamespace(orig_shape=(60, 80), names={0: "person"},
        boxes=SimpleNamespace(xyxy=np.empty((0, 4)), conf=np.empty(0), cls=np.empty(0)))]
    report, _ = run_smoke(image, "image", config)
    assert report["total_detection_observations"] == 0
    with pytest.raises(ValueError, match="positive smoke check failed"):
        run_smoke(image, "image", config, require_person=True)


def test_missing_source_leaves_caller_owned_service_open(tmp_path, mocked_config):
    config, _ = mocked_config
    detector = YOLODetector(config)
    service = DetectionService(detector)
    with pytest.raises(FileNotFoundError):
        collect_observations(service, tmp_path / "absent.png", "image")
    # The caller owns the service, so collection never closes it unexpectedly.
    assert not service.is_closed
    service.close()
    assert detector.is_closed


def test_cli_writes_new_files(image, mocked_config, tmp_path, capsys):
    config, _ = mocked_config
    report = tmp_path / "out.json"
    preview = tmp_path / "out.png"
    args = ["--weights", str(config.model_path), "--source", str(image), "--kind", "image",
            "--report", str(report), "--preview", str(preview), "--require-person"]
    assert main(args) == 0
    assert json.loads(report.read_text())["total_detection_observations"] == 1
    assert json.loads(capsys.readouterr().out)["frames_processed"] == 1
    assert cv2.imread(str(preview)).shape == (60, 80, 3)
    prior = report.read_bytes()
    assert main(args) == 1
    assert report.read_bytes() == prior


def test_cli_cannot_overwrite_source(image, mocked_config):
    config, model = mocked_config
    before = image.read_bytes()
    assert main(["--weights", str(config.model_path), "--source", str(image), "--kind", "image",
                 "--preview", str(image)]) == 1
    assert image.read_bytes() == before
    model.predict.assert_not_called()


def _real_config_and_image():
    weight_path = os.environ.get("UBAAS_YOLO_WEIGHTS")
    if not weight_path:
        pytest.skip("Set UBAAS_YOLO_WEIGHTS to opt in to real checkpoint inference.")
    weights = Path(weight_path)
    assert weights.is_file(), f"Opt-in checkpoint does not exist: {weights}"
    sample = os.environ.get("UBAAS_YOLO_SAMPLE_IMAGE")
    if sample:
        image = cv2.imdecode(np.fromfile(sample, dtype=np.uint8), cv2.IMREAD_COLOR)
        assert image is not None, "Opt-in sample image is not decodable"
        image = cv2.resize(image, (640, 480))
    else:
        image = np.zeros((480, 640, 3), dtype=np.uint8)
    return YOLODetectorConfig(model_path=weights,
                              device=os.environ.get("UBAAS_YOLO_DEVICE", "cpu")), image, bool(sample)


def test_real_checkpoint_image(tmp_path):
    config, image, positive = _real_config_and_image()
    path = _image(tmp_path / "real-image.png", image)
    report, _ = run_smoke(path, "image", config, require_person=positive)
    assert report["frames_processed"] == 1
    assert report["frames"][0]["frame_width"] == 640
    assert report["environment"]["ultralytics"] is not None


def test_real_checkpoint_video(tmp_path):
    config, image, positive = _real_config_and_image()
    path = _video(tmp_path / "real-video.avi", [image] * 5)
    report, _ = run_smoke(path, "video", config, max_frames=3, frame_step=2, require_person=positive)
    assert [r["frame_index"] for r in report["frames"]] == [0, 2, 4]
    assert [r["timestamp_seconds"] for r in report["frames"]] == pytest.approx([0, .2, .4])
    assert all(r["frame_width"] == 640 for r in report["frames"])
