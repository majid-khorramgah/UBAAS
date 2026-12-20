
import numpy as np
import pytest

from src.detection.interfaces import DetectorInterface
from src.detection.models import (
    BoundingBox,
    Detection,
    DetectionResult,
    FrameInput,
)


class MockDetector(DetectorInterface):
    """
    Lightweight detector used only for interface testing.
    """

    @property
    def model_name(self) -> str:
        return "mock-detector"

    def detect(self, frame: FrameInput) -> DetectionResult:
        detection = Detection(
            bbox=BoundingBox(
                x1=10,
                y1=20,
                x2=100,
                y2=200,
            ),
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
            processing_time_ms=1.0,
        )


class IncompleteDetector(DetectorInterface):
    """
    Deliberately incomplete implementation.
    """

    @property
    def model_name(self) -> str:
        return "incomplete-detector"


@pytest.fixture
def sample_frame():
    image = np.zeros((720, 1280, 3), dtype=np.uint8)

    return FrameInput(
        frame_index=15,
        timestamp=0.5,
        image=image,
    )


def test_detector_interface_is_abstract():
    with pytest.raises(TypeError):
        DetectorInterface()


def test_detector_requires_detect_implementation():
    with pytest.raises(TypeError):
        IncompleteDetector()


def test_mock_detector_can_be_instantiated():
    detector = MockDetector()

    assert detector.model_name == "mock-detector"


def test_mock_detector_returns_detection_result(sample_frame):
    detector = MockDetector()

    result = detector.detect(sample_frame)

    assert isinstance(result, DetectionResult)
    assert result.frame_index == sample_frame.frame_index
    assert result.timestamp == sample_frame.timestamp
    assert result.frame_width == sample_frame.width
    assert result.frame_height == sample_frame.height


def test_mock_detector_returns_person_detection(sample_frame):
    detector = MockDetector()

    result = detector.detect(sample_frame)

    assert result.detection_count == 1
    assert result.detections[0].class_name == "person"
    assert result.detections[0].confidence == 0.95


def test_detector_close_can_be_called():
    detector = MockDetector()

    assert detector.close() is None
