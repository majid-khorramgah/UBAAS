"""Adapter contract tests: no model download, Ultralytics, or GPU required."""

from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np
import pytest

from src.detection import (
    DetectionError,
    DetectionInferenceError,
    DetectionModelError,
    DetectionService,
    DetectorConfigurationError,
    DetectorInterface,
    FrameInput,
    InvalidDetectionResultError,
    InvalidFrameError,
    YOLODetector,
    YOLODetectorConfig,
)
from src.detection import yolo_detector as adapter


def make_result(coords=(), scores=(), classes=(), shape=(60, 80)):
    return SimpleNamespace(
        orig_shape=shape,
        boxes=SimpleNamespace(
            xyxy=np.asarray(coords, dtype=float).reshape(-1, 4),
            conf=np.asarray(scores, dtype=float),
            cls=np.asarray(classes, dtype=float),
        ),
        names={0: "person", 1: "bicycle"},
    )


@pytest.fixture
def frame():
    return FrameInput(12, 0.48, np.zeros((60, 80, 3), dtype=np.uint8))


@pytest.fixture
def checkpoint(tmp_path):
    path = tmp_path / "test-model.pt"
    path.touch()  # Never opened by a real YOLO loader.
    return path


@pytest.fixture
def backend(monkeypatch, checkpoint):
    model = Mock(task="detect")
    model.predict.return_value = [make_result([(1, 2, 30, 50)], [0.9], [0])]
    loader = Mock(return_value=model)
    monkeypatch.setattr(adapter, "_load_yolo", loader)
    return model, loader


def test_interface_and_lazy_loading(checkpoint, backend, frame):
    model, loader = backend
    detector = YOLODetector(YOLODetectorConfig(model_path=checkpoint))
    assert isinstance(detector, DetectorInterface)
    assert not detector.is_loaded
    loader.assert_not_called()
    result = detector.detect(frame)
    detector.detect(frame)
    loader.assert_called_once_with(checkpoint)
    assert detector.is_loaded
    assert result.frame_index == frame.frame_index
    assert result.timestamp == frame.timestamp
    assert (result.frame_width, result.frame_height) == (80, 60)
    assert result.model_name == detector.model_name == checkpoint.name
    assert result.processing_time_ms >= 0
    assert result.detections[0].bbox.to_xyxy() == (1, 2, 30, 50)
    assert result.detections[0].class_name == "person"
    assert result.detections[0].confidence == pytest.approx(0.9)
    assert model.predict.call_count == 2


def test_predict_forwards_configuration(checkpoint, backend, frame):
    model, _ = backend
    detector = YOLODetector(YOLODetectorConfig(
        model_path=checkpoint, confidence_threshold=0.4, iou_threshold=0.6,
        image_size=(640, 480), device="cuda:0", classes=(0, 1),
        max_detections=25, half=True,
    ))
    detector.detect(frame)
    options = dict(model.predict.call_args.kwargs)
    assert np.array_equal(options.pop("source"), frame.image)
    assert options == dict(conf=0.4, iou=0.6, imgsz=(640, 480), device="cuda:0",
                           classes=[0, 1], max_det=25, half=True, stream=False,
                           verbose=False, save=False, visualize=False)


def test_filter_and_limit(checkpoint, backend, frame):
    model, _ = backend
    model.predict.return_value = [make_result(
        [(1, 2, 20, 50)] * 4, [0.6, 0.99, 0.1, 0.8], [0, 1, 0, 0])]
    detector = YOLODetector(YOLODetectorConfig(model_path=checkpoint, max_detections=1))
    result = detector.detect(frame)
    assert result.detection_count == 1
    assert result.detections[0].confidence == pytest.approx(0.8)
    assert result.detections[0].class_id == 0


def test_all_classes(checkpoint, backend, frame):
    model, _ = backend
    model.predict.return_value = [make_result([(1, 2, 20, 50)], [0.8], [1])]
    detector = YOLODetector(YOLODetectorConfig(model_path=checkpoint, classes=None))
    assert detector.detect(frame).detections[0].class_name == "bicycle"
    assert model.predict.call_args.kwargs["classes"] is None


def test_empty_detections_through_service(checkpoint, backend, frame):
    model, _ = backend
    model.predict.return_value = [make_result()]
    service = DetectionService(YOLODetector(YOLODetectorConfig(model_path=checkpoint)))
    result = service.detect(frame)
    assert result.detections == ()
    assert result.frame_index == frame.frame_index
    service.close()
    assert service.is_closed


def test_invalid_config():
    with pytest.raises(DetectorConfigurationError):
        YOLODetector(object())


def test_cpu_half_rejected():
    with pytest.raises(DetectorConfigurationError):
        YOLODetector(YOLODetectorConfig(device="cpu", half=True))


def test_missing_weight_does_not_trigger_download(tmp_path, backend, frame):
    _, loader = backend
    detector = YOLODetector(YOLODetectorConfig(model_path=tmp_path / "missing.pt"))
    with pytest.raises(DetectionModelError, match="local .pt"):
        detector.detect(frame)
    loader.assert_not_called()


@pytest.mark.parametrize("error", [ImportError("missing"), RuntimeError("load failed")])
def test_loading_error_preserves_cause(checkpoint, backend, frame, error):
    _, loader = backend
    loader.side_effect = error
    detector = YOLODetector(YOLODetectorConfig(model_path=checkpoint))
    with pytest.raises(DetectionModelError) as exc:
        detector.detect(frame)
    assert exc.value.__cause__ is error
    assert not detector.is_loaded


def test_wrong_model_task(checkpoint, backend, frame):
    model, _ = backend
    model.task = "classify"
    with pytest.raises(DetectionModelError):
        YOLODetector(YOLODetectorConfig(model_path=checkpoint)).detect(frame)


def test_inference_error(checkpoint, backend, frame):
    model, _ = backend
    error = RuntimeError("simulated failure")
    model.predict.side_effect = error
    with pytest.raises(DetectionInferenceError) as exc:
        DetectionService(YOLODetector(YOLODetectorConfig(model_path=checkpoint))).detect(frame)
    assert exc.value.__cause__ is error


@pytest.mark.parametrize("shape", [(60, 80), (60, 80, 1), (60, 80, 3), (60, 80, 4)])
def test_supported_images_are_prepared_without_mutation(checkpoint, backend, shape):
    model, _ = backend
    image = np.full(shape, 7, dtype=np.uint8)
    frame = FrameInput(0, 0, image)
    def predict(**kwargs):
        source = kwargs["source"]
        assert source.shape == (60, 80, 3)
        assert source.flags.c_contiguous
        assert np.all(source == 7)
        source[:] = 0
        return [make_result()]
    model.predict.side_effect = predict
    YOLODetector(YOLODetectorConfig(model_path=checkpoint)).detect(frame)
    assert np.all(image == 7)


def test_invalid_frame_rejected_before_loading(checkpoint, backend):
    _, loader = backend
    detector = YOLODetector(YOLODetectorConfig(model_path=checkpoint))
    for value in (object(), FrameInput(0, 0, np.zeros((60, 80, 3), dtype=np.float32))):
        with pytest.raises(InvalidFrameError):
            detector.detect(value)
    loader.assert_not_called()


@pytest.mark.parametrize("raw", [[], [make_result(), make_result()], [make_result(shape=(40, 80))],
    [SimpleNamespace(orig_shape=(60, 80), boxes=None)],
    [make_result([(1, 2, 90, 50)], [0.9], [0])],
    [make_result([(1, 2, 20, 50)], [1.1], [0])],
    [make_result([(1, 2, 20, 50)], [0.9], [0.5])],
    [make_result([(1, 2, 20, 50)], [0.9], [9])],
    [make_result([(1, 2, 20, 50)], [], [0])],
    [make_result([(1, 2, 1, 50)], [0.9], [0])],
])
def test_malformed_output_is_rejected(checkpoint, backend, frame, raw):
    model, _ = backend
    model.predict.return_value = raw
    with pytest.raises(InvalidDetectionResultError):
        YOLODetector(YOLODetectorConfig(model_path=checkpoint)).detect(frame)


def test_close_is_idempotent_and_terminal(checkpoint, backend, frame):
    _, loader = backend
    detector = YOLODetector(YOLODetectorConfig(model_path=checkpoint))
    detector.detect(frame)
    detector.close()
    detector.close()
    assert detector.is_closed and not detector.is_loaded
    with pytest.raises(DetectionError, match="closed"):
        detector.detect(frame)
    loader.assert_called_once()


def test_tensor_like_conversion(checkpoint, backend, frame):
    model, _ = backend
    result = make_result([(1, 2, 30, 50)], [0.9], [0])
    for field in ("xyxy", "conf", "cls"):
        tensor = Mock()
        tensor.detach.return_value.cpu.return_value.numpy.return_value = getattr(result.boxes, field)
        setattr(result.boxes, field, tensor)
    model.predict.return_value = [result]
    detector = YOLODetector(YOLODetectorConfig(model_path=checkpoint))
    assert detector.detect(frame).detection_count == 1
    result.boxes.xyxy.detach.return_value.cpu.assert_called_once()
