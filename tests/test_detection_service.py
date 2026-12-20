
import numpy as np
import pytest

from src.detection.detector_service import DetectionService
from src.detection.exceptions import (
    DetectionError,
    DetectionInferenceError,
    InvalidDetectionResultError,
    InvalidFrameError,
)
from src.detection.interfaces import DetectorInterface
from src.detection.models import (
    BoundingBox,
    Detection,
    DetectionResult,
    FrameInput,
)


class MockDetector(DetectorInterface):

    def __init__(self):
        self.close_called = False

    @property
    def model_name(self):
        return "mock-detector"

    def detect(self, frame):
        detection = Detection(
            bbox=BoundingBox(100, 100, 300, 500),
            class_id=0,
            class_name="person",
            confidence=0.95,
        )

        return DetectionResult(
            frame_index=frame.frame_index,
            timestamp=frame.timestamp,
            frame_width=frame.width,
            frame_height=frame.height,
            detections=(detection,),
            model_name=self.model_name,
            processing_time_ms=5.0,
        )

    def close(self):
        self.close_called = True


class FailingDetector(MockDetector):

    def detect(self, frame):
        raise RuntimeError("Simulated inference failure.")


class DetectionErrorDetector(MockDetector):

    def detect(self, frame):
        raise DetectionError("Detector-specific error.")


class InvalidOutputDetector(MockDetector):

    def detect(self, frame):
        return "invalid output"


class MismatchedFrameDetector(MockDetector):

    def detect(self, frame):
        return DetectionResult(
            frame_index=frame.frame_index + 1,
            timestamp=frame.timestamp,
            frame_width=frame.width,
            frame_height=frame.height,
            detections=(),
            model_name=self.model_name,
            processing_time_ms=5.0,
        )


class MismatchedTimestampDetector(MockDetector):

    def detect(self, frame):
        return DetectionResult(
            frame_index=frame.frame_index,
            timestamp=frame.timestamp + 1.0,
            frame_width=frame.width,
            frame_height=frame.height,
            detections=(),
            model_name=self.model_name,
            processing_time_ms=5.0,
        )


class MismatchedDimensionsDetector(MockDetector):

    def detect(self, frame):
        return DetectionResult(
            frame_index=frame.frame_index,
            timestamp=frame.timestamp,
            frame_width=frame.width - 1,
            frame_height=frame.height,
            detections=(),
            model_name=self.model_name,
            processing_time_ms=5.0,
        )


class MismatchedModelDetector(MockDetector):

    def detect(self, frame):
        return DetectionResult(
            frame_index=frame.frame_index,
            timestamp=frame.timestamp,
            frame_width=frame.width,
            frame_height=frame.height,
            detections=(),
            model_name="another-model",
            processing_time_ms=5.0,
        )


@pytest.fixture
def sample_frame():
    image = np.zeros((720, 1280, 3), dtype=np.uint8)

    return FrameInput(
        frame_index=15,
        timestamp=0.5,
        image=image,
    )


def test_service_creation():
    detector = MockDetector()
    service = DetectionService(detector)

    assert service.detector is detector
    assert service.model_name == "mock-detector"
    assert not service.is_closed


def test_service_rejects_invalid_detector():
    with pytest.raises(ValueError):
        DetectionService(object())


def test_detect_returns_detection_result(sample_frame):
    service = DetectionService(MockDetector())

    result = service.detect(sample_frame)

    assert isinstance(result, DetectionResult)
    assert result.frame_index == 15
    assert result.detection_count == 1
    assert result.detections[0].class_name == "person"


def test_detect_preserves_frame_metadata(sample_frame):
    service = DetectionService(MockDetector())

    result = service.detect(sample_frame)

    assert result.frame_index == sample_frame.frame_index
    assert result.timestamp == sample_frame.timestamp
    assert result.frame_width == sample_frame.width
    assert result.frame_height == sample_frame.height


def test_detect_rejects_invalid_frame():
    service = DetectionService(MockDetector())

    with pytest.raises(InvalidFrameError):
        service.detect(object())


def test_detect_wraps_unexpected_inference_error(sample_frame):
    service = DetectionService(FailingDetector())

    with pytest.raises(DetectionInferenceError):
        service.detect(sample_frame)


def test_detect_preserves_detection_errors(sample_frame):
    service = DetectionService(DetectionErrorDetector())

    with pytest.raises(DetectionError) as error:
        service.detect(sample_frame)

    assert not isinstance(
        error.value, DetectionInferenceError
    )


def test_detect_rejects_invalid_output(sample_frame):
    service = DetectionService(InvalidOutputDetector())

    with pytest.raises(InvalidDetectionResultError):
        service.detect(sample_frame)


def test_detect_rejects_mismatched_frame_index(sample_frame):
    service = DetectionService(MismatchedFrameDetector())

    with pytest.raises(InvalidDetectionResultError):
        service.detect(sample_frame)


def test_detect_rejects_mismatched_timestamp(sample_frame):
    service = DetectionService(MismatchedTimestampDetector())

    with pytest.raises(InvalidDetectionResultError):
        service.detect(sample_frame)


def test_detect_rejects_mismatched_dimensions(sample_frame):
    service = DetectionService(MismatchedDimensionsDetector())

    with pytest.raises(InvalidDetectionResultError):
        service.detect(sample_frame)


def test_detect_rejects_mismatched_model_name(sample_frame):
    service = DetectionService(MismatchedModelDetector())

    with pytest.raises(InvalidDetectionResultError):
        service.detect(sample_frame)


def test_close_releases_detector_resources():
    detector = MockDetector()
    service = DetectionService(detector)

    service.close()

    assert detector.close_called
    assert service.is_closed


def test_close_is_idempotent():
    detector = MockDetector()
    service = DetectionService(detector)

    service.close()
    service.close()

    assert detector.close_called
    assert service.is_closed


def test_detect_fails_after_service_is_closed(sample_frame):
    service = DetectionService(MockDetector())
    service.close()

    with pytest.raises(DetectionError):
        service.detect(sample_frame)
