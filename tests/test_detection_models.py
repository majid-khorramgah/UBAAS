
import numpy as np
import pytest

from src.detection.models import (
    BoundingBox,
    Detection,
    DetectionResult,
    FrameInput,
)


@pytest.fixture
def sample_image():
    return np.zeros((720, 1280, 3), dtype=np.uint8)


@pytest.fixture
def sample_bbox():
    return BoundingBox(
        x1=100,
        y1=120,
        x2=300,
        y2=500,
    )


@pytest.fixture
def sample_detection(sample_bbox):
    return Detection(
        bbox=sample_bbox,
        class_id=0,
        class_name="person",
        confidence=0.95,
    )


def test_frame_input_creation(sample_image):
    frame = FrameInput(
        frame_index=10,
        timestamp=0.4,
        image=sample_image,
    )

    assert frame.frame_index == 10
    assert frame.timestamp == 0.4
    assert frame.width == 1280
    assert frame.height == 720


def test_frame_input_accepts_grayscale_image():
    image = np.zeros((480, 640), dtype=np.uint8)

    frame = FrameInput(
        frame_index=0,
        timestamp=0.0,
        image=image,
    )

    assert frame.width == 640
    assert frame.height == 480


@pytest.mark.parametrize("frame_index", [-1, 1.5, True])
def test_frame_input_rejects_invalid_frame_index(
    sample_image, frame_index
):
    with pytest.raises(ValueError):
        FrameInput(
            frame_index=frame_index,
            timestamp=0.0,
            image=sample_image,
        )


@pytest.mark.parametrize("timestamp", [-1, float("nan"), float("inf")])
def test_frame_input_rejects_invalid_timestamp(
    sample_image, timestamp
):
    with pytest.raises(ValueError):
        FrameInput(
            frame_index=0,
            timestamp=timestamp,
            image=sample_image,
        )


def test_frame_input_rejects_non_numpy_image():
    with pytest.raises(ValueError):
        FrameInput(
            frame_index=0,
            timestamp=0.0,
            image=[[1, 2], [3, 4]],
        )


def test_frame_input_rejects_empty_image():
    with pytest.raises(ValueError):
        FrameInput(
            frame_index=0,
            timestamp=0.0,
            image=np.array([]),
        )


def test_bounding_box_creation(sample_bbox):
    assert sample_bbox.width == 200
    assert sample_bbox.height == 380
    assert sample_bbox.area == 76000
    assert sample_bbox.center == (200, 310)


def test_bounding_box_xyxy_conversion(sample_bbox):
    assert sample_bbox.to_xyxy() == (
        100.0,
        120.0,
        300.0,
        500.0,
    )


@pytest.mark.parametrize(
    "coordinates",
    [
        (-1, 10, 100, 100),
        (10, -1, 100, 100),
        (100, 10, 50, 100),
        (10, 100, 100, 50),
        (10, 10, 10, 100),
        (10, 10, 100, 10),
    ],
)
def test_bounding_box_rejects_invalid_coordinates(coordinates):
    with pytest.raises(ValueError):
        BoundingBox(*coordinates)


def test_bounding_box_rejects_non_finite_coordinates():
    with pytest.raises(ValueError):
        BoundingBox(10, 10, float("nan"), 100)


def test_bounding_box_within_frame(sample_bbox):
    assert sample_bbox.is_within(1280, 720)


def test_bounding_box_outside_frame():
    bbox = BoundingBox(100, 100, 1400, 500)

    assert not bbox.is_within(1280, 720)


def test_detection_creation(sample_detection):
    assert sample_detection.class_id == 0
    assert sample_detection.class_name == "person"
    assert sample_detection.confidence == 0.95


@pytest.mark.parametrize(
    "confidence",
    [-0.1, 1.1, float("nan"), float("inf")],
)
def test_detection_rejects_invalid_confidence(
    sample_bbox, confidence
):
    with pytest.raises(ValueError):
        Detection(
            bbox=sample_bbox,
            class_id=0,
            class_name="person",
            confidence=confidence,
        )


def test_detection_rejects_empty_class_name(sample_bbox):
    with pytest.raises(ValueError):
        Detection(
            bbox=sample_bbox,
            class_id=0,
            class_name=" ",
            confidence=0.9,
        )


def test_detection_rejects_negative_class_id(sample_bbox):
    with pytest.raises(ValueError):
        Detection(
            bbox=sample_bbox,
            class_id=-1,
            class_name="person",
            confidence=0.9,
        )


def test_detection_result_creation(sample_detection):
    result = DetectionResult(
        frame_index=10,
        timestamp=0.4,
        frame_width=1280,
        frame_height=720,
        detections=[sample_detection],
        model_name="test-detector",
        processing_time_ms=12.5,
    )

    assert result.frame_index == 10
    assert result.detection_count == 1
    assert result.has_detections
    assert isinstance(result.detections, tuple)


def test_detection_result_allows_empty_detections():
    result = DetectionResult(
        frame_index=0,
        timestamp=0.0,
        frame_width=1280,
        frame_height=720,
        detections=(),
        model_name="test-detector",
        processing_time_ms=5.0,
    )

    assert result.detection_count == 0
    assert not result.has_detections


def test_detection_result_rejects_bbox_outside_frame():
    detection = Detection(
        bbox=BoundingBox(100, 100, 1400, 500),
        class_id=0,
        class_name="person",
        confidence=0.9,
    )

    with pytest.raises(ValueError):
        DetectionResult(
            frame_index=0,
            timestamp=0.0,
            frame_width=1280,
            frame_height=720,
            detections=(detection,),
            model_name="test-detector",
            processing_time_ms=10.0,
        )


def test_detection_result_rejects_invalid_detection_type():
    with pytest.raises(ValueError):
        DetectionResult(
            frame_index=0,
            timestamp=0.0,
            frame_width=1280,
            frame_height=720,
            detections=("invalid",),
            model_name="test-detector",
            processing_time_ms=10.0,
        )


def test_detection_result_rejects_negative_processing_time(
    sample_detection,
):
    with pytest.raises(ValueError):
        DetectionResult(
            frame_index=0,
            timestamp=0.0,
            frame_width=1280,
            frame_height=720,
            detections=(sample_detection,),
            model_name="test-detector",
            processing_time_ms=-1,
        )
