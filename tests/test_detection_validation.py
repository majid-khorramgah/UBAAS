
import numpy as np
import pytest

from src.detection.models import (
    BoundingBox,
    Detection,
    DetectionResult,
    FrameInput,
)


def create_frame(
    frame_index=0,
    timestamp=0.0,
    width=1280,
    height=720,
):
    image = np.zeros(
        (height, width, 3),
        dtype=np.uint8,
    )

    return FrameInput(
        frame_index=frame_index,
        timestamp=timestamp,
        image=image,
    )


def create_detection(
    bbox=None,
    class_id=0,
    class_name="person",
    confidence=0.9,
):
    return Detection(
        bbox=bbox or BoundingBox(10, 20, 100, 200),
        class_id=class_id,
        class_name=class_name,
        confidence=confidence,
    )


def create_result(
    frame=None,
    detections=(),
    model_name="test-detector",
):
    frame = frame or create_frame()

    return DetectionResult(
        frame_index=frame.frame_index,
        timestamp=frame.timestamp,
        frame_width=frame.width,
        frame_height=frame.height,
        detections=detections,
        model_name=model_name,
        processing_time_ms=10.0,
    )


# --------------------------------------------------
# FrameInput validation
# --------------------------------------------------

@pytest.mark.parametrize(
    "shape",
    [
        (720, 1280),
        (720, 1280, 1),
        (720, 1280, 3),
        (720, 1280, 4),
    ],
)
def test_frame_input_accepts_supported_image_shapes(shape):
    image = np.zeros(shape, dtype=np.uint8)

    frame = FrameInput(
        frame_index=0,
        timestamp=0.0,
        image=image,
    )

    assert frame.width == 1280
    assert frame.height == 720


@pytest.mark.parametrize(
    "shape",
    [
        (720, 1280, 2),
        (720, 1280, 5),
        (720, 1280, 3, 1),
        (),
    ],
)
def test_frame_input_rejects_unsupported_image_shapes(shape):
    image = np.zeros(shape, dtype=np.uint8)

    with pytest.raises(ValueError):
        FrameInput(
            frame_index=0,
            timestamp=0.0,
            image=image,
        )


def test_frame_input_rejects_boolean_timestamp():
    image = np.zeros((720, 1280, 3), dtype=np.uint8)

    with pytest.raises(ValueError):
        FrameInput(
            frame_index=0,
            timestamp=True,
            image=image,
        )


# --------------------------------------------------
# BoundingBox validation
# --------------------------------------------------

def test_bounding_box_accepts_fractional_coordinates():
    bbox = BoundingBox(
        x1=10.5,
        y1=20.25,
        x2=100.75,
        y2=200.5,
    )

    assert bbox.width == pytest.approx(90.25)
    assert bbox.height == pytest.approx(180.25)


def test_bounding_box_rejects_infinite_coordinates():
    with pytest.raises(ValueError):
        BoundingBox(
            x1=10,
            y1=20,
            x2=float("inf"),
            y2=200,
        )


def test_bounding_box_accepts_box_touching_frame_boundary():
    bbox = BoundingBox(
        x1=0,
        y1=0,
        x2=1280,
        y2=720,
    )

    assert bbox.is_within(1280, 720)


def test_bounding_box_rejects_box_exceeding_frame_width():
    bbox = BoundingBox(
        x1=100,
        y1=100,
        x2=1280.1,
        y2=500,
    )

    assert not bbox.is_within(1280, 720)


def test_bounding_box_rejects_box_exceeding_frame_height():
    bbox = BoundingBox(
        x1=100,
        y1=100,
        x2=500,
        y2=720.1,
    )

    assert not bbox.is_within(1280, 720)


# --------------------------------------------------
# Detection validation
# --------------------------------------------------

def test_detection_accepts_confidence_boundaries():
    low = create_detection(confidence=0.0)
    high = create_detection(confidence=1.0)

    assert low.confidence == 0.0
    assert high.confidence == 1.0


def test_detection_normalizes_class_name():
    detection = create_detection(class_name="  person  ")

    assert detection.class_name == "person"


def test_detection_rejects_boolean_class_id():
    with pytest.raises(ValueError):
        create_detection(class_id=True)


def test_detection_rejects_non_string_class_name():
    with pytest.raises(ValueError):
        create_detection(class_name=123)


# --------------------------------------------------
# DetectionResult validation
# --------------------------------------------------

def test_detection_result_accepts_multiple_detections():
    detections = (
        create_detection(
            bbox=BoundingBox(10, 20, 100, 200)
        ),
        create_detection(
            bbox=BoundingBox(200, 100, 400, 600),
            confidence=0.85,
        ),
    )

    result = create_result(detections=detections)

    assert result.detection_count == 2
    assert result.has_detections


def test_detection_result_accepts_empty_detections():
    result = create_result(detections=())

    assert result.detection_count == 0
    assert not result.has_detections


def test_detection_result_converts_detection_list_to_tuple():
    detections = [
        create_detection(),
    ]

    result = create_result(detections=detections)

    assert isinstance(result.detections, tuple)
    assert len(result.detections) == 1


def test_detection_result_rejects_detection_outside_frame():
    detection = create_detection(
        bbox=BoundingBox(10, 20, 1300, 200)
    )

    with pytest.raises(ValueError):
        create_result(detections=(detection,))


@pytest.mark.parametrize(
    "processing_time",
    [
        -1,
        float("nan"),
        float("inf"),
    ],
)
def test_detection_result_rejects_invalid_processing_time(
    processing_time,
):
    frame = create_frame()

    with pytest.raises(ValueError):
        DetectionResult(
            frame_index=frame.frame_index,
            timestamp=frame.timestamp,
            frame_width=frame.width,
            frame_height=frame.height,
            detections=(),
            model_name="test-detector",
            processing_time_ms=processing_time,
        )


def test_detection_result_is_immutable():
    result = create_result()

    with pytest.raises(AttributeError):
        result.frame_index = 10


def test_bounding_box_is_immutable():
    bbox = BoundingBox(10, 20, 100, 200)

    with pytest.raises(AttributeError):
        bbox.x1 = 50


def test_detection_is_immutable():
    detection = create_detection()

    with pytest.raises(AttributeError):
        detection.confidence = 0.5
